"""Orkestrasyon entegrasyon testlerinin ortak veri ve çalıştırma yardımcıları."""

import json
import sqlite3

import numpy as np
import pandas as pd

from src.llm_client import RuleBasedStrategyClient
from src.orchestration.config import OrchestratorConfig
from src.orchestration.runner import Orchestrator


def make_frame(seed: int = 0, n: int = 160, task: str = "classification") -> pd.DataFrame:
    """Eksik değer, aykırı değer ve kategorik sütun içeren küçük sentetik veri."""
    rng = np.random.default_rng(seed)
    x1, x2, x3 = rng.normal(size=n), rng.normal(size=n), rng.exponential(size=n) ** 2
    df = pd.DataFrame({
        "x1": x1, "x2": x2, "x3": x3,
        "cat": rng.choice(["a", "b", "c"], size=n),
    })
    signal = x1 + 0.6 * x2 + 0.3 * np.log1p(x3) + rng.normal(scale=0.5, size=n)
    df["target"] = np.where(signal > 0.2, "yes", "no") if task == "classification" else signal
    df.loc[rng.choice(n, n // 10, replace=False), "x2"] = np.nan
    df.loc[rng.choice(n, n // 12, replace=False), "cat"] = np.nan
    return df


def write_csv(df: pd.DataFrame, path) -> str:
    df.to_csv(path, index=False)
    return str(path)


def run(csv_path, db_path, mode="C", seed=42, llm=None, events=None, **cfg):
    """Tek çalıştırma; (sonuç, orkestratör) döndürür."""
    orch = Orchestrator(
        llm_client=llm or RuleBasedStrategyClient(),
        config=OrchestratorConfig(experiment_mode=mode, random_seed=seed, n_cv_splits=3, **cfg),
    )
    emit = None if events is None else (lambda *event: events.append(event))
    result = orch.run(csv_path, "target", str(db_path), emit=emit)
    return result, orch


def query(db_path, sql, params=()):
    conn = sqlite3.connect(str(db_path))
    conn.row_factory = sqlite3.Row
    try:
        return [dict(r) for r in conn.execute(sql, params)]
    finally:
        conn.close()


def attempts_view(result) -> list:
    return [
        (a.attempt_number, json.dumps(a.strategy, sort_keys=True), a.status,
         a.cv_primary_score, a.cv_secondary_score, a.decision_source, a.rationale)
        for a in result.attempts
    ]
