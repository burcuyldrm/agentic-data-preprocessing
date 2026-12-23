"""
H1 ve H2 neden desteklenmedi? KEŞİFSEL, SONRADAN YAPILAN ANALİZ.

  python -m experiments.catalog_sweep --workers 2   # bir kez: CV katalog taraması
  python -m experiments.diagnose

Girdi: results/rule_based/runs (değiştirilmez) ve results/tani_katalog.
Çıktı: docs/deneyler/tani_h1_h2.md ve docs/deneyler/tani/*.csv, bulgular.json
Hipotez kararlarını değiştirmez. Karşı-olgusal döngüler, gerçek politika kodunu
önceden hesaplanmış CV tablosu üzerinde yürütür; test skoru üretmez.
"""

from __future__ import annotations

import json
import tempfile
from difflib import SequenceMatcher
from itertools import combinations
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.stats import spearmanr

from experiments import CODE_ROOT, verify_code_root
from experiments.catalog_sweep import CATALOG, FIELDS, SWEEP_DIR, full_catalog, strategy_key
from experiments.download_datasets import load_manifest, verify_local
from experiments.memory_pool import build_pool, select_sources
from experiments.protocol import IMPROVEMENT_TARGET, MAX_ATTEMPTS, MAX_NO_IMPROVE, ROOT, SEEDS, ProtocolError
from experiments.run_grid import RESULTS_DIR, source_tree_hash
from experiments.stats import relative_improvement, wilcoxon_exact

RUNS_DIR = RESULTS_DIR / "rule_based" / "runs"
DOCS_DIR = ROOT / "docs" / "deneyler"
SMALL_GAIN = 0.001            # ≈ aynı skor: göreli fark < %0,1
RANDOM_REPEATS, RANDOM_SEED = 200, 20261224


# ---------------------------------------------------------------------------
# Girdi
# ---------------------------------------------------------------------------

def load_runs(runs_dir: Path = RUNS_DIR) -> dict[tuple, dict]:
    """Koşu dosyaları depoda yoksa aynı kayıtları içeren results.json okunur."""
    runs_dir = Path(runs_dir)
    if runs_dir.is_dir():
        records = [json.loads(p.read_text(encoding="utf-8")) for p in sorted(runs_dir.glob("*.json"))]
    else:
        records = json.loads((runs_dir.parent / "results.json").read_text(encoding="utf-8"))
    return {(r["dataset"], r["seed"], r["mode"]): r for r in records}


def load_tables(sweep_dir: Path = SWEEP_DIR) -> dict[tuple, dict]:
    tables = [json.loads(p.read_text(encoding="utf-8")) for p in sorted(Path(sweep_dir).glob("*.json"))]
    return {(t["dataset"], t["seed"]): t for t in tables}


def verify_inputs(runs: dict, tables: dict) -> int:
    """Taramanın aynı kodla yapıldığını ve kayıtlı her CV skorunu birebir ürettiğini doğrular."""
    checked, code = 0, source_tree_hash(CODE_ROOT)
    for (dataset, seed, _), run in runs.items():
        table = tables.get((dataset, seed))
        if run["src_sha256"] != code or (table and table["src_sha256"] != code):
            raise ProtocolError("Kayıtlar, tarama ve yüklü src farklı kod sürümlerine ait.")
        for attempt in run["attempts"] if table else ():
            if table["scores"][strategy_key(attempt)]["cv"] != attempt["cv_primary"]:
                raise ProtocolError(f"{dataset}/{seed}: katalog taraması kayıtlı CV skorunu üretmedi.")
            checked += 1
    return checked


def better(new: float, old: float, task: str) -> bool:
    return new > old if task == "classification" else new < old


def best_of(values, task: str) -> float:
    return max(values) if task == "classification" else min(values)


# ---------------------------------------------------------------------------
# Karşı-olgusal döngü
# ---------------------------------------------------------------------------

class Problem:
    """Tek (veri seti, tohum) için politikanın gördüğü girdiler ve CV tablosu."""

    def __init__(self, spec: dict, seed: int, table: dict) -> None:
        from src.agents.analysis_agent import AnalysisAgent

        self.agent, self.task, self.table = AnalysisAgent(), spec["task_type"], table
        self.data = self.agent.prepare(pd.read_csv(verify_local(spec)), spec["target"], spec["task_type"], seed)
        self.constraints = self.agent.feasibility_constraints(self.data)
        self.allowed = [s for s in full_catalog() if strategy_key(s) in table["scores"]]

    def cv(self, strategy: dict) -> float:
        return self.table["scores"][strategy_key(strategy)]["cv"]

    def policy(self, tried: set, history: list, use_feedback: bool = True):
        from src.llm_client import RuleBasedStrategyClient

        feedback = {"profile": self.data.llm_summary, "constraints": self.constraints,
                    "history": history if use_feedback else []}
        return RuleBasedStrategyClient().suggest_strategy({}, self.task, tried, len(history) + 1, feedback=feedback)

    def loop(self, propose, memory: list[dict] = (), early_stop: bool = True) -> dict:
        """Orkestratörün deneme, tekrar reddi ve durdurma kuralları."""
        from src.core.hashing import compute_strategy_signature as signature

        tried, effective, history, sequence = set(), set(), [], []
        best = best_at = None
        stale, queue = 0, list(memory)
        for number in range(1, MAX_ATTEMPTS + 1):
            while queue and signature(queue[0]) in tried:
                queue.pop(0)
            strategy = queue.pop(0) if queue else propose(tried, history)
            if strategy is None:
                break
            sig, eff = signature(strategy), self.agent.effective_signature(strategy, self.data)
            if sig in tried or eff in effective:
                tried.add(sig)
                continue
            tried.add(sig)
            effective.add(eff)
            score = self.cv(strategy)
            sequence.append(strategy)
            history.append({"attempt": number, "strategy": strategy, "status": "success",
                            "cv_primary_score": float(f"{score:.10g}")})
            if best is None or better(score, best, self.task):
                best, best_at, stale = score, len(sequence), 0
            else:
                stale += 1
                if early_stop and stale >= MAX_NO_IMPROVE:
                    break
        return {"best": best, "best_at": best_at, "attempts": len(sequence), "keys": [strategy_key(s) for s in sequence]}

    def random_loop(self, rng: np.random.Generator) -> dict:
        """C ile aynı ilk öneri, sonrası izinli katalogdan rastgele; aynı durdurma kuralı."""
        order = [self.allowed[i] for i in rng.permutation(len(self.allowed))]

        def propose(tried, history):
            return self.policy(tried, history) if not history else order.pop()

        return self.loop(propose)


def retrieve(runs: dict, spec: dict, seed: int, fingerprint: dict, names: list[str]) -> list[dict]:
    """Kayıtlı C koşularından havuzu yeniden kurup sistemin kendi geri çağırmasını çalıştırır."""
    from src.experience_memory.retrieval import retrieve_similar_experiences
    from src.persistence.db import init_db

    sources = select_sources([runs[(n, seed, "C")] for n in names], spec["name"], spec["csv_sha256"], seed)
    with tempfile.TemporaryDirectory(prefix="tani-") as tmp:
        path = str(Path(tmp) / "havuz.db")
        build_pool(path, sources, spec["csv_sha256"])
        conn = init_db(path)
        try:
            result = retrieve_similar_experiences(conn, fingerprint, spec["task_type"], exclude_dataset_id=None,
                                                  exclude_dataset_hash=spec["csv_sha256"])
        finally:
            conn.close()
    return [e.strategy for e in result.experiences]


# ---------------------------------------------------------------------------
# H2: C ve D dizileri, bellek
# ---------------------------------------------------------------------------

def keys_of(run: dict) -> list[str]:
    return [strategy_key(a) for a in run["attempts"]]


def first_divergence(a: list[str], b: list[str]) -> int | None:
    """Dizilerin ayrıldığı ilk deneme sırası; aynıysa None."""
    for i, (x, y) in enumerate(zip(a, b), start=1):
        if x != y:
            return i
    return None if len(a) == len(b) else min(len(a), len(b)) + 1


def sequence_table(runs: dict) -> pd.DataFrame:
    rows = []
    for (dataset, seed, mode), d in runs.items():
        if mode != "D":
            continue
        c = runs[(dataset, seed, "C")]
        ck, dk, task = keys_of(c), keys_of(d), c["task_type"]
        from_memory = [a["decision_source"].startswith("memory") for a in d["attempts"]]
        policy_keys = [k for k, m in zip(dk, from_memory) if not m]
        trailing = from_memory[d["best_attempt_ordinal"]:]
        gap = relative_improvement(d["cv_primary"], c["cv_primary"], task)
        rows.append({
            "dataset": dataset, "task_type": task, "seed": seed, "hit": bool(d["memory_hit"]),
            "retrieved": d["memory_retrieved"], "top_similarity": d["memory_top_similarity"],
            "memory_attempts": sum(from_memory), "policy_attempts": len(policy_keys),
            "identical": ck == dk, "first_divergence": first_divergence(ck, dk),
            "sequence_ratio": SequenceMatcher(None, ck, dk, autojunk=False).ratio(),
            "jaccard": len(set(ck) & set(dk)) / len(set(ck) | set(dk)),
            "first_same": ck[0] == dk[0],
            "memory_known_to_c": sum(k in ck for k, m in zip(dk, from_memory) if m),
            "policy_new_vs_c": sum(k not in ck for k in policy_keys),
            "same_best_strategy": ck[c["best_attempt_ordinal"] - 1] == dk[d["best_attempt_ordinal"] - 1],
            "best_from_memory": d["best_decision_source"].startswith("memory"),
            "cv_gap": gap, "missed_c_best": gap < -1e-9,
            "c_attempts": len(ck), "d_attempts": len(dk),
            "c_to_best": c["best_attempt_ordinal"], "d_to_best": d["best_attempt_ordinal"],
            "d_termination": d["termination_reason"], "memory_in_final_stale": sum(trailing),
            "test_gap": relative_improvement(d["test_primary"], c["test_primary"], task),
        })
    return pd.DataFrame(rows)


def pool_table(runs: dict) -> pd.DataFrame:
    """Hedef başına havuzdaki toplam, aynı görevli ve eşik üstü geçerli deneyim sayısı."""
    from src.experience_memory.retrieval import DEFAULT_THRESHOLD, similarity

    rows = []
    for (dataset, seed, mode), target in runs.items():
        if mode != "C":
            continue
        fingerprint = json.loads(target["memory_rows"][0]["profile_fingerprint"])
        total = compatible = usable = 0
        for (other, other_seed, other_mode), source in runs.items():
            if other_mode != "C" or other_seed != seed or other == dataset:
                continue
            valid = sum(r["status"] == "success" for r in source["memory_rows"])
            total += valid
            if source["task_type"] == target["task_type"]:
                compatible += valid
                if similarity(fingerprint, json.loads(source["memory_rows"][0]["profile_fingerprint"]))[0] >= DEFAULT_THRESHOLD:
                    usable += valid
        rows.append({"dataset": dataset, "seed": seed, "pool": total, "same_task": compatible, "above_threshold": usable})
    return pd.DataFrame(rows)


def similarity_table(runs: dict, tables: dict) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Benzerlik ile stratejinin aktarılabilirliği (kaynak → hedef, aynı görev ve tohum)."""
    from src.experience_memory.retrieval import similarity

    prints = {(d, s): json.loads(r["memory_rows"][0]["profile_fingerprint"]) for (d, s, m), r in runs.items() if m == "C"}
    tasks = {d: r["task_type"] for (d, _, _), r in runs.items()}
    rows, parts = [], []
    for (source, seed), source_print in prints.items():
        for target in {d for d, _ in prints}:
            if target == source or tasks[target] != tasks[source]:
                continue
            value, detail = similarity(prints[(target, seed)], source_print)
            parts += [{"descriptor": k, "loss": v["weight"] - v["contribution"], "weight": v["weight"]} for k, v in detail.items()]
            row = {"source": source, "target": target, "task_type": tasks[source], "seed": seed, "similarity": value}
            a, b = tables.get((source, seed)), tables.get((target, seed))
            if a and b:
                shared = [k for k in a["scores"] if k in b["scores"]]
                sign = 1 if tasks[source] == "classification" else -1
                xs, ys = (sign * np.array([t["scores"][k]["cv"] for k in shared]) for t in (a, b))
                row["rank_correlation"] = float(spearmanr(xs, ys).statistic)
                best = keys_of(runs[(source, seed, "C")])[runs[(source, seed, "C")]["best_attempt_ordinal"] - 1]
                if best in b["scores"]:
                    score = sign * b["scores"][best]["cv"]
                    row["target_percentile"] = float(np.mean(ys <= score + 1e-12 * abs(score)))
                    row["gain_vs_first"] = relative_improvement(
                        b["scores"][best]["cv"], runs[(target, seed, "C")]["first_attempt_cv"], tasks[source])
            rows.append(row)
    return pd.DataFrame(rows), pd.DataFrame(parts)


def same_dataset_similarity(runs: dict) -> list[float]:
    from src.experience_memory.retrieval import similarity

    values = []
    for dataset in sorted({d for d, _, _ in runs}):
        prints = [json.loads(runs[(dataset, s, "C")]["memory_rows"][0]["profile_fingerprint"]) for s in SEEDS]
        values += [similarity(a, b)[0] for a, b in combinations(prints, 2)]
    return values


def explain_misses(sequences: pd.DataFrame, runs: dict, problems: dict, memories: dict) -> pd.DataFrame:
    """D'nin C'nin en iyi CV skoruna ulaşamadığı koşuların tek tek nedeni."""
    rows = []
    for item in sequences[sequences["missed_c_best"]].itertuples():
        c, d = runs[(item.dataset, item.seed, "C")], runs[(item.dataset, item.seed, "D")]
        problem = problems.get((item.dataset, item.seed))
        unstopped = problem and problem.loop(problem.policy, memories[(item.dataset, item.seed)], early_stop=False)
        recovers = None if not unstopped else not better(c["cv_primary"], unstopped["best"], c["task_type"])
        if item.d_termination == "early_stopping" and not item.memory_in_final_stale:
            cause = "arama yolu ayrıldı: bellek farklı bir başlangıç verdi, politika oradan C'nin stratejisine varmadan durdu"
        elif item.d_termination == "early_stopping":
            cause = ("erken durdurma: iyileşmeyen son 2 denemenin "
                     f"{item.memory_in_final_stale} tanesi bellekten")
        elif item.memory_attempts:
            cause = f"bütçe: {item.memory_attempts} bellek denemesi 5 hakkın içinden harcandı"
        else:
            cause = "diğer"
        c_best = c["attempts"][c["best_attempt_ordinal"] - 1]
        d_best = d["attempts"][d["best_attempt_ordinal"] - 1]
        rows.append({
            "dataset": item.dataset, "seed": item.seed, "cv_gap": item.cv_gap, "test_gap": item.test_gap,
            "c_to_best": item.c_to_best, "d_to_best": item.d_to_best, "d_attempts": item.d_attempts,
            "memory_attempts": item.memory_attempts, "cause": cause, "recovers_without_early_stop": recovers,
            "missing_change": ", ".join(f"{f}: {d_best[f]} → {c_best[f]}" for f in FIELDS if d_best[f] != c_best[f]),
        })
    return pd.DataFrame(rows)


def saving_ceiling(sequences: pd.DataFrame) -> list[dict]:
    """
    Orakıl üst sınırı: katalogdaki en iyi strateji ilk denenirse en iyiye 1. denemede
    ulaşılır, ardından iki iyileşmeyen denemeyle durulur (toplam 3).
    """
    rows = []
    for label, eligible in (("yalnızca bellek isabeti olan koşular", sequences["hit"]),
                            ("bütün koşular (isabet %100 olsaydı)", pd.Series(True, index=sequences.index))):
        for column, floor in (("c_to_best", 1), ("c_attempts", 1 + MAX_NO_IMPROVE)):
            saving = (sequences[column] - floor).clip(lower=0).where(eligible, 0)
            per_dataset = saving.groupby(sequences["dataset"]).mean()
            test = wilcoxon_exact(per_dataset)
            rows.append({"scenario": label, "measure": column, "c_mean": float(sequences[column].mean()),
                         "max_saving": float(per_dataset.mean()), "datasets_with_room": int((per_dataset > 0).sum()),
                         "best_possible_p": test.p_value})
    return rows


# ---------------------------------------------------------------------------
# H1: çeşitlilik, duyarlılık, geri bildirim, CV-test
# ---------------------------------------------------------------------------

def attempt_differences(runs: dict) -> pd.DataFrame:
    """C'de her denemenin, o ana kadarki en iyiye göre farkı."""
    rows = []
    for (dataset, seed, mode), run in runs.items():
        if mode != "C":
            continue
        best = run["attempts"][0]
        for attempt in run["attempts"][1:]:
            change = relative_improvement(attempt["cv_primary"], best["cv_primary"], run["task_type"])
            changed = [f for f in FIELDS if attempt[f] != best[f]]
            rows.append({"dataset": dataset, "seed": seed, "ordinal": attempt["ordinal"], "change": change,
                         "dimension": "+".join(changed), "value": "+".join(attempt[f] for f in changed),
                         "standard_error": best["fold_std"] / np.sqrt(5) / abs(best["cv_primary"])})
            if better(attempt["cv_primary"], best["cv_primary"], run["task_type"]):
                best = attempt
    return pd.DataFrame(rows)


def cv_test_table(runs: dict) -> pd.DataFrame:
    """Seçimin A'ya göre CV ve test kazancı (bütün koşular)."""
    rows = []
    for (dataset, seed, mode), run in runs.items():
        if mode in ("C", "D"):
            a, task = runs[(dataset, seed, "A")], run["task_type"]
            rows.append({"dataset": dataset, "seed": seed, "mode": mode, "changed": run["best_attempt_ordinal"] > 1,
                         "cv_gain": relative_improvement(run["cv_primary"], a["cv_primary"], task),
                         "test_gain": relative_improvement(run["test_primary"], a["test_primary"], task)})
    return pd.DataFrame(rows)


def headroom_table(runs: dict, tables: dict) -> pd.DataFrame:
    """Kataloğun sunduğu en fazla CV kazancı ve C'nin bunun ne kadarını bulduğu."""
    rows = []
    for (dataset, seed), table in tables.items():
        task, a, c = table["task_type"], runs[(dataset, seed, "A")], runs[(dataset, seed, "C")]
        scores = {k: v["cv"] for k, v in table["scores"].items()}
        unique = {v["canonical"]: v["cv"] for v in table["scores"].values()}
        gains = np.array([relative_improvement(v, a["cv_primary"], task) for v in unique.values()])
        top = best_of(scores.values(), task)
        base = strategy_key(a["attempts"][0])
        best_key = keys_of(c)[c["best_attempt_ordinal"] - 1]
        folds = [relative_improvement(n, r, task) for n, r in zip(table["scores"][best_key]["folds"], table["scores"][base]["folds"])]
        rows.append({
            "dataset": dataset, "task_type": task, "seed": seed, "effective_strategies": len(unique),
            "distinct_scores": len({float(f"{v:.9g}") for v in unique.values()}),
            "near_baseline_share": float(np.mean(np.abs(gains) < SMALL_GAIN)),
            "gain_iqr": float(np.subtract(*np.percentile(gains, [75, 25]))),
            "fold_std_relative": a["attempts"][0]["fold_std"] / abs(a["cv_primary"]),
            "max_gain_cv": relative_improvement(top, a["cv_primary"], task),
            "c_gain_cv": relative_improvement(c["cv_primary"], a["cv_primary"], task),
            "c_gain_test": relative_improvement(c["test_primary"], a["test_primary"], task),
            "folds_won": sum(f > 0 for f in folds),
            "best_strategy": min((k for k, v in scores.items() if v == top)),
        })
    return pd.DataFrame(rows)


def counterfactuals(runs: dict, problems: dict, memories: dict) -> pd.DataFrame:
    rows = []
    for (dataset, seed), problem in problems.items():
        c, d = runs[(dataset, seed, "C")], runs[(dataset, seed, "D")]
        actual = problem.loop(problem.policy)
        actual_d = problem.loop(problem.policy, memories[(dataset, seed)])
        if actual["keys"] != keys_of(c) or actual_d["keys"] != keys_of(d):
            raise ProtocolError(f"{dataset}/{seed}: benzetim kayıtlı C veya D dizisini üretmedi.")
        blind = problem.loop(lambda tried, history: problem.policy(tried, history, use_feedback=False))
        first = c["first_attempt_cv"]
        rng = np.random.default_rng([RANDOM_SEED, seed, sum(map(ord, dataset))])
        randoms = [problem.random_loop(rng) for _ in range(RANDOM_REPEATS)]

        def gain(value):
            return relative_improvement(value, first, problem.task)

        variants = {
            "C (gerçek)": actual, "C, geri bildirimsiz": blind,
            "C, erken durdurma yok": problem.loop(problem.policy, early_stop=False),
            "D (gerçek)": actual_d,
            "D, erken durdurma yok": problem.loop(problem.policy, memories[(dataset, seed)], early_stop=False),
        }
        for name, run in variants.items():
            rows.append({"dataset": dataset, "seed": seed, "variant": name, "gain_vs_first": gain(run["best"]),
                         "attempts": run["attempts"], "to_best": run["best_at"], "same_as_c": run["keys"] == actual["keys"]})
        rows.append({"dataset": dataset, "seed": seed, "variant": "Rastgele (200 tekrar ort.)",
                     "gain_vs_first": float(np.mean([gain(r["best"]) for r in randoms])),
                     "attempts": float(np.mean([r["attempts"] for r in randoms])),
                     "to_best": float(np.mean([r["best_at"] for r in randoms])), "same_as_c": False})
    return pd.DataFrame(rows)


# ---------------------------------------------------------------------------
# Çalıştırma
# ---------------------------------------------------------------------------

def diagnose() -> tuple[dict, dict[str, pd.DataFrame]]:
    verify_code_root()
    runs, tables, specs = load_runs(), load_tables(), {s["name"]: s for s in load_manifest()}
    names = list(specs)
    checked = verify_inputs(runs, tables)
    problems, memories = {}, {}
    for (dataset, seed), table in tables.items():
        problems[(dataset, seed)] = Problem(specs[dataset], seed, table)
        fingerprint = json.loads(runs[(dataset, seed, "C")]["memory_rows"][0]["profile_fingerprint"])
        memories[(dataset, seed)] = retrieve(runs, specs[dataset], seed, fingerprint, names)

    sequences = sequence_table(runs)
    pairs, parts = similarity_table(runs, tables)
    differences, headroom = attempt_differences(runs), headroom_table(runs, tables)
    selected = cv_test_table(runs)
    variants = counterfactuals(runs, problems, memories)
    frames = {
        "dizi_karsilastirma": sequences, "bellek_havuzu": pool_table(runs), "benzerlik_aktarim": pairs,
        "ulasilamayan_kosular": explain_misses(sequences, runs, problems, memories),
        "deneme_farklari": differences, "katalog_payi": headroom, "karsi_olgusal": variants,
        "cv_test_uyumu": selected, "tasarruf_tavani": pd.DataFrame(saving_ceiling(sequences)),
    }

    hits = sequences[sequences["hit"]]
    unordered = pairs.assign(pair=[" – ".join(sorted(p)) for p in zip(pairs["source"], pairs["target"])])
    by_pair = unordered.groupby(["task_type", "pair"])[["similarity", "rank_correlation"]].mean().reset_index()
    directed = pairs.groupby(["source", "target"])[["similarity", "target_percentile", "gain_vs_first"]].mean()
    loss = parts.groupby("descriptor")["loss"].mean()
    policy_moves = differences[differences["dimension"].str.count(r"\+") == 0]
    c_selected = selected[selected["mode"] == "C"]
    changed = c_selected[c_selected["changed"]]
    by_dataset = headroom.groupby("dataset")[["max_gain_cv", "c_gain_cv", "c_gain_test"]].mean()
    findings = {
        "exploratory": True, "src_sha256": source_tree_hash(CODE_ROOT),
        "verified_attempts": checked, "tables": len(tables),
        "h2": {
            "hit_runs": len(hits), "identical_hit": int(hits["identical"].sum()),
            "identical_miss": int(sequences[~sequences["hit"]]["identical"].sum()),
            "first_divergence": hits["first_divergence"].value_counts(dropna=False).sort_index().to_dict(),
            "first_strategy_same": int(hits["first_same"].sum()),
            "sequence_ratio": float(hits["sequence_ratio"].mean()), "jaccard": float(hits["jaccard"].mean()),
            "same_best_strategy": int(hits["same_best_strategy"].sum()), "best_from_memory": int(hits["best_from_memory"].sum()),
            "memory_attempts": int(hits["memory_attempts"].sum()), "memory_attempts_c_also_tried": int(hits["memory_known_to_c"].sum()),
            "policy_attempts": int(hits["policy_attempts"].sum()), "policy_attempts_new_vs_c": int(hits["policy_new_vs_c"].sum()),
            "policy_never_called": int((hits["policy_attempts"] == 0).sum()),
            "d_early_stopped": int((hits["d_termination"] == "early_stopping").sum()),
            "early_stop_with_memory_stale": int(((hits["d_termination"] == "early_stopping") & (hits["memory_in_final_stale"] > 0)).sum()),
            "cv_gap_hits": {"D iyi": int((hits["cv_gap"] > 1e-9).sum()), "eşit": int((hits["cv_gap"].abs() <= 1e-9).sum()),
                            "C iyi": int((hits["cv_gap"] < -1e-9).sum())},
            "similarity_same_dataset": [float(f(same_dataset_similarity(runs))) for f in (min, np.median, max)],
            "similarity_other_dataset": [float(f(pairs["similarity"])) for f in (min, np.median, max)],
            "similarity_loss_share": (loss / loss.sum()).sort_values(ascending=False).round(4).to_dict(),
            "similarity_vs_rank_correlation": float(by_pair[["similarity", "rank_correlation"]].dropna().corr("spearman").iloc[0, 1]),
            "similarity_vs_rank_correlation_by_task": {
                t: float(g[["similarity", "rank_correlation"]].dropna().corr("spearman").iloc[0, 1]) for t, g in by_pair.groupby("task_type")},
            "similarity_vs_target_percentile": float(directed[["similarity", "target_percentile"]].dropna().corr("spearman").iloc[0, 1]),
            "similarity_vs_gain": float(directed[["similarity", "gain_vs_first"]].dropna().corr("spearman").iloc[0, 1]),
            "pairs": by_pair.sort_values("similarity", ascending=False).to_dict("records"),
        },
        "h1": {
            "later_attempts": len(differences), "identical_score": int((differences["change"].abs() < 1e-9).sum()),
            "near_identical": int((differences["change"].abs() < SMALL_GAIN).sum()),
            "within_standard_error": int((differences["change"].abs() < differences["standard_error"]).sum()),
            "improved": int((differences["change"] > 1e-9).sum()),
            "improved_over_target": int((differences["change"] >= IMPROVEMENT_TARGET).sum()),
            "by_move": policy_moves.groupby(["dimension", "value"])["change"].agg(
                deneme="size", iyilesen=lambda s: int((s > 1e-9).sum()), ortalama="mean").reset_index().to_dict("records"),
            "catalog_size": len(full_catalog()), "catalog_dimensions": sum(len(v) > 1 for v in CATALOG.values()),
            "datasets_reaching_target_oracle_cv": sorted(by_dataset.index[by_dataset["max_gain_cv"] >= IMPROVEMENT_TARGET]),
            "datasets_reaching_target_c_cv": sorted(by_dataset.index[by_dataset["c_gain_cv"] >= IMPROVEMENT_TARGET]),
            "mean_max_gain_cv": float(by_dataset["max_gain_cv"].mean()), "mean_c_gain_cv": float(by_dataset["c_gain_cv"].mean()),
            "mean_c_gain_test": float(by_dataset["c_gain_test"].mean()),
            "cv_test_sign": {"seçim değişen koşu": len(changed), "testte iyi": int((changed["test_gain"] > 1e-9).sum()),
                             "testte aynı": int((changed["test_gain"].abs() <= 1e-9).sum()),
                             "testte kötü": int((changed["test_gain"] < -1e-9).sum())},
            "mean_cv_gain_changed": float(changed["cv_gain"].mean()), "mean_test_gain_changed": float(changed["test_gain"].mean()),
            "duplicate_rejections": {m: sum(r["duplicate_rejections"] for (_, _, k), r in runs.items() if k == m) for m in ("C", "D")},
            "runs_with_duplicates_c": sum(r["duplicate_rejections"] > 0 for (_, _, m), r in runs.items() if m == "C"),
            "cv_test_spearman_runs": float(changed[["cv_gain", "test_gain"]].corr("spearman").iloc[0, 1]),
        },
    }
    return findings, frames


TEMPLATE = DOCS_DIR / "tani" / "yorum.md"
DATASET_LABELS = [("max_gain_cv", "Katalog tavanı (CV)"), ("c_gain_cv", "C (CV)"), ("c_gain_test", "C (test)"),
                  ("fold_std_relative", "Kat std / skor"), ("gain_iqr", "Katalog çeyrek açıklığı")]


def _pct(value: float, digits: int = 2) -> str:
    return "—" if pd.isna(value) else f"%{value * 100:.{digits}f}".replace(".", ",").replace("%-", "−%")


def _num(value: float, digits: int = 2) -> str:
    return "—" if pd.isna(value) else f"{value:.{digits}f}".replace(".", ",").replace("-", "−")


def _markdown(headers: list[str], rows: list[list]) -> str:
    return "\n".join(["| " + " | ".join(headers) + " |", "|" + "---|" * len(headers)]
                     + ["| " + " | ".join(map(str, row)) + " |" for row in rows])


def markdown_tables(frames: dict[str, pd.DataFrame], findings: dict) -> dict[str, str]:
    headroom, variants, misses = frames["katalog_payi"], frames["karsi_olgusal"], frames["ulasilamayan_kosular"]
    grouped = headroom.groupby("dataset")
    mean = grouped.mean(numeric_only=True).sort_values("max_gain_cv", ascending=False)
    pivot = variants.pivot_table(index="dataset", columns="variant", values="gain_vs_first").loc[mean.index]
    summary = variants.groupby(["variant", "dataset"])[["gain_vs_first", "attempts", "to_best"]].mean().groupby("variant").mean()
    pool = frames["bellek_havuzu"].groupby("dataset").mean(numeric_only=True)
    hits = frames["dizi_karsilastirma"].groupby("dataset").agg(
        hit=("hit", "sum"), top=("top_similarity", "mean"), same=("identical", "sum"), div=("first_divergence", "median"),
        jac=("jaccard", "mean"), missed=("missed_c_best", "sum"), c=("c_to_best", "mean"), d=("d_to_best", "mean"))
    return {
        "pay": _markdown(
            ["Veri seti", "Tohum", "Etkili strateji", "Farklı skor", *(label for _, label in DATASET_LABELS)],
            [[name, len(grouped.get_group(name)), _num(row["effective_strategies"], 0), _num(row["distinct_scores"], 0),
              *(_pct(row[c]) for c, _ in DATASET_LABELS)] for name, row in mean.iterrows()]),
        "karsi_olgusal": _markdown(["Veri seti", *pivot.columns],
                                   [[name, *map(_pct, row)] for name, row in pivot.iterrows()]
                                   + [["**Ortalama**", *(f"**{_pct(v)}**" for v in pivot.mean())]]),
        "karsi_ozet": _markdown(["Döngü", "İlk denemeye göre CV kazancı", "Deneme", "En iyiye ulaşma"],
                                [[name, _pct(r["gain_vs_first"]), _num(r["attempts"]), _num(r["to_best"])] for name, r in summary.iterrows()]),
        "bellek": _markdown(
            ["Veri seti", "İsabet (5 tohum)", "En yüksek benzerlik", "Eşik üstü deneyim", "C=D dizisi", "İlk ayrılma (ortanca)",
             "Jaccard", "C'nin en iyisine ulaşamayan", "En iyiye ulaşma C → D"],
            [[n, int(r["hit"]), _num(r["top"], 3), _num(pool.loc[n, "above_threshold"], 1), int(r["same"]), _num(r["div"], 0), _num(r["jac"]),
              int(r["missed"]), f"{_num(r['c'], 1)} → {_num(r['d'], 1)}"] for n, r in hits.iterrows()]),
        "ulasilamayan": _markdown(
            ["Veri seti", "Tohum", "CV farkı", "Test farkı", "D deneme (bellek)", "Neden", "Erken durdurma olmasa ulaşır mı", "D'nin en iyisi → C'nin en iyisi"],
            [[r.dataset, r.seed, _pct(r.cv_gap, 4), _pct(r.test_gap), f"{r.d_attempts} ({r.memory_attempts})", r.cause,
              {True: "evet", False: "hayır", None: "—"}[r.recovers_without_early_stop], r.missing_change] for r in misses.itertuples()]),
        "tavan": _markdown(["Senaryo", "Ölçüt", "C ortalaması", "En çok tasarruf", "Payı olan veri seti", "Ulaşılabilecek en küçük p"],
                           [[r.scenario, {"c_to_best": "en iyiye ulaşma", "c_attempts": "toplam deneme"}[r.measure], _num(r.c_mean),
                             _num(r.max_saving), r.datasets_with_room, _num(r.best_possible_p, 4)] for r in frames["tasarruf_tavani"].itertuples()]),
        "hamleler": _markdown(["Boyut", "Yeni değer", "Deneme", "İyileştiren", "Ortalama CV değişimi"],
                              [[m["dimension"], m["value"], m["deneme"], m["iyilesen"], _pct(m["ortalama"])] for m in findings["h1"]["by_move"]]),
        "benzerlik": _markdown(["Çift", "Benzerlik", "Strateji sıralaması uyumu (Spearman)"],
                               [[m["pair"], _num(m["similarity"], 3), _num(m["rank_correlation"])] for m in findings["h2"]["pairs"]]),
    }


def write_outputs(findings: dict, frames: dict[str, pd.DataFrame], docs_dir: Path = DOCS_DIR, template: Path = TEMPLATE) -> None:
    """CSV'leri, bulguları ve yorum şablonundan üretilen belgeyi yazar."""
    folder = Path(docs_dir) / "tani"
    folder.mkdir(parents=True, exist_ok=True)
    for name, frame in frames.items():
        frame.to_csv(folder / f"{name}.csv", index=False, float_format="%.10g", lineterminator="\n")
    (folder / "bulgular.json").write_text(json.dumps(findings, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    text = Path(template).read_text(encoding="utf-8")
    for name, table in markdown_tables(frames, findings).items():
        text = text.replace("{{" + name + "}}", table)
    if "{{" in text:
        raise ValueError("Yorum şablonunda karşılığı olmayan tablo var.")
    (Path(docs_dir) / "tani_h1_h2.md").write_text(text, encoding="utf-8")


def main() -> int:
    findings, frames = diagnose()
    write_outputs(findings, frames)
    print(f"{findings['verified_attempts']} kayıtlı deneme doğrulandı, {findings['tables']} katalog tablosu → {DOCS_DIR / 'tani_h1_h2.md'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
