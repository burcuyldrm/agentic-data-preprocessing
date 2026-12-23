"""
Veri sızıntısı testleri.

Yöntem: test bölümünün özellikleri ve (ayrıca) hedefi bozulur; eğitim bölümüne
dayanan hiçbir çıktı (CV, strateji, profil, parmak izi, bellek) değişmemelidir.
Test skorunun değişmesi, bozmanın gerçekten test satırlarına ulaştığını kanıtlar.
"""

import json

import numpy as np
import pytest

from src.datasets.split import split_dataset
from tests.integration.orchestration.helpers import attempts_view, make_frame, query, run, write_csv


def _corrupt_test_rows(df, task, seed, target=False):
    """
    Yalnızca hold-out satırlarını bozar. Sınıflandırmada hedef bozulmaz: tabakalı
    bölme etiketlere bağlı olduğundan bölmenin kendisi değişirdi.
    """
    _, X_test, _, _ = split_dataset(df, "target", task_type=task, random_state=seed)
    bad = df.copy()
    numeric = ["x1", "x2", "x3"]
    if target:
        bad.loc[X_test.index, "target"] = 1e6
    else:
        signs = np.where(np.arange(len(X_test)) % 2 == 0, 1e9, -1e9)
        for col in numeric:
            bad.loc[X_test.index, col] = signs
        bad.loc[X_test.index, "cat"] = "gorulmemis_kategori"
    return bad


def _memory_rows(db, run_id):
    ignored = {"id", "created_at", "duration_seconds", "dataset_hash", "analysis_run_id", "dataset_id"}
    rows = query(db, "SELECT * FROM memory_experiences WHERE analysis_run_id = ? ORDER BY attempt_number", (run_id,))
    return [{k: v for k, v in r.items() if k not in ignored} for r in rows]


def _profile(db, run_id):
    return json.loads(query(db, "SELECT extended_profile FROM analysis_runs WHERE id = ?", (run_id,))[0]["extended_profile"])


@pytest.mark.parametrize("task,corrupt_target", [
    ("classification", False), ("regression", False), ("regression", True),
])
@pytest.mark.parametrize("mode", ["A", "B", "C", "D"])
def test_corrupting_holdout_changes_only_the_test_score(tmp_path, mode, task, corrupt_target):
    clean = make_frame(1, task=task)
    dirty = _corrupt_test_rows(clean, task, seed=42, target=corrupt_target)
    out = []
    for name, frame in (("temiz", clean), ("bozuk", dirty)):
        db = tmp_path / f"{name}.db"
        run(write_csv(make_frame(99, task=task), tmp_path / "gecmis.csv"), db, "C")  # D için bellek
        events = []
        result, _ = run(write_csv(frame, tmp_path / f"{name}.csv"), db, mode, events=events)
        assert result.status == "completed", result.error_message
        hashes = query(db, "SELECT profile_hash FROM dataset_profiles WHERE dataset_id = ?", (result.dataset_id,))
        out.append((result, _profile(db, result.run_id), _memory_rows(db, result.run_id), hashes))
    (r1, p1, m1, h1), (r2, p2, m2, h2) = out

    assert r1.final_test_scores != r2.final_test_scores  # bozma gerçekten etkili
    assert attempts_view(r1) == attempts_view(r2)
    assert r1.best_strategy == r2.best_strategy
    assert p1 == p2 and p1["fingerprint"] == p2["fingerprint"]
    assert h1 == h2 and h1
    assert m1 == m2
    if mode == "D":
        assert r1.memory["hit"] and r1.memory["retrieved"] == r2.memory["retrieved"]


def test_same_dataset_is_excluded_from_retrieval(tmp_path):
    csv, db = write_csv(make_frame(1), tmp_path / "v.csv"), tmp_path / "t.db"
    run(csv, db, "C", seed=1)
    result, _ = run(csv, db, "D", seed=2)
    assert result.memory["hit"] is False
    assert result.memory["considered_runs"] == 0
    assert result.memory["excluded"]["same_dataset"] > 0


def test_same_content_hash_is_excluded_even_under_another_dataset_id(tmp_path):
    csv, db = write_csv(make_frame(1), tmp_path / "v.csv"), tmp_path / "t.db"
    run(csv, db, "C")
    other, _ = run(write_csv(make_frame(5), tmp_path / "o.csv"), db, "A")
    # Aynı içerik geçmişte farklı bir dataset_id altında kaydedilmiş gibi davranılır.
    import sqlite3
    with sqlite3.connect(db) as conn:
        conn.execute("UPDATE memory_experiences SET dataset_id = ?", (other.dataset_id,))
    result, _ = run(csv, db, "D")
    assert result.memory["hit"] is False
    assert result.memory["excluded"]["same_content_hash"] > 0
    assert result.memory["excluded"]["same_dataset"] == 0


def test_test_score_never_reaches_memory_or_strategy_client(tmp_path):
    from src.llm_client import RuleBasedStrategyClient

    received = []

    class _Spy(RuleBasedStrategyClient):
        def suggest_strategy(self, *args, feedback=None, **kwargs):
            received.append(json.dumps(feedback, default=str))
            return super().suggest_strategy(*args, feedback=feedback, **kwargs)

    csv, db = write_csv(make_frame(1), tmp_path / "v.csv"), tmp_path / "t.db"
    events = []
    result, _ = run(csv, db, "C", llm=_Spy(), events=events)
    primary = result.final_test_scores["final_test_primary_score"]
    assert primary not in [a.cv_primary_score for a in result.attempts]

    stored = [query(db, f"SELECT * FROM {t}") for t in ("memory_experiences", "experience_memory", "memory_retrievals")]
    values = [v for rows in stored for row in rows for v in row.values()]
    assert primary not in values
    text = json.dumps(stored, default=str) + "".join(received)
    assert repr(primary) not in text and "final_test" not in text

    # Test değerlendirmesi bir kez ve tüm bellek yazımlarından sonra yapılır.
    kinds = [e[1] for e in events]
    assert kinds.count("final_evaluation_completed") == 1
    last_write = max(i for i, k in enumerate(kinds) if k == "experience_saved")
    assert kinds.index("final_evaluation_started") > last_write
