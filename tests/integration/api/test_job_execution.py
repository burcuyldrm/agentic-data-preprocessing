"""
BE-02 / FR-09 — Eşzamanlı iş sınırı, hata ve yeniden başlatma senaryoları, GET /results/{job_id}.
"""

from __future__ import annotations

import threading
import time

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

import src.config as _cfg
from src.api.dependencies import get_db
from src.api.main import app
from src.api.routers import runs as runs_router
from src.api.routers.analysis import mark_interrupted_jobs
from src.memory import init_db
from src.workflow.executor import DEFAULT_MAX_CONCURRENT_JOBS, job_executor, max_concurrent_jobs
from tests.integration.api.test_workflow_api import _csv, _login, _start, _upload, client  # noqa: F401


@pytest.fixture
def results_client(client):  # noqa: F811
    """/results yönlendiricisi; main.py'den bağımsız olarak aynı DB ile bağlanır."""
    api = FastAPI()
    api.include_router(runs_router.results_router)
    api.dependency_overrides[get_db] = app.dependency_overrides[get_db]
    return TestClient(api)


@pytest.fixture
def blocked_jobs(monkeypatch):
    """İş akışını, test izin verene kadar bekleyen kontrollü bir işle değiştirir."""
    release, lock = threading.Event(), threading.Lock()
    state = {"active": 0, "peak": 0, "started": []}

    def fake_job(job_id, request, user_id, db_path):
        with lock:
            state["active"] += 1
            state["peak"] = max(state["peak"], state["active"])
            state["started"].append(job_id)
        conn = init_db(db_path)
        conn.execute("UPDATE async_jobs SET current_stage = 'running' WHERE job_id = ?", (job_id,))
        conn.commit()
        assert release.wait(30)
        conn.execute("UPDATE async_jobs SET status = 'completed', current_stage = 'done' WHERE job_id = ?",
                     (job_id,))
        conn.commit()
        conn.close()
        with lock:
            state["active"] -= 1

    monkeypatch.setattr("src.api.routers.analysis.run_workflow_job", fake_job)
    state["release"] = release
    yield state
    release.set()
    assert job_executor.wait_idle(30)


def _post_async(client, headers, seed=1, data=None, name="d.csv"):  # noqa: F811
    return client.post("/analysis/run-async", headers=headers,
                       files={"file": (name, data if data is not None else _csv(seed), "text/csv")},
                       data={"target": "target", "experiment_mode": "A", "llm_mode": "deterministic"})


def _phase(client, headers, job_id):  # noqa: F811
    return client.get(f"/analysis/status/{job_id}", headers=headers).json()


def _wait_started(state, n):
    deadline = time.time() + 10
    while len(state["started"]) < n and time.time() < deadline:
        time.sleep(0.02)
    assert len(state["started"]) == n


@pytest.mark.parametrize("raw, expected", [
    ("3", 3), ("0", 1), ("-4", 1), ("abc", DEFAULT_MAX_CONCURRENT_JOBS), (None, DEFAULT_MAX_CONCURRENT_JOBS),
])
def test_limit_is_configurable(monkeypatch, raw, expected):
    monkeypatch.delenv("MAX_CONCURRENT_JOBS", raising=False)
    if raw is not None:
        monkeypatch.setenv("MAX_CONCURRENT_JOBS", raw)
    assert max_concurrent_jobs() == expected


def test_excess_jobs_wait_in_queue_across_both_endpoints(client, blocked_jobs, monkeypatch):  # noqa: F811
    monkeypatch.setenv("MAX_CONCURRENT_JOBS", "1")
    h = _login(client, "q1@test.com")
    ds = _upload(client, h, seed=1, name="a.csv")

    first = _post_async(client, h)
    assert first.status_code == 202
    second = client.post("/analysis/jobs", headers=h,
                         json={"dataset_id": ds, "target": "target", "llm_mode": "deterministic"})
    assert second.status_code == 202, "sınır dolu olsa da istek beklemeden dönmeli"
    first_id, second_id = first.json()["job_id"], second.json()["job_id"]
    _wait_started(blocked_jobs, 1)

    assert _phase(client, h, first_id)["phase"] == "running"
    queued = _phase(client, h, second_id)
    assert (queued["status"], queued["phase"]) == ("running", "queued")
    assert set(queued["agents"].values()) == {"waiting"}
    listed = {j["job_id"]: j["phase"] for j in client.get("/analysis/jobs", headers=h).json()}
    assert listed == {first_id: "running", second_id: "queued"}

    blocked_jobs["release"].set()
    assert job_executor.wait_idle(30)
    assert blocked_jobs["started"] == [first_id, second_id] and blocked_jobs["peak"] == 1
    assert _phase(client, h, second_id)["phase"] == "done"


def test_parallel_jobs_never_exceed_limit(client, blocked_jobs, monkeypatch):  # noqa: F811
    monkeypatch.setenv("MAX_CONCURRENT_JOBS", "2")
    h = _login(client, "q2@test.com")
    ids = [_post_async(client, h, seed=i).json()["job_id"] for i in range(5)]
    _wait_started(blocked_jobs, 2)
    blocked_jobs["release"].set()
    assert job_executor.wait_idle(30)
    assert blocked_jobs["peak"] == 2 and sorted(blocked_jobs["started"]) == sorted(ids)


def test_restart_marks_running_and_queued_jobs_interrupted(client, blocked_jobs, monkeypatch):  # noqa: F811
    monkeypatch.setenv("MAX_CONCURRENT_JOBS", "1")
    h = _login(client, "q3@test.com")
    ids = [_post_async(client, h, seed=i).json()["job_id"] for i in range(2)]
    _wait_started(blocked_jobs, 1)
    assert mark_interrupted_jobs(client.db_file) == 2
    for job_id in ids:
        st = _phase(client, h, job_id)
        assert (st["status"], st["phase"]) == ("interrupted", "done")


def test_unexpected_error_is_not_leaked_and_next_job_runs(client, monkeypatch, caplog):  # noqa: F811
    monkeypatch.setenv("MAX_CONCURRENT_JOBS", "1")
    h = _login(client, "q4@test.com")
    ds = _upload(client, h, seed=2, name="b.csv")

    # Hata iş akışının içinde
    with monkeypatch.context() as mp:
        def boom(*args, **kwargs):
            raise RuntimeError("/srv/secret/path sk-123")
        mp.setattr("src.workflow.runner.Orchestrator", boom)
        st = _start(client, h, dataset_id=ds, target="target", experiment_mode="A")
    assert st["status"] == "failed" and st["termination_reason"] == "workflow_error"
    assert "secret" not in str(st) and "sk-123" not in str(st)
    assert "/srv/secret/path" in caplog.text, "ayrıntı loglanmalı"

    # Hata iş akışı kendi hata yönetimine ulaşamadan
    with monkeypatch.context() as mp:
        mp.setattr("src.api.routers.analysis.run_workflow_job", boom)
        st = _start(client, h, dataset_id=ds, target="target", experiment_mode="B")
    assert st["status"] == "failed" and "secret" not in str(st)

    st = _start(client, h, dataset_id=ds, target="target", experiment_mode="A", random_seed=5)
    assert st["status"] == "completed"


@pytest.mark.parametrize("path", ["/analysis/run-async", "/analysis/run"])
@pytest.mark.parametrize("data, message", [
    (b"PK\x03\x04" + b"x" * 60, "CSV değil"),
    (b"a,target\n" + b"1,2\n" * 20 + b"1,2,3,4\n", "CSV"),
    (b"a,target\n" + b"1,2\n" * 50_001, "50000"),
])
def test_invalid_uploads_rejected_before_job_creation(client, path, data, message):  # noqa: F811
    h = _login(client, "q5@test.com")
    resp = client.post(path, headers=h, files={"file": ("d.csv", data, "text/csv")}, data={"target": "target"})
    assert resp.status_code == 422
    assert message in resp.json()["detail"]
    assert client.get("/analysis/jobs", headers=h).json() == []


# ---------------------------------------------------------------------------
# GET /results/{job_id}
# ---------------------------------------------------------------------------

def test_result_report_contents_and_ownership(client, results_client):  # noqa: F811
    h = _login(client, "r1@test.com")
    ds = _upload(client, h, seed=4, name="r.csv")
    st = _start(client, h, dataset_id=ds, target="target", experiment_mode="C", max_attempts=3)

    # Farklı durumdaki denemeler de raporda görünmeli
    conn = init_db(client.db_file)
    strategy = dict(conn.execute("SELECT * FROM preprocessing_strategies LIMIT 1").fetchone())
    strategy.pop("id")
    strategy["strategy_signature"] = "rapor-testi"
    strategy_id = conn.execute(
        f"INSERT INTO preprocessing_strategies ({', '.join(strategy)}) "
        f"VALUES ({', '.join('?' * len(strategy))})", list(strategy.values())).lastrowid
    conn.execute(
        "INSERT INTO evaluation_attempts (analysis_run_id, strategy_id, attempt_number, model_type, "
        "primary_metric_name, status, error_message) VALUES (?, ?, 99, 'logistic_regression', 'macro_f1', "
        "'invalid', 'tekrar eden strateji')", (st["run_id"], strategy_id))
    conn.commit()
    conn.close()

    resp = results_client.get(f"/results/{st['job_id']}", headers=h)
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["ready"] is True and body["status"] == "completed"
    [run] = body["results"]
    assert run["selected_strategy"]["scaling_method"] and run["selection_rationale"]
    assert run["final_test_primary_score"] is not None and run["best_cv_score"] is not None
    assert run["attempt_count"] == len(run["attempts"]) == body["total_attempts"]
    assert run["attempt_status_counts"]["invalid"] == 1 and run["attempt_status_counts"]["success"] >= 1
    assert run["attempts"][-1]["error_message"] == "tekrar eden strateji"
    assert all(a["cv_primary_score"] is not None for a in run["attempts"] if a["status"] == "success")
    assert run["llm_call_count"] >= 0 and body["llm_provider_calls"] == 0
    assert run["duration_seconds"] > 0 and body["total_duration_seconds"] > 0

    other = _login(client, "r2@test.com")
    assert results_client.get(f"/results/{st['job_id']}", headers=other).status_code == 404
    assert results_client.get("/results/yok", headers=h).status_code == 404
    assert results_client.get(f"/results/{st['job_id']}").status_code in (401, 403)


def test_batch_result_has_section_per_mode(client, results_client):  # noqa: F811
    h = _login(client, "r3@test.com")
    ds = _upload(client, h, seed=5, name="batch.csv")
    st = _start(client, h, dataset_id=ds, target="target", experiment_mode="ALL", max_attempts=2)
    body = results_client.get(f"/results/{st['job_id']}", headers=h).json()
    assert [r["experiment_mode"] for r in body["results"]] == ["A", "B", "C", "D"]
    assert body["total_attempts"] == sum(r["attempt_count"] for r in body["results"])


def test_unfinished_job_is_reported_as_not_ready(client, results_client, blocked_jobs):  # noqa: F811
    h = _login(client, "r4@test.com")
    job_id = _post_async(client, h).json()["job_id"]
    body = results_client.get(f"/results/{job_id}", headers=h).json()
    assert body["ready"] is False and body["results"] == []
