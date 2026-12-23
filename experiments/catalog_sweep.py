"""
Keşifsel tanı: strateji kataloğunun tamamını yalnızca CV ile puanlar.

  python -m experiments.catalog_sweep --workers 2
  python -m experiments.catalog_sweep --datasets adult --seeds 42

Sonradan yapılan analizdir; hipotez kararına girmez. Orkestratörle aynı bölme,
aynı katlar ve aynı değerlendirme fonksiyonu kullanılır. TEST BÖLÜMÜ HİÇ
PUANLANMAZ. Çıktı: experiments/results/tani_katalog/<veri seti>__s<tohum>.json
"""

from __future__ import annotations

import argparse
import json
import multiprocessing
import os
import time
import warnings
from concurrent.futures import ProcessPoolExecutor, as_completed
from itertools import product
from pathlib import Path

from experiments import CODE_ROOT, verify_code_root
from experiments.download_datasets import load_manifest, verify_local
from experiments.protocol import N_CV_SPLITS, SEEDS
from experiments.run_grid import RESULTS_DIR, THREAD_VARS, atomic_write, source_tree_hash

SWEEP_DIR = RESULTS_DIR / "tani_katalog"

CATALOG = {
    "imputation_numeric": ("mean", "median", "knn"),
    "imputation_categorical": ("most_frequent", "constant"),
    "scaling_method": ("standard", "robust", "minmax", "none"),
    "encoding_method": ("onehot",),
    "outlier_handling": ("none", "clip", "remove"),
    "feature_selection": ("none", "variance_threshold", "selectkbest"),
}
FIELDS = tuple(CATALOG)


def strategy_key(strategy: dict) -> str:
    return "|".join(str(strategy[f]) for f in FIELDS)


def full_catalog() -> list[dict]:
    return [dict(zip(FIELDS, values)) for values in product(*CATALOG.values())]


def canonical(strategy: dict, facts: dict) -> dict:
    """Bu eğitim bölümünde etkisi kesin olarak bulunmayan alanları tek değere indirger."""
    reduced = dict(strategy)
    if not facts["numeric_missing"]:
        reduced["imputation_numeric"] = "median"
    if not facts["categorical_missing"]:
        reduced["imputation_categorical"] = "most_frequent"
    return reduced


def sweep(name: str, seed: int) -> dict:
    import pandas as pd

    from src.agents.analysis_agent import AnalysisAgent
    from src.evaluation.metrics import build_preprocessor_from_strategy, evaluate_strategy

    verify_code_root()
    spec = next(s for s in load_manifest() if s["name"] == name)
    agent = AnalysisAgent()
    data = agent.prepare(pd.read_csv(verify_local(spec)), spec["target"], spec["task_type"], seed)
    facts = {
        "numeric_missing": bool(data.numeric_cols) and bool(data.X_train[data.numeric_cols].isna().any().any()),
        "categorical_missing": bool(data.categorical_cols) and bool(
            data.X_train[data.categorical_cols].isna().any().any()),
    }
    started, cache, rows = time.time(), {}, {}
    for strategy in full_catalog():
        allowed, _ = agent.check_strategy(strategy, data)
        if not allowed:
            continue
        reduced = canonical(strategy, facts)
        key = strategy_key(reduced)
        if key not in cache:
            with warnings.catch_warnings():
                warnings.simplefilter("ignore")
                result = evaluate_strategy(
                    data.X_train, data.y_train,
                    build_preprocessor_from_strategy(reduced, data.numeric_cols, data.categorical_cols, spec["task_type"]),
                    spec["task_type"], n_splits=N_CV_SPLITS, random_seed=seed,
                    remove_outlier_rows=reduced["outlier_handling"] == "remove", numeric_cols=data.numeric_cols,
                )
            cache[key] = {"cv": result["cv_primary_score"], "folds": result["cv_scores_detail"]["fold_scores"]}
        rows[strategy_key(strategy)] = {**cache[key], "canonical": key}
    return {
        "dataset": name, "task_type": spec["task_type"], "seed": seed, "facts": facts, "scores": rows,
        "evaluated": len(cache), "allowed": len(rows), "src_sha256": source_tree_hash(CODE_ROOT),
        "duration_seconds": time.time() - started, "exploratory": True, "test_used": False,
    }


def main(argv: list[str] | None = None) -> int:
    names = [s["name"] for s in load_manifest()]
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--datasets", nargs="+", choices=names, default=names)
    parser.add_argument("--seeds", nargs="+", type=int, choices=SEEDS, default=list(SEEDS))
    parser.add_argument("--workers", type=int, default=1, choices=(1, 2))
    args = parser.parse_args(argv)
    for var in THREAD_VARS:
        os.environ[var] = "1"
    jobs = [(n, s) for s in args.seeds for n in args.datasets if not (SWEEP_DIR / f"{n}__s{s}.json").is_file()]
    with ProcessPoolExecutor(args.workers, mp_context=multiprocessing.get_context("spawn")) as pool:
        futures = {pool.submit(sweep, *job): job for job in jobs}
        for future in as_completed(futures):
            record = future.result()
            path = Path(SWEEP_DIR) / f"{record['dataset']}__s{record['seed']}.json"
            atomic_write(path, json.dumps(record))
            print(f"{path.name:<32} {record['evaluated']:>4} etkili / {record['allowed']} izinli  "
                  f"{record['duration_seconds']:.0f} sn", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
