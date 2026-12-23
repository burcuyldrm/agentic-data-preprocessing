"""
Birleşik çok ajanlı iş akışı API testleri (deterministik; ağ ve gerçek LLM YOK).

Kapsam:
  - CSV yükleme → kayıtlı veri seti → POST /analysis/jobs (deterministik mod)
  - Kalıcı olaylar, ajan durumları, artımlı olay yoklama
  - Bellek: ilk çalıştırmada dürüst miss; farklı hash'li benzer veri setinde hit
  - A/B/C/D toplu karşılaştırma ve /analysis/runs/compare
  - Research: uygun veri seti yok → workflow_failed, sahte başarı yok
  - Sahiplik (başka kullanıcı 404), interrupted işaretleme, sistem durumu (sır yok)
"""

from __future__ import annotations

import io
import json
import os
from unittest.mock import patch

import numpy as np
import pandas as pd
import pytest
from fastapi.testclient import TestClient

import src.config as _cfg
from src.api.dependencies import get_db
from src.api.main import app
from src.memory import init_db
from src.workflow.executor import job_executor


@pytest.fixture
def client(tmp_path, monkeypatch):
    db_file = str(tmp_path / "wf.db")
    monkeypatch.setattr(_cfg, "DB_PATH", db_file)
    monkeypatch.setenv("UPLOAD_DIR", str(tmp_path / "uploads"))
    monkeypatch.setenv("RESEARCH_STORAGE_DIR", str(tmp_path / "research"))

    def override_get_db():
        conn = init_db(db_file)
        try:
            yield conn
        finally:
            conn.close()

    app.dependency_overrides[get_db] = override_get_db
    with TestClient(app, raise_server_exceptions=True) as c:
        c.db_file = db_file
        yield c
    app.dependency_overrides.clear()


def _login(client, email: str) -> dict:
    client.post("/auth/register", json={"email": email, "password": "Pass1234"})
    token = client.post("/auth/login", json={"email": email, "password": "Pass1234"}).json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


def _csv(seed: int, n: int = 160) -> bytes:
    rng = np.random.default_rng(seed)
    x1 = rng.normal(size=n)
    x2 = rng.normal(size=n)
    df = pd.DataFrame({
        "age": (50 + 10 * x1).round(1),
        "chol": (200 + 30 * x2).round(1),
        "sex": rng.choice(["m", "f"], size=n),
        "cp": rng.choice(["typ", "atyp", "non"], size=n),
        "target": np.where(x1 + 0.5 * x2 + rng.normal(scale=0.5, size=n) > 0, "yes", "no"),
    })
    df.loc[rng.choice(n, 8, replace=False), "chol"] = np.nan
    buf = io.BytesIO()
    df.to_csv(buf, index=False)
    return buf.getvalue()


def _upload(client, headers, seed: int, name: str) -> int:
    resp = client.post("/datasets/upload", headers=headers,
                       files={"file": (name, _csv(seed), "text/csv")})
    assert resp.status_code == 201, resp.text
    return resp.json()["id"]


def _start(client, headers, **body) -> dict:
    body.setdefault("llm_mode", "deterministic")
    resp = client.post("/analysis/jobs", headers=headers, json=body)
    assert resp.status_code == 202, resp.text
    job_id = resp.json()["job_id"]
    # İş sınırlı yürütücüde ayrı thread'de çalışır; terminal duruma kadar beklenir.
    assert job_executor.wait_idle(timeout=120), "İş zamanında bitmedi"
    status = client.get(f"/analysis/status/{job_id}?include_events=true", headers=headers).json()
    return status


# ---------------------------------------------------------------------------


def test_dataset_workflow_completes_with_real_events(client):
    h = _login(client, "wf1@test.com")
    ds = _upload(client, h, seed=1, name="heart_a.csv")

    preview = client.get(f"/datasets/{ds}/preview", headers=h).json()
    assert {c["name"] for c in preview["columns"]} >= {"age", "target"}
    assert len(preview["preview"]["rows"]) <= 10

    prof = client.get(f"/datasets/{ds}/profile/full?target=target", headers=h).json()
    assert prof["task_type"] == "classification"
    assert prof["missing"]["total_missing_cells"] == 8

    st = _start(client, h, dataset_id=ds, target="target", experiment_mode="D")
    assert st["status"] == "completed", st
    assert st["run_id"]
    types = [e["event_type"] for e in st["events"]]
    for expected in ("workflow_started", "profiling_started", "profiling_completed",
                     "memory_search_started", "memory_miss", "strategy_generated",
                     "preprocessing_started", "evaluation_completed", "workflow_completed"):
        assert expected in types, expected
    # İlk çalıştırma: bellek boş → dürüst miss, hit yok
    assert "memory_hit" not in types
    assert st["agents"]["research"] == "skipped"
    assert st["agents"]["orchestrator"] == "completed"
    # Deterministik mod: gerçek sağlayıcı çağrısı yok
    assert st["llm_calls_used"] == 0
    seqs = [e["seq"] for e in st["events"]]
    assert seqs == sorted(seqs) and len(set(seqs)) == len(seqs)

    # Artımlı olay yoklama
    after = st["events"][3]["seq"]
    inc = client.get(f"/analysis/jobs/{st['job_id']}/events?after={after}", headers=h).json()
    assert inc["events"][0]["seq"] == after + 1

    detail = client.get(f"/analysis/runs/{st['run_id']}", headers=h).json()
    assert detail["extended_profile"]["scope"] == "train_split"
    assert detail["memory_retrieval"]["hit"] is False
    assert detail["termination_reason"]
    assert detail["attempts"] and detail["attempts"][0]["decision_source"]

    export = client.get(f"/analysis/runs/{st['run_id']}/export", headers=h)
    assert export.status_code == 200
    assert "attachment" in export.headers["content-disposition"]

    # Sahiplik: başka kullanıcı işi ve olayları göremez
    other = _login(client, "wf-other@test.com")
    assert client.get(f"/analysis/status/{st['job_id']}", headers=other).status_code == 404
    assert client.get(f"/analysis/jobs/{st['job_id']}/events", headers=other).status_code == 404
    assert client.get(f"/analysis/runs/{st['run_id']}", headers=other).status_code == 404


def test_memory_transfer_between_different_hashes(client):
    h = _login(client, "wf2@test.com")
    ds_a = _upload(client, h, seed=11, name="heart_a.csv")
    ds_b = _upload(client, h, seed=12, name="heart_b.csv")

    st_c = _start(client, h, dataset_id=ds_a, target="target", experiment_mode="C")
    assert st_c["status"] == "completed"
    stats = client.get("/memory/experiences/stats", headers=h).json()
    assert stats["total"] >= 1
    assert stats["sharing_policy"] == "shared_across_users_aggregate_only"

    # Aynı veri setinde Mod D: kendi deneyimleri dışlanır → miss
    st_same = _start(client, h, dataset_id=ds_a, target="target", experiment_mode="D")
    same_types = [e["event_type"] for e in st_same["events"]]
    assert "memory_miss" in same_types and "memory_hit" not in same_types

    # Farklı hash'li benzer veri seti → hit, benzerlik ve gerekçe döner
    st_d = _start(client, h, dataset_id=ds_b, target="target", experiment_mode="D")
    hit_events = [e for e in st_d["events"] if e["event_type"] == "memory_hit"]
    assert hit_events, [e["event_type"] for e in st_d["events"]]
    exp = hit_events[0]["payload"]["experiences"][0]
    assert exp["source_dataset_id"] == ds_a
    assert exp["similarity"] >= 0.8
    retrievals = client.get(f"/memory/retrievals?run_id={st_d['run_id']}", headers=h).json()
    assert retrievals and retrievals[0]["hit"] is True

    listed = client.get("/memory/experiences?best_only=true", headers=h).json()
    assert listed["total"] >= 1
    assert all(i["is_best_in_run"] for i in listed["items"])


def test_batch_abcd_comparison_same_dataset_and_seed(client):
    h = _login(client, "wf3@test.com")
    ds = _upload(client, h, seed=21, name="cmp.csv")
    st = _start(client, h, dataset_id=ds, target="target", experiment_mode="ALL", random_seed=7)
    assert st["status"] == "completed"
    runs = st["result"]["runs"]
    assert [r["mode"] for r in runs] == ["A", "B", "C", "D"]

    groups = client.get(f"/analysis/runs/compare?dataset_id={ds}", headers=h).json()
    assert len(groups) == 1
    g = groups[0]
    assert g["complete"] is True and g["random_seed"] == 7
    assert g["modes"]["A"]["attempts"] == 1 and g["modes"]["B"]["attempts"] == 1

    stats = client.get("/analysis/runs/stats", headers=h).json()
    assert stats["total"] == 4 and stats["by_mode"] == {"A": 1, "B": 1, "C": 1, "D": 1}
    filtered = client.get("/analysis/runs?experiment_mode=B", headers=h).json()
    assert len(filtered) == 1 and filtered[0]["experiment_mode"] == "B"


def test_research_no_suitable_dataset_fails_honestly(client):
    h = _login(client, "wf4@test.com")
    with patch("src.agents.research_agent.search_openml", return_value=[]), \
         patch("src.agents.research_agent.search_uci", return_value=[]):
        st = _start(client, h, query="Zorblax-927 quantum banana sınıflandırması")
    assert st["status"] == "failed"
    assert st["termination_reason"] == "no_suitable_dataset"
    assert st["run_id"] is None
    types = [e["event_type"] for e in st["events"]]
    assert "research_started" in types and "workflow_failed" in types
    assert "workflow_completed" not in types
    assert st["agents"]["research"] == "failed"
    assert st["research"]["status"] == "no_suitable_dataset"
    conn = init_db(client.db_file)
    assert conn.execute("SELECT COUNT(*) FROM datasets").fetchone()[0] == 0
    conn.close()


def test_job_validation_and_duplicate_submit(client):
    h = _login(client, "wf5@test.com")
    assert client.post("/analysis/jobs", headers=h, json={}).status_code == 422
    assert client.post("/analysis/jobs", headers=h,
                       json={"dataset_id": 999, "target": "x"}).status_code == 404
    assert client.post("/analysis/jobs", headers=h,
                       json={"query": "abc def", "dataset_id": 1}).status_code == 422
    assert client.post("/analysis/jobs", json={"dataset_id": 1}).status_code in (401, 403)


def test_invalid_target_fails_without_run(client):
    h = _login(client, "wf6@test.com")
    ds = _upload(client, h, seed=3, name="bad.csv")
    st = _start(client, h, dataset_id=ds, target="does_not_exist", experiment_mode="A")
    assert st["status"] == "failed"
    assert st["error"]


def test_interrupted_jobs_get_event(client):
    from src.api.routers.analysis import _create_job, mark_interrupted_jobs
    h = _login(client, "wf7@test.com")
    conn = init_db(client.db_file)
    uid = conn.execute("SELECT id FROM users WHERE email = 'wf7@test.com'").fetchone()[0]
    _create_job(conn, "job-int-1", uid, job_type="dataset_analysis")
    conn.close()
    assert mark_interrupted_jobs(client.db_file) == 1
    st = client.get("/analysis/status/job-int-1?include_events=true", headers=h).json()
    assert st["status"] == "interrupted"
    assert st["events"][-1]["event_type"] == "workflow_interrupted"
    assert st["agents"]["orchestrator"] == "failed"


def test_system_status_exposes_no_secrets(client, monkeypatch):
    monkeypatch.setenv("LLM_API_KEY", "sk-test-SECRET-VALUE-123")
    h = _login(client, "wf8@test.com")
    resp = client.get("/system/status", headers=h)
    assert resp.status_code == 200
    body = resp.text
    assert "SECRET-VALUE" not in body
    data = resp.json()
    assert data["llm"]["api_key_configured"] is True
    assert data["database"]["status"] == "ok"
    assert client.get("/system/status").status_code in (401, 403)
    assert client.get("/system/health").json()["status"] == "ok"
    assert os.path.sep + "Users" + os.path.sep not in json.dumps(data["database"])
