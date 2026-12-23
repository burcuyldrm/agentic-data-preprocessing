"""Deneyim belleği istatistikleri ve sıralaması: macro F1 ile RMSE karıştırılmaz."""

import pytest
from fastapi.testclient import TestClient

from src.api.dependencies import get_current_user, get_db
from src.api.main import app
from src.memory import init_db


@pytest.fixture
def client(tmp_path):
    db_file = str(tmp_path / "mem.db")
    conn = init_db(db_file)
    conn.execute(
        "INSERT INTO preprocessing_strategies (id, imputation_numeric, imputation_categorical, "
        "scaling_method, encoding_method, strategy_signature) "
        "VALUES (1, 'median', 'most_frequent', 'standard', 'onehot', 's')")
    conn.commit()

    def override_get_db():
        c = init_db(db_file)
        try:
            yield c
        finally:
            c.close()

    app.dependency_overrides[get_db] = override_get_db
    app.dependency_overrides[get_current_user] = lambda: {"id": 1, "email": "x@test.com"}
    with TestClient(app) as c:
        c.conn = conn
        yield c
    app.dependency_overrides.clear()
    conn.close()


def _add(client, task, avg, best):
    client.conn.execute(
        "INSERT INTO experience_memory (profile_hash, strategy_id, problem_type, cv_score_avg, cv_score_best) "
        "VALUES (?, 1, ?, ?, ?)", (f"{task}-{avg}", task, avg, best))
    client.conn.commit()


@pytest.fixture
def filled(client):
    for avg, best in ((0.70, 0.75), (0.90, 0.92)):
        _add(client, "classification", avg, best)
    for avg, best in ((50.0, 45.0), (10.0, 8.0)):
        _add(client, "regression", avg, best)
    return client


def test_stats_separate_tasks_and_keep_legacy_fields(filled):
    s = filled.get("/memory/stats").json()
    assert (s["total_entries"], s["unique_profiles"], s["classification"], s["regression"]) == (4, 4, 2, 2)
    assert s["avg_cv_score"] == pytest.approx(0.80) and s["best_cv_score"] == 0.92
    reg = s["by_task"]["regression"]
    assert reg["avg_cv_score"] == pytest.approx(30.0) and reg["best_cv_score"] == 8.0
    assert reg["primary_metric"] == "rmse" and reg["higher_is_better"] is False
    assert s["by_task"]["classification"]["best_cv_score"] == 0.92


def test_stats_without_classification_do_not_report_rmse_as_score(client):
    _add(client, "regression", 12.0, 11.0)
    s = client.get("/memory/stats").json()
    assert s["avg_cv_score"] is None and s["best_cv_score"] is None
    assert s["by_task"]["regression"]["best_cv_score"] == 11.0


@pytest.mark.parametrize("sort_by,reg,cls", [
    ("cv_score_avg", [10.0, 50.0], [0.90, 0.70]),
    ("cv_score_best", [8.0, 45.0], [0.92, 0.75]),
])
def test_list_puts_best_first_per_task(filled, sort_by, reg, cls):
    def scores(**params):
        rows = filled.get("/memory", params={"sort_by": sort_by, **params}).json()
        return [r[sort_by] for r in rows]

    assert scores(problem_type="regression") == reg
    assert scores(problem_type="classification") == cls
    assert scores() == cls + reg
