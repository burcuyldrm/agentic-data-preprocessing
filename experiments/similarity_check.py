"""
Bellek havuzunun yapısal denetimi: hangi veri seti hangisinden deneyim alabilir?

Yalnızca eğitim bölümü profillerini kullanır; model eğitmez, skor okumaz.

  python -m experiments.similarity_check
"""

from __future__ import annotations

import json

import pandas as pd

from experiments.download_datasets import load_manifest, verify_local
from experiments.protocol import SEEDS
from src.agents.analysis_agent import AnalysisAgent
from src.experience_memory.retrieval import DEFAULT_THRESHOLD, compute_fingerprint, similarity


def pairwise_similarity(specs: list[dict], seed: int) -> dict[str, dict[str, float]]:
    """Her hedef için aynı görev türündeki kaynakların benzerliği."""
    agent, prints = AnalysisAgent(), {}
    for spec in specs:
        prepared = agent.prepare(pd.read_csv(verify_local(spec)), spec["target"], spec["task_type"], seed)
        prints[spec["name"]] = compute_fingerprint(prepared.extended_profile, list(prepared.dropped_columns))
    return {
        a["name"]: {
            b["name"]: similarity(prints[a["name"]], prints[b["name"]])[0]
            for b in specs if b["name"] != a["name"] and b["task_type"] == a["task_type"]
        }
        for a in specs
    }


def main() -> int:
    specs, summary = load_manifest(), {}
    for seed in SEEDS:
        for target, sims in pairwise_similarity(specs, seed).items():
            item = summary.setdefault(target, {"hit_seeds": 0, "max_similarity": [], "sources": set()})
            above = {name for name, value in sims.items() if value >= DEFAULT_THRESHOLD}
            item["hit_seeds"] += bool(above)
            item["max_similarity"].append(max(sims.values()))
            item["sources"] |= above
    for target, item in summary.items():
        print(json.dumps({
            "hedef": target, "isabet_tohum": f"{item['hit_seeds']}/{len(SEEDS)}",
            "en_yuksek_benzerlik": [min(item["max_similarity"]), max(item["max_similarity"])],
            "kaynaklar": sorted(item["sources"]),
        }, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
