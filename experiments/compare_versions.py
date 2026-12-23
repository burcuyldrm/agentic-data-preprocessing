"""
v1 ve v2 deterministik ızgaralarının karşılaştırması (docs/deneyler/protokol_v2_ek.md, 4. ve 5. bölüm).

  python -m experiments.compare_versions

A/B bütünlüğünü denetler; C–D deneme farkını üç biçimde verir: v1 kaydedildiği
gibi, v1 etkisiz denemeler v2 kuralıyla sayılmadan, v2. Betimseldir.
"""

from __future__ import annotations

import json
from pathlib import Path

import pandas as pd

from experiments.catalog_sweep import FIELDS
from experiments.diagnose import load_runs
from experiments.download_datasets import load_manifest, verify_local
from experiments.protocol import ROOT, ProtocolError
from experiments.run_grid import RESULTS_DIR

SAME_FIELDS = ("cv_primary", "cv_secondary", "test_primary", "test_secondary", "split_sha256", "best_strategy",
               "train_rows", "test_rows")
OUT_DIR = ROOT / "docs" / "deneyler" / "sonuclar" / "rule_based_v2"


def identical(a: dict, b: dict) -> bool:
    return all(a[f] == b[f] for f in SAME_FIELDS)


def recount(run: dict, signature) -> dict:
    """Aynı etkiyi yapan yinelenmiş denemeler sayılmadan deneme sayıları."""
    seen, total, to_best = set(), 0, None
    for attempt in run["attempts"]:
        key = signature({f: attempt[f] for f in FIELDS})
        if key not in seen:
            seen.add(key)
            total += 1
        if attempt["ordinal"] == run["best_attempt_ordinal"]:
            to_best = total
    return {"total": total, "to_best": to_best, "no_effect": len(run["attempts"]) - total}


def compare_versions(v1: dict, v2: dict) -> tuple[pd.DataFrame, dict]:
    from src.agents.analysis_agent import AnalysisAgent

    if set(v1) != set(v2):
        raise ProtocolError("v1 ve v2 aynı koşuları içermiyor.")
    broken = [k for k in v1 if k[2] in "AB" and not identical(v1[k], v2[k])]
    if broken:
        raise ProtocolError(f"A/B koşuları v1 ile aynı değil: {broken}")
    agent, rows = AnalysisAgent(), []
    for spec in load_manifest():
        frame = pd.read_csv(verify_local(spec))
        for seed in sorted({k[1] for k in v1}):
            data = agent.prepare(frame, spec["target"], spec["task_type"], seed)
            for mode in "CD":
                key = (spec["name"], seed, mode)
                old, new = v1[key], v2[key]
                counted, check = (recount(r, lambda s: agent.effective_signature(s, data)) for r in (old, new))
                if check["no_effect"]:
                    raise ProtocolError(f"{key}: v2'de etkisiz deneme sayılmış.")
                rows.append({
                    "dataset": spec["name"], "seed": seed, "mode": mode, "hit": bool(v2[(spec["name"], seed, "D")]["memory_hit"]),
                    "same_result": identical(old, new), "v1_no_effect": counted["no_effect"],
                    "v1_total": old["evaluated_attempts"], "v1_recount_total": counted["total"], "v2_total": new["evaluated_attempts"],
                    "v1_to_best": old["best_attempt_ordinal"], "v1_recount_to_best": counted["to_best"],
                    "v2_to_best": new["best_attempt_ordinal"],
                    "v1_slots": old["loop_slots_used"], "v2_slots": new["loop_slots_used"],
                    "v2_duplicate_rejections": new["duplicate_rejections"],
                })
    table = pd.DataFrame(rows)
    means = table.groupby("mode").mean(numeric_only=True).drop(columns=["seed", "hit", "same_result"])
    summary = {
        "ab_identical": sum(k[2] in "AB" for k in v1),
        "same_result": table.groupby("mode")["same_result"].sum().to_dict(),
        "no_effect_attempts": table.groupby("mode")["v1_no_effect"].sum().to_dict(),
        "runs_with_no_effect": table[table["v1_no_effect"] > 0].groupby("mode").size().to_dict(),
        "means": means.round(4).to_dict("index"),
        "c_minus_d": (means.loc["C"] - means.loc["D"]).round(4).to_dict(),
    }
    return table, summary


def main() -> int:
    table, summary = compare_versions(load_runs(), load_runs(RESULTS_DIR / "rule_based_v2" / "runs"))
    Path(OUT_DIR).mkdir(parents=True, exist_ok=True)
    table.to_csv(OUT_DIR / "v1_v2_karsilastirma.csv", index=False, lineterminator="\n")
    (OUT_DIR / "v1_v2_karsilastirma.json").write_text(json.dumps(summary, ensure_ascii=False, indent=1, default=int) + "\n", encoding="utf-8")
    print(json.dumps(summary, ensure_ascii=False, indent=1, default=int))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
