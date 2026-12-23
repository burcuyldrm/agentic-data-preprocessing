"""
EXP-03 — Sonuç tabloları, grafikler ve H1/H2 değerlendirmesi.

  python -m experiments.analyze experiments/results/rule_based

Girdi: koşucunun yazdığı results.csv, attempts.csv ve config.json.
Çıktı: docs/deneyler/sonuclar.md, sonuclar/<kol>/*.csv ve figurler/<kol>_*.png
Gemini kolunda yalnızca tam bloklar (tohumlar) çözümlenir. Duman testi çıktısı yalnızca kendi klasörüne yazılır. Karar kuralları
protokolden gelir; burada değiştirilmez.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np
import pandas as pd

from experiments.gemini import FALLBACK, PROVIDER_ERROR
from experiments.protocol import (
    ALPHA, ATYPICAL_CELL, EQUIVALENCE_MARGIN, IMPROVEMENT_TARGET, MAX_ATTEMPTS, MAX_LLM_CALLS, MIN_COMMON_SEEDS,
    MODES, ROOT, SUCCESS_RATE_TARGET, TIME_LIMIT_SECS, ProtocolError, verify_protocol,
)
from experiments.stats import bootstrap_mean, holm, leave_one_out_range, relative_improvement, wilcoxon_exact

DOCS_DIR = ROOT / "docs" / "deneyler"

SUPPORTED, PARTIAL, NOT_SUPPORTED = "desteklendi", "kısmen desteklendi", "desteklenmedi"
UNDECIDED = "karar verilmedi (ızgara eksik)"
TOO_FEW_BLOCKS = f"karar verilmedi (tamamlanan blok {MIN_COMMON_SEEDS}'ten az)"
SMOKE_ONLY = "karar verilmedi (duman testi)"

BLUE, ORANGE, INK, MUTED, GRID = "#257de0", "#f47230", "#191919", "#666666", "#e4e4e4"


# ---------------------------------------------------------------------------
# Yükleme ve denetim
# ---------------------------------------------------------------------------

def load_results(result_dir: Path) -> tuple[pd.DataFrame, pd.DataFrame, dict]:
    result_dir = Path(result_dir)
    results = pd.read_csv(result_dir / "results.csv")
    attempts = pd.read_csv(result_dir / "attempts.csv")
    config = json.loads((result_dir / "config.json").read_text(encoding="utf-8"))
    return results, attempts, config


def planned_runs(config: dict) -> set[tuple]:
    plan = config["planned"]
    return {(d, s, m) for d in plan["datasets"] for s in plan["seeds"] for m in plan["modes"]}


def check_results(results: pd.DataFrame, config: dict) -> list[tuple]:
    """Protokol ihlalinde durur; planlanıp koşulmamış hücreleri döndürür."""
    keys = list(results[["dataset", "seed", "mode"]].itertuples(index=False, name=None))
    if len(keys) != len(set(keys)):
        raise ProtocolError("Aynı (veri seti, tohum, mod) için birden fazla kayıt var.")
    if results["client"].nunique() > 1:
        raise ProtocolError("Farklı istemci kolları aynı analizde birleştirilemez.")
    ok = results[results["status"] == "success"]
    mixed = ok.groupby(["dataset", "seed"])["split_sha256"].nunique()
    if (mixed > 1).any():
        raise ProtocolError(f"Yöntemler farklı bölme kullanmış: {list(mixed[mixed > 1].index)}")
    if (ok["test_evaluations"] != 1).any():
        raise ProtocolError("Test bölümü birden fazla kez kullanılmış bir koşu var.")
    if config["client"] != "gemini" and results["provider_calls"].fillna(0).sum() > 0:
        raise ProtocolError("Deterministik kolda sağlayıcı çağrısı kaydedilmiş.")
    return sorted(planned_runs(config) - set(keys))


def complete_blocks(results: pd.DataFrame, config: dict) -> list[int]:
    """Bütün veri seti × mod hücreleri kayıtlı olan tohumlar (Gemini eki, 4. bölüm)."""
    plan = config["planned"]
    size = len(plan["datasets"]) * len(plan["modes"])
    counts = results.groupby("seed").size()
    return [seed for seed in plan["seeds"] if counts.get(seed, 0) == size]


def llm_summary(results: pd.DataFrame, blocks: list[int], config: dict) -> dict:
    """Bütün kayıtlar için (yarım bloklar dahil) LLM koşu sonuçları ve çağrılar."""
    loop = results[results["mode"].isin(["C", "D"])]
    provider = loop[loop["llm_outcome"] == PROVIDER_ERROR]
    return {
        "model": config["gemini"]["model"], "complete_blocks": blocks,
        "incomplete_blocks": sorted(set(results["seed"]) - set(blocks)),
        "outcomes": loop["llm_outcome"].value_counts().to_dict(),
        "provider_errors_by_dataset": provider["dataset"].value_counts().to_dict(),
        "provider_calls": int(loop["provider_calls"].fillna(0).sum()), "failed_calls": int(loop["failed_calls"].fillna(0).sum()),
        "retried_runs": int((loop["previous_failures"] > 0).sum()), "fallback_runs": int((loop["llm_outcome"] == FALLBACK).sum()),
        "prompt_tokens": int(loop["prompt_tokens"].fillna(0).sum()), "output_tokens": int(loop["output_tokens"].fillna(0).sum()),
        "cost_usd": float(loop["cost_usd"].fillna(0).sum()),
    }


# ---------------------------------------------------------------------------
# Karşılaştırmalar
# ---------------------------------------------------------------------------

def paired(results: pd.DataFrame, new: str, reference: str) -> tuple[pd.DataFrame, list[str]]:
    """İki yöntemin de başarılı olduğu ortak tohumlar; <3 ortak tohumlu veri setleri dışlanır."""
    ok = results[results["status"] == "success"]
    merged = ok[ok["mode"] == new].merge(ok[ok["mode"] == reference], on=["dataset", "task_type", "seed"],
                                         suffixes=("_new", "_ref"))
    counts = merged.groupby("dataset")["seed"].nunique()
    required = min(MIN_COMMON_SEEDS, results["seed"].nunique())
    kept = set(counts[counts >= required].index)
    excluded = sorted(set(results["dataset"]) - kept)
    return merged[merged["dataset"].isin(kept)].copy(), excluded


def dataset_effects(pairs: pd.DataFrame, metric: str = "test_primary") -> pd.DataFrame:
    """Tohum başına göreli iyileşmenin veri seti ortalaması (analiz birimi)."""
    frame = pairs[["dataset", "task_type", "seed"]].copy()
    frame["effect"] = [
        relative_improvement(n, r, t)
        for n, r, t in zip(pairs[f"{metric}_new"], pairs[f"{metric}_ref"], pairs["task_type"])
    ]
    return frame.groupby(["dataset", "task_type"], as_index=False).agg(
        effect=("effect", "mean"), seed_std=("effect", "std"), seeds=("seed", "nunique"))


def compare(results: pd.DataFrame, new: str, reference: str) -> dict:
    pairs, excluded = paired(results, new, reference)
    if pairs.empty:
        raise ProtocolError(f"{new}–{reference}: karşılaştırılabilir veri seti yok.")
    effects = dataset_effects(pairs)
    values = effects["effect"].to_numpy()
    test = wilcoxon_exact(values)
    low, high = bootstrap_mean(values)
    loo = leave_one_out_range(values)
    tie = np.abs(values) < 1e-9
    return {
        "comparison": f"{new}-{reference}", "n_datasets": len(values), "excluded_datasets": excluded,
        "mean_effect": float(values.mean()), "median_effect": float(np.median(values)),
        "ci95": [low, high], "wins": int((values[~tie] > 0).sum()), "ties": int(tie.sum()),
        "losses": int((values[~tie] < 0).sum()), "p_one_sided": test.p_value,
        "rank_biserial": test.rank_biserial, "leave_one_out_range": list(loo),
        "effects": effects.to_dict("records"),
    }


def without_atypical_cell(results: pd.DataFrame) -> dict:
    """Sapan bölme çıkarıldığında ortalama etkiler (betimsel duyarlılık)."""
    dataset, seed = ATYPICAL_CELL
    subset = results[~((results["dataset"] == dataset) & (results["seed"] == seed))]
    return {f"{n}-{r}": compare(subset, n, r)["mean_effect"] for n, r in (("C", "A"), ("C", "B"), ("D", "C"))}


def attempt_reduction(results: pd.DataFrame, column: str) -> dict:
    """C − D deneme farkı; pozitif değer D'nin daha az denediğini gösterir."""
    pairs, _ = paired(results, "D", "C")
    pairs["reduction"] = pairs[f"{column}_ref"] - pairs[f"{column}_new"]
    grouped = pairs.groupby("dataset").agg(
        C=(f"{column}_ref", "mean"), D=(f"{column}_new", "mean"), reduction=("reduction", "mean"))
    test = wilcoxon_exact(grouped["reduction"])
    low, high = bootstrap_mean(grouped["reduction"])
    return {
        "column": column, "mean_C": float(grouped["C"].mean()), "mean_D": float(grouped["D"].mean()),
        "mean_reduction": float(grouped["reduction"].mean()), "ci95": [low, high],
        "p_one_sided": test.p_value, "rank_biserial": test.rank_biserial, "n_nonzero": test.n_nonzero,
        "per_dataset": grouped.reset_index().to_dict("records"),
    }


def evaluate_h1(results: pd.DataFrame, complete: bool) -> dict:
    comparisons = [compare(results, "C", "A"), compare(results, "C", "B")]
    for item, adjusted in zip(comparisons, holm([c["p_one_sided"] for c in comparisons])):
        item["p_holm"] = adjusted
        item["passed"] = bool(adjusted < ALPHA and item["ci95"][0] > 0)
    passed = sum(c["passed"] for c in comparisons)
    decision = (NOT_SUPPORTED, PARTIAL, SUPPORTED)[passed]
    return {"decision": decision if complete else UNDECIDED, "comparisons": comparisons}


def evaluate_h2(results: pd.DataFrame, complete: bool) -> dict:
    comparison = compare(results, "D", "C")
    values = np.array([e["effect"] for e in comparison["effects"]])
    p_margin = wilcoxon_exact(values + EQUIVALENCE_MARGIN).p_value
    lower = bootstrap_mean(values, lower=5.0, upper=95.0)[0]
    non_inferior = bool(p_margin < ALPHA and lower > -EQUIVALENCE_MARGIN)
    to_best = attempt_reduction(results, "best_attempt_ordinal")
    total = attempt_reduction(results, "evaluated_attempts")
    fewer_to_best = bool(to_best["p_one_sided"] < ALPHA)
    fewer_total = bool(total["p_one_sided"] < ALPHA)
    if non_inferior and fewer_to_best:
        decision = SUPPORTED
    elif non_inferior and fewer_total:
        decision = PARTIAL
    else:
        decision = NOT_SUPPORTED
    return {
        "decision": decision if complete else UNDECIDED, "comparison": comparison,
        "margin": EQUIVALENCE_MARGIN, "p_non_inferiority": p_margin, "lower_bound_95_one_sided": lower,
        "non_inferior": non_inferior, "attempts_to_best": to_best, "attempts_total": total,
        "fewer_attempts_to_best": fewer_to_best, "fewer_attempts_total": fewer_total,
    }


# ---------------------------------------------------------------------------
# Betimsel ablasyon ve hedefler
# ---------------------------------------------------------------------------

def feedback_decomposition(results: pd.DataFrame) -> dict:
    """C − B farkının CV üzerindeki iki parçası (betimsel; ikinci parça iyimser yanlıdır)."""
    pairs, _ = paired(results, "C", "B")
    pairs = pairs.dropna(subset=["first_attempt_cv_new", "cv_primary_ref"])
    initial = [relative_improvement(f, b, t) for f, b, t in
               zip(pairs["first_attempt_cv_new"], pairs["cv_primary_ref"], pairs["task_type"])]
    iteration = [relative_improvement(c, f, t) for c, f, t in
                 zip(pairs["cv_primary_new"], pairs["first_attempt_cv_new"], pairs["task_type"])]
    pairs = pairs.assign(initial=initial, iteration=iteration)
    means = pairs.groupby("dataset")[["initial", "iteration"]].mean()
    return {"initial_policy": float(means["initial"].mean()), "iteration": float(means["iteration"].mean())}


def reach_c_best(results: pd.DataFrame, attempts: pd.DataFrame) -> dict:
    """D, C'nin en iyi CV skoruna kaçıncı denemede ulaştı? (betimsel)"""
    pairs, _ = paired(results, "D", "C")
    d_attempts = attempts[(attempts["mode"] == "D") & (attempts["status"] == "success")]
    reached, missed = [], 0
    for row in pairs.itertuples():
        own = d_attempts[(d_attempts["dataset"] == row.dataset) & (d_attempts["seed"] == row.seed)]
        slack = 1e-9 * abs(row.cv_primary_ref)
        hit = (own["cv_primary"] >= row.cv_primary_ref - slack if row.task_type == "classification"
               else own["cv_primary"] <= row.cv_primary_ref + slack)
        if hit.any():
            reached.append(float(own.loc[hit, "ordinal"].min()))
        else:
            missed += 1
    return {"runs": len(pairs), "reached": len(reached), "not_reached": missed,
            "mean_ordinal_when_reached": float(np.mean(reached)) if reached else None}


def memory_summary(results: pd.DataFrame) -> dict:
    d = results[(results["mode"] == "D") & (results["status"] == "success")]
    hit = d["memory_hit"].astype(str).str.lower() == "true"
    summary = {"runs": len(d), "hits": int(hit.sum()), "hit_datasets": sorted(d.loc[hit, "dataset"].unique())}
    if hit.any():
        subset = results[results["dataset"].isin(summary["hit_datasets"])]
        item = compare(subset, "D", "C")
        summary["hit_subset"] = {
            "n_datasets": item["n_datasets"], "mean_effect": item["mean_effect"], "ci95": item["ci95"],
            "to_best": attempt_reduction(subset, "best_attempt_ordinal")["mean_reduction"],
            "total": attempt_reduction(subset, "evaluated_attempts")["mean_reduction"],
        }
    return summary


def evaluate_targets(results: pd.DataFrame, config: dict, c_vs_a: dict) -> list[dict]:
    planned = len(planned_runs(config))
    ok = results[results["status"] == "success"]
    rate = len(ok) / planned
    improved = sum(e["effect"] >= IMPROVEMENT_TARGET for e in c_vs_a["effects"])
    needed = len(config["planned"]["datasets"]) / 2
    loop = results[results["mode"].isin(["C", "D"])]
    limits = {c: float(loop[c].fillna(0).max()) for c in ("evaluated_attempts", "duration_seconds", "provider_calls")}
    return [
        {"target": "Koşuların en az %95'i başarılı", "measured": f"{len(ok)}/{planned} ({_pct(rate, signed=False)})",
         "met": rate >= SUCCESS_RATE_TARGET},
        {"target": "C, A'ya göre veri setlerinin en az yarısında ≥%2 iyileşme",
         "measured": f"{improved}/{len(config['planned']['datasets'])} veri seti", "met": improved >= needed},
        {"target": "C ve D: ≤5 deneme, ≤600 sn, ≤15 sağlayıcı çağrısı",
         "measured": (f"en yüksek {limits['evaluated_attempts']:.0f} deneme, {_num(limits['duration_seconds'], 1)} sn, "
                      f"{limits['provider_calls']:.0f} çağrı"),
         "met": (limits["evaluated_attempts"] <= MAX_ATTEMPTS and limits["duration_seconds"] <= TIME_LIMIT_SECS
                 and limits["provider_calls"] <= MAX_LLM_CALLS)},
    ]


def score_table(results: pd.DataFrame, metric: str) -> pd.DataFrame:
    """Veri seti × yöntem: tohum ortalaması ve standart sapması."""
    ok = results[results["status"] == "success"]
    table = ok.groupby(["task_type", "dataset", "mode"])[metric].agg(["mean", "std", "count"]).reset_index()
    return table.rename(columns={"mean": "ortalama", "std": "standart_sapma", "count": "basarili_tohum"})


def cost_table(results: pd.DataFrame) -> pd.DataFrame:
    columns = ["duration_seconds", "evaluated_attempts", "best_attempt_ordinal", "duplicate_rejections",
               "strategy_calls", "provider_calls", "prompt_tokens", "output_tokens", "cost_usd"]
    grouped = results.groupby("mode")
    table = grouped[columns].mean()
    table.insert(0, "kosu", grouped.size())
    table.insert(1, "basarisiz", grouped["status"].apply(lambda s: int((s != "success").sum())))
    table["toplam_sure_sn"] = grouped["duration_seconds"].sum()
    table["toplam_saglayici_cagrisi"] = grouped["provider_calls"].sum()
    return table.reset_index()


# ---------------------------------------------------------------------------
# Grafikler
# ---------------------------------------------------------------------------

def _axes(columns: int, rows: int, title: str, smoke: bool):
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    fig, axes = plt.subplots(1, columns, figsize=(3.6 * columns + 1.6, 0.36 * rows + 2.1), sharey=True, squeeze=False)
    fig.suptitle(("DUMAN TESTİ, SONUÇ DEĞİLDİR: " if smoke else "") + title, x=0.01, ha="left", color=INK, fontsize=12)
    for ax in axes[0]:
        ax.set_axisbelow(True)
        ax.grid(axis="x", color=GRID, linewidth=0.8)
        ax.tick_params(length=0, colors=MUTED, labelsize=9)
        for side in ("top", "right", "left"):
            ax.spines[side].set_visible(False)
        ax.spines["bottom"].set_color(GRID)
    return plt, fig, axes[0]


def plot_effects(comparisons: list[dict], path: Path, smoke: bool) -> None:
    names = [e["dataset"] for e in comparisons[0]["effects"]]
    for item in comparisons[1:]:
        names += [e["dataset"] for e in item["effects"] if e["dataset"] not in names]
    plt, fig, axes = _axes(len(comparisons), len(names) + 1, "Göreli test iyileşmesi (veri seti başına tohum ortalaması)", smoke)
    position = {n: len(names) - i for i, n in enumerate(names)}
    for ax, item in zip(axes, comparisons):
        new, ref = item["comparison"].split("-")
        ax.axvline(0, color=MUTED, linewidth=1)
        for e in item["effects"]:
            ax.scatter(100 * e["effect"], position[e["dataset"]], s=48, color=BLUE, zorder=3)
        low, high = item["ci95"]
        ax.plot([100 * low, 100 * high], [0, 0], color=INK, linewidth=2, zorder=3)
        ax.scatter(100 * item["mean_effect"], 0, s=60, marker="D", color=INK, zorder=4)
        ax.set_title(f"{new} − {ref}", fontsize=10, color=INK, loc="left")
        ax.set_xlabel("Göreli iyileşme (%)", fontsize=9, color=MUTED)
        ax.margins(x=0.12)
        ax.locator_params(axis="x", nbins=5)
        # Eksen en az ±%1 (eşdeğerlik marjı): çok küçük farklar büyük görünmez.
        left, right = ax.get_xlim()
        ax.set_xlim(min(left, -100 * EQUIVALENCE_MARGIN), max(right, 100 * EQUIVALENCE_MARGIN))
    axes[0].set_yticks([*position.values(), 0], [*position.keys(), "Ortalama (%95 GA)"])
    fig.tight_layout()
    fig.savefig(path, dpi=150, facecolor="white")
    plt.close(fig)


def plot_attempts(h2: dict, path: Path, smoke: bool) -> None:
    panels = [("attempts_to_best", "En iyi CV skoruna ulaşılan deneme"), ("attempts_total", "Toplam değerlendirilen deneme")]
    rows = h2["attempts_total"]["per_dataset"]
    plt, fig, axes = _axes(2, len(rows), "C ve D: deneme sayısı (tohum ortalaması)", smoke)
    for ax, (key, title) in zip(axes, panels):
        for i, row in enumerate(h2[key]["per_dataset"]):
            y = len(rows) - i
            ax.plot([row["C"], row["D"]], [y, y], color=GRID, linewidth=2, zorder=2)
            # Farklı boyut: değerler eşitken iki işaret de görünür kalır.
            ax.scatter(row["C"], y, s=90, color=BLUE, zorder=3, label="C (belleksiz)" if i == 0 else None)
            ax.scatter(row["D"], y, s=34, marker="D", color=ORANGE, edgecolor="white", linewidth=0.8, zorder=4,
                       label="D (bellekli)" if i == 0 else None)
        ax.set_title(title, fontsize=10, color=INK, loc="left")
        ax.set_xlabel("Deneme", fontsize=9, color=MUTED)
        ax.set_xlim(0.7, MAX_ATTEMPTS + 0.3)
        ax.set_xticks(range(1, MAX_ATTEMPTS + 1))
    axes[0].set_yticks([len(rows) - i for i in range(len(rows))], [r["dataset"] for r in rows])
    handles, labels = axes[0].get_legend_handles_labels()
    fig.tight_layout(rect=(0, 0.07, 1, 1))
    fig.legend(handles, labels, loc="lower center", frameon=False, fontsize=9, labelcolor=INK, ncols=2)
    fig.savefig(path, dpi=150, facecolor="white")
    plt.close(fig)


# ---------------------------------------------------------------------------
# Rapor
# ---------------------------------------------------------------------------

def _num(value, digits: int = 4) -> str:
    if value is None or pd.isna(value):
        return "–"
    text = f"{value:.{digits}f}"
    if float(text) == 0:
        text = text.lstrip("-")  # "-0,00" yazılmaz
    return text.replace("-", "−").replace(".", ",")


def _pct(value, digits: int = 2, signed: bool = True) -> str:
    if value is None or pd.isna(value):
        return "–"
    size = f"{abs(100 * value):.{digits}f}"
    sign = "" if float(size) == 0 else "−" if value < 0 else ("+" if signed else "")
    return f"{sign}%{size}".replace(".", ",")


def _table(header: list[str], rows: list[list]) -> list[str]:
    return ["| " + " | ".join(header) + " |", "|" + "---|" * len(header),
            *("| " + " | ".join(map(str, r)) + " |" for r in rows), ""]


def _yes(value: bool) -> str:
    return "evet" if value else "hayır"


def build_report(analysis: dict, results: pd.DataFrame, config: dict, figures: dict[str, str],
                 commentary: str = "") -> str:
    h1, h2 = analysis["h1"], analysis["h2"]
    lines = [f"# Deney Sonuçları: `{analysis['arm']}` kolu", ""]
    if config["smoke"]:
        lines += ["> **Duman testidir. Yalnızca altyapıyı denetler, bilimsel sonuç değildir.**", ""]
    if config["client"] != "gemini":
        lines += ["> Bu kolda LLM kullanılmadı. Sonuçlar geri bildirim ve bellek mekanizmalarına aittir, "
                  "LLM ajanının başarısı olarak yorumlanamaz.", ""]
    if analysis["missing_runs"]:
        lines += [f"> **Izgara eksik:** planlanan {analysis['planned_runs']} koşunun {len(analysis['missing_runs'])} "
                  "tanesi koşulmadı. Hipotez kararı verilmedi.", ""]
    lines += [f"- **H1:** {h1['decision']}", f"- **H2:** {h2['decision']}", ""]

    if "llm" in analysis:
        m = analysis["llm"]
        lines += ["## LLM koşuları", "",
                  f"- Model: `{m['model']}`. Çözümlenen tam bloklar (tohum): {', '.join(map(str, m['complete_blocks']))}.",
                  f"- Çözümlemeye alınmayan yarım bloklar: {', '.join(map(str, m['incomplete_blocks'])) or 'yok'}.",
                  "- C ve D koşularının sonucu: " + ", ".join(f"{k} {v}" for k, v in m["outcomes"].items()) + ".",
                  "- Sağlayıcı hatasıyla biten koşular LLM başarısı değildir ve karşılaştırmaya girmez: "
                  + (", ".join(f"{k} {v}" for k, v in m["provider_errors_by_dataset"].items()) or "yok") + ".",
                  f"- Son kayıtlardaki çağrı: {m['provider_calls']} (başarısız {m['failed_calls']}). Yinelenen koşu: {m['retried_runs']}. "
                  f"Yedek istemci kullanılan koşu: {m['fallback_runs']}.",
                  f"- Token: girdi {m['prompt_tokens']}, çıktı {m['output_tokens']}; hesaplanan maliyet {_num(m['cost_usd'])} USD. "
                  "Yinelenen koşuların ilk girişimleri ve ızgara dışı çağrılar bu satırlara dahil değildir.", ""]
    if commentary:
        lines += [commentary.strip(), ""]
    lines += ["## Öneri formu hedefleri", ""]
    lines += _table(["Hedef", "Ölçülen", "Karşılandı mı?"],
                    [[t["target"], t["measured"], _yes(t["met"])] for t in analysis["targets"]])

    lines += ["## H1: geri bildirimin başarıya etkisi", ""]
    lines += _table(
        ["Karşılaştırma", "n", "Ortalama", "%95 GA", "Ortanca", "Kazanma/berabere/kayıp", "p", "p (Holm)", "Sıra-biserial", "Koşul"],
        [[c["comparison"].replace("-", " − "), c["n_datasets"], _pct(c["mean_effect"]),
          f"{_pct(c['ci95'][0])} … {_pct(c['ci95'][1])}", _pct(c["median_effect"]),
          f"{c['wins']}/{c['ties']}/{c['losses']}", _num(c["p_one_sided"]), _num(c["p_holm"]),
          _num(c["rank_biserial"], 2), _yes(c["passed"])] for c in h1["comparisons"]])
    d = analysis["feedback_decomposition"]
    lines += [f"C − B farkının CV üzerindeki betimsel ayrımı: başlangıç politikası {_pct(d['initial_policy'])}, "
              f"yineleme {_pct(d['iteration'])}. Yineleme payı en iyi denemeyi seçtiği için iyimser yanlıdır.", ""]
    lines += [f"![Göreli iyileşme]({figures['effects']})", ""]

    c = h2["comparison"]
    lines += ["## H2: belleğin etkisi", ""]
    lines += _table(["Ölçüt", "Değer", "Koşul"], [
        ["D − C ortalama göreli iyileşme (%95 GA)",
         f"{_pct(c['mean_effect'])} ({_pct(c['ci95'][0])} … {_pct(c['ci95'][1])})", "–"],
        [f"Aşağı olmama, δ = {_pct(h2['margin'], 0, signed=False)}",
         f"p = {_num(h2['p_non_inferiority'])}, alt sınır {_pct(h2['lower_bound_95_one_sided'])}", _yes(h2["non_inferior"])],
        *[[label, f"C {_num(x['mean_C'], 2)}, D {_num(x['mean_D'], 2)}; azalma {_num(x['mean_reduction'], 2)} "
                  f"(p = {_num(x['p_one_sided'])}, sıfırdan farklı {x['n_nonzero']} veri seti)", _yes(flag)]
          for label, x, flag in (("En iyi skora ulaşılan deneme", h2["attempts_to_best"], h2["fewer_attempts_to_best"]),
                                 ("Toplam deneme", h2["attempts_total"], h2["fewer_attempts_total"]))],
    ])
    m, r = analysis["memory"], analysis["reach_c_best"]
    lines += [f"- Bellek isabeti: {m['hits']}/{m['runs']} koşu ({', '.join(m['hit_datasets']) or 'yok'})."]
    if "hit_subset" in m:
        s = m["hit_subset"]
        lines += [f"- Yalnızca isabetli {s['n_datasets']} veri setinde (betimsel): göreli iyileşme {_pct(s['mean_effect'])}, "
                  f"en iyi skora ulaşmada {_num(s['to_best'], 2)}, toplamda {_num(s['total'], 2)} deneme azalması."]
    lines += [f"- D, C'nin en iyi CV skoruna {r['reached']}/{r['runs']} koşuda ulaştı"
              + (f" (ortalama {_num(r['mean_ordinal_when_reached'], 2)}. deneme)." if r["reached"] else "."), "",
              f"![Deneme sayısı]({figures['attempts']})", ""]

    for title, metric in (("Birincil test ölçütü (makro-F1 / RMSE)", "test_primary"),
                          ("İkincil test ölçütü (balanced accuracy / MAE)", "test_secondary")):
        table = score_table(results, metric)
        rows = []
        for (task, dataset), group in table.groupby(["task_type", "dataset"], sort=False):
            cells = {g.mode: f"{_num(g.ortalama)} ± {_num(g.standart_sapma)} ({g.basarili_tohum})" for g in group.itertuples()}
            rows.append([dataset, "sınıflandırma ↑" if task == "classification" else "regresyon ↓",
                         *(cells.get(mode, "–") for mode in MODES)])
        lines += [f"## {title}", "", "Ortalama ± standart sapma (başarılı tohum sayısı).", ""]
        lines += _table(["Veri seti", "Görev", *MODES], rows)

    lines += ["## Süre, deneme ve maliyet", ""]
    lines += _table(
        ["Yöntem", "Koşu", "Başarısız", "Ort. süre (sn)", "Ort. deneme", "Ort. strateji çağrısı", "Toplam sağlayıcı çağrısı", "Ort. maliyet (USD)"],
        [[t.mode, t.kosu, t.basarisiz, _num(t.duration_seconds, 1), _num(t.evaluated_attempts, 2),
          _num(t.strategy_calls, 2), _num(t.toplam_saglayici_cagrisi, 0), _num(t.cost_usd)]
         for t in cost_table(results).itertuples()])

    failed = results[results["status"] != "success"]
    lines += ["## Başarısız, eksik ve yinelenen koşular", ""]
    if failed.empty:
        lines += ["Başarısız koşu yok.", ""]
    else:
        lines += _table(["Veri seti", "Tohum", "Yöntem", "Hata"],
                        [[f.dataset, f.seed, f.mode, str(f.error).replace("|", "/").replace("\n", " ")[:200]] for f in failed.itertuples()])
    retried = results[results["previous_failures"] > 0]
    if len(retried):
        lines += [f"{len(retried)} koşu daha önce başarısız olup yinelendi; hatalar `results.json` içindedir.", ""]
    if analysis["missing_runs"]:
        lines += ["Koşulmayan hücreler: " + ", ".join(f"{d}/{s}/{m}" for d, s, m in analysis["missing_runs"][:40]), ""]
    timed_out = int((results["termination_reason"] == "time_limit_reached").sum())
    warned = int((results["convergence_warnings"].fillna(0) > 0).sum())
    lines += [f"Süre sınırına takılan koşu: {timed_out}. Yakınsama uyarısı veren koşu: {warned}.", "",
              "## Duyarlılık ve sınırlılıklar", ""]
    lines += _table(["Karşılaştırma", "Bir veri seti çıkarıldığında ortalama", "california_housing/42 hariç ortalama", "Dışlanan veri setleri"],
                    [[x["comparison"].replace("-", " − "), " … ".join(_pct(v) for v in x["leave_one_out_range"]),
                      _pct(analysis["without_atypical_cell"][x["comparison"]]),
                      ", ".join(x["excluded_datasets"]) or "yok"] for x in [*h1["comparisons"], c]])
    lines += ["- Analiz birimi veri setidir; örneklem küçüktür. Anlamsız sonuç, etkinin olmadığını göstermez.",
              "- C, A ve B'den fazla deneme yapar; H1 eşit bütçeli bir karşılaştırma değildir.",
              "- Süreler paylaşılan makinede paralel koşularla ölçüldü.",
              "- Tüm sınırlılıklar `docs/deneyler/protokol.md` 11. bölümdedir.", "",
              "## Kayıt", "",
              f"- Protokol özeti: `{config['protocol_sha256']}` (yerel kayıt, önkayıt değildir)",
              f"- Kaynak kod özeti (`src/`): `{config['src_sha256']}`",
              f"- Git SHA: `{config['git_sha']}`" + (" (kaydedilmemiş değişiklikler vardı)" if config["git_dirty"] else ""),
              f"- Python {config['python']}; " + ", ".join(f"{k} {v}" for k, v in config["packages"].items()), ""]
    return "\n".join(lines)


def analyze(result_dir: Path, docs_dir: Path = DOCS_DIR) -> dict:
    result_dir = Path(result_dir)
    results, attempts, config = load_results(result_dir)
    missing = check_results(results, config)
    llm, undecided = None, UNDECIDED
    if config["client"] == "gemini" and not config["smoke"]:
        blocks = complete_blocks(results, config)
        llm = llm_summary(results, blocks, config)
        if not blocks:
            raise ProtocolError("Tamamlanan blok yok; çözümleme yapılmaz.")
        results, attempts = (frame[frame["seed"].isin(blocks)] for frame in (results, attempts))
        config = {**config, "planned": {**config["planned"], "seeds": blocks}}
        missing, undecided = [], TOO_FEW_BLOCKS
    decided = not missing and (llm is None or len(llm["complete_blocks"]) >= MIN_COMMON_SEEDS)
    current = verify_protocol()
    if config["protocol_sha256"] != current:
        print("UYARI: Sonuçlar protokolün farklı bir sürümüyle üretilmiş; rapor kendi sürümünün özetini içerir.")

    h1, h2 = evaluate_h1(results, decided), evaluate_h2(results, decided)
    if not decided:
        h1["decision"] = h2["decision"] = undecided
    if config["smoke"]:
        h1["decision"] = h2["decision"] = SMOKE_ONLY
    # Aynı istemcinin ek sürümleri (ör. rule_based_v2) kendi adıyla raporlanır; öncekinin üzerine yazmaz.
    arm = result_dir.name if result_dir.name.startswith(config["client"]) else config["client"]
    analysis = {
        "arm": arm, "client": config["client"], "smoke": config["smoke"], "protocol_sha256": config["protocol_sha256"],
        "planned_runs": len(planned_runs(config)), "missing_runs": missing,
        "h1": h1, "h2": h2,
        "feedback_decomposition": feedback_decomposition(results),
        "reach_c_best": reach_c_best(results, attempts),
        "memory": memory_summary(results),
        "without_atypical_cell": without_atypical_cell(results),
        "targets": evaluate_targets(results, config, h1["comparisons"][0]),
    }

    if llm:
        analysis["llm"] = llm

    # Duman testi çıktısı belge klasörüne karışmaz.
    if config["smoke"]:
        out_dir = figure_dir = result_dir / "analiz"
        relative, report_path = "", out_dir / "rapor.md"
    else:
        out_dir, figure_dir = Path(docs_dir) / "sonuclar" / arm, Path(docs_dir) / "figurler"
        # Birincil kolun raporu sonuclar.md; diğer kollar ayrı dosyada kalır.
        suffix = "" if arm == "rule_based" else f"_{arm}"
        relative, report_path = "figurler/", Path(docs_dir) / f"sonuclar{suffix}.md"
    out_dir.mkdir(parents=True, exist_ok=True)
    figure_dir.mkdir(parents=True, exist_ok=True)
    names = {"effects": f"{arm}_goreli_iyilesme.png", "attempts": f"{arm}_deneme_sayisi.png"}
    plot_effects([*h1["comparisons"], analysis["h2"]["comparison"]], figure_dir / names["effects"], config["smoke"])
    plot_attempts(analysis["h2"], figure_dir / names["attempts"], config["smoke"])

    score_table(results, "test_primary").to_csv(out_dir / "birincil_olcut.csv", index=False)
    score_table(results, "test_secondary").to_csv(out_dir / "ikincil_olcut.csv", index=False)
    cost_table(results).to_csv(out_dir / "maliyet.csv", index=False)
    (out_dir / "hipotezler.json").write_text(json.dumps(analysis, ensure_ascii=False, indent=2, default=str) + "\n", encoding="utf-8")
    # Elle yazılan yorum ayrı dosyadadır; rapor yeniden üretildiğinde kaybolmaz.
    commentary = Path(docs_dir) / f"yorum_{arm}.md"
    report = build_report(
        analysis, results, config, {k: relative + v for k, v in names.items()},
        commentary.read_text(encoding="utf-8") if commentary.is_file() and not config["smoke"] else "")
    report_path.write_text(report, encoding="utf-8")
    analysis["report_path"] = str(report_path)
    return analysis


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("result_dir", type=Path)
    args = parser.parse_args(argv)
    try:
        analysis = analyze(args.result_dir)
    except ProtocolError as exc:
        print(f"HATA: {exc}")
        return 2
    print(f"H1: {analysis['h1']['decision']}\nH2: {analysis['h2']['decision']}\nRapor: {analysis['report_path']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
