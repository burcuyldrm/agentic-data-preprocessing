"""Deney testleri için sentetik veri; gerçek deney sonucu değildir."""

import json

import numpy as np
import pandas as pd

from experiments.download_datasets import sha256_file
from experiments.protocol import protocol_hash
from experiments.run_grid import ATTEMPT_FIELDS, RESULT_FIELDS


def make_specs(data_dir) -> list[dict]:
    """Dört küçük CSV: ikisi sınıflandırma, ikisi regresyon."""
    specs = []
    for i, (name, task) in enumerate([("k1", "classification"), ("k2", "classification"),
                                      ("r1", "regression"), ("r2", "regression")]):
        rng = np.random.default_rng(i)
        df = pd.DataFrame({"x1": rng.normal(size=80), "x2": rng.exponential(size=80), "g": rng.choice(["a", "b"], 80)})
        df.loc[df.index % 9 == 0, "x1"] = np.nan
        signal = df["x1"].fillna(0) + df["x2"] + rng.normal(scale=0.3, size=80)
        df["y"] = np.where(signal > signal.median(), "e", "h") if task == "classification" else signal
        path = data_dir / f"{name}.csv"
        df.to_csv(path, index=False)
        specs.append({"name": name, "task_type": task, "target": "y", "csv_sha256": sha256_file(path)})
    return specs


def write_results(out_dir, *, gain=0.05, d_loss=0.0, c_attempts=4, d_attempts=2, drop=(), fail=(), smoke=False):
    """C'nin A ve B'ye üstünlüğü ve D'nin deneme sayısı bilinen yapay sonuç dosyaları yazar."""
    datasets = [(f"k{i}", "classification") for i in range(5)] + [(f"r{i}", "regression") for i in range(5)]
    seeds, rows, attempts = [1, 2, 3, 4, 5], [], []
    for i, (name, task) in enumerate(datasets):
        for seed in seeds:
            base = 0.6 + 0.01 * i + 0.002 * seed
            for mode in "ABCD":
                if (name, seed, mode) in drop:
                    continue
                change = {"A": 0.0, "B": 0.0, "C": gain, "D": gain - d_loss}[mode] * (1 + 0.05 * i)
                score = base * (1 + change) if task == "classification" else base * (1 - change)
                count = {"A": 1, "B": 1, "C": c_attempts, "D": d_attempts}[mode]
                failed = (name, seed, mode) in fail
                rows.append({
                    "dataset": name, "task_type": task, "seed": seed, "mode": mode, "client": "rule_based",
                    "status": "failed" if failed else "success", "primary_metric": "x",
                    "cv_primary": None if failed else score, "test_primary": None if failed else score,
                    "test_secondary": None if failed else score, "first_attempt_cv": base,
                    "evaluated_attempts": count, "best_attempt_ordinal": count, "duplicate_rejections": 0,
                    "duration_seconds": 1.0, "strategy_calls": count, "provider_calls": 0,
                    "memory_hit": True if mode == "D" else None, "test_evaluations": 1, "convergence_warnings": 0,
                    "split_sha256": f"{name}-{seed}", "previous_failures": 0, "termination_reason": "early_stopping",
                    "error": "yapay | hata" if failed else None,
                })
                attempts += [{"dataset": name, "seed": seed, "mode": mode, "ordinal": n, "status": "success",
                              "cv_primary": score if n == count else base} for n in range(1, count + 1)]
    out_dir.mkdir(parents=True, exist_ok=True)
    pd.DataFrame(rows).reindex(columns=RESULT_FIELDS).to_csv(out_dir / "results.csv", index=False)
    pd.DataFrame(attempts).reindex(columns=ATTEMPT_FIELDS).to_csv(out_dir / "attempts.csv", index=False)
    (out_dir / "config.json").write_text(json.dumps({
        "client": "rule_based", "smoke": smoke, "protocol_sha256": protocol_hash(), "src_sha256": "x", "git_sha": "x",
        "git_dirty": False, "python": "3", "packages": {},
        "planned": {"datasets": [d for d, _ in datasets], "seeds": seeds, "modes": list("ABCD")},
    }), encoding="utf-8")
    return out_dir
