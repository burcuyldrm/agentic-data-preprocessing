"""
BE-02 — Asenkron analiz endpoint'leri entegrasyon testleri.

Kabul kriterleri:
  AC1 — POST /analysis/run-async yetki gerektiriyor (401/403).
  AC2 — POST /analysis/run-async geçersiz mod → HTTP 422.
  AC3 — POST /analysis/run-async başarılı → HTTP 202 + job_id döner.
  AC4 — GET /analysis/status/{job_id} bilinmeyen id → HTTP 404.
  AC5 — GET /analysis/status/{job_id} yetki gerektiriyor (401/403).
  AC6 — POST /analysis/run-async sonrası status "running" veya terminal döner.
  AC7 — İş tamamlanınca status "completed" ve run_id int olur.
  AC8 — Hatalı CSV yolu → iş "failed" durumuna geçer (run-async zaten yanlış hedef).
"""

from __future__ import annotations

import io
import time

import numpy as np
import pandas as pd
import pytest
from fastapi.testclient import TestClient

import src.config as _cfg
from src.api.main import app
from src.api.dependencies import get_db
from src.memory import init_db
from src.workflow.executor import job_executor


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------

@pytest.fixture
def client(tmp_path, monkeypatch):
    db_file = str(tmp_path / "test.db")

    # Arka plan görevi config.DB_PATH kullandığından test DB ile eşleştiriyoruz.
    monkeypatch.setattr(_cfg, "DB_PATH", db_file)
    # src.api.routers.analysis modülü 'import src.config as config' yaptığından
    # aynı nesne üzerinden erişir; ek patch gerekmez.

    def override_get_db():
        conn = init_db(db_file)
        try:
            yield conn
        finally:
            conn.close()

    app.dependency_overrides[get_db] = override_get_db
    with TestClient(app, raise_server_exceptions=True) as c:
        yield c
        # Geçici DB silinmeden önce arka plan işleri bitmiş olmalı.
        assert job_executor.wait_idle(timeout=120)
    app.dependency_overrides.clear()


@pytest.fixture
def auth_client(client):
    client.post("/auth/register", json={"email": "async@test.com", "password": "Pass1234"})
    resp  = client.post("/auth/login", json={"email": "async@test.com", "password": "Pass1234"})
    token = resp.json()["access_token"]
    client.headers.update({"Authorization": f"Bearer {token}"})
    return client


def _make_csv_bytes(n: int = 80, seed: int = 0) -> bytes:
    rng = np.random.default_rng(seed)
    df  = pd.DataFrame({
        "num1": rng.normal(size=n),
        "num2": rng.normal(size=n),
        "cat1": rng.choice(["a", "b"], size=n),
        "target": rng.choice(["yes", "no"], size=n),
    })
    buf = io.BytesIO()
    df.to_csv(buf, index=False)
    return buf.getvalue()


def _poll_status(client, job_id: str, timeout: float = 60.0, interval: float = 0.5) -> dict:
    """Belirli zaman aşımına kadar durum sorgular ve terminal yanıt bekler."""
    deadline = time.time() + timeout
    while time.time() < deadline:
        resp = client.get(f"/analysis/status/{job_id}")
        assert resp.status_code == 200
        data = resp.json()
        if data["status"] in ("completed", "failed"):
            return data
        time.sleep(interval)
    raise TimeoutError(f"İş {timeout}s içinde tamamlanmadı.")


# ---------------------------------------------------------------------------
# AC1 — Auth guard
# ---------------------------------------------------------------------------

class TestAuthGuard:
    def test_run_async_no_token(self, client):
        resp = client.post("/analysis/run-async", files={"file": ("d.csv", b"a,b\n1,2")}, data={"target": "b"})
        assert resp.status_code == 401

    def test_status_no_token(self, client):
        resp = client.get("/analysis/status/nonexistent-id")
        assert resp.status_code == 401


# ---------------------------------------------------------------------------
# AC2 — Validation
# ---------------------------------------------------------------------------

class TestValidation:
    def test_invalid_mode_rejected(self, auth_client):
        csv_bytes = _make_csv_bytes()
        resp = auth_client.post(
            "/analysis/run-async",
            files={"file": ("data.csv", csv_bytes, "text/csv")},
            data={"target": "target", "experiment_mode": "Z"},
        )
        assert resp.status_code == 422

    def test_invalid_max_attempts_rejected(self, auth_client):
        csv_bytes = _make_csv_bytes()
        resp = auth_client.post(
            "/analysis/run-async",
            files={"file": ("data.csv", csv_bytes, "text/csv")},
            data={"target": "target", "max_attempts": "99"},
        )
        assert resp.status_code == 422


# ---------------------------------------------------------------------------
# AC3 — Başarılı başlatma
# ---------------------------------------------------------------------------

class TestStartAsync:
    def test_returns_202_and_job_id(self, auth_client):
        csv_bytes = _make_csv_bytes()
        resp = auth_client.post(
            "/analysis/run-async",
            files={"file": ("data.csv", csv_bytes, "text/csv")},
            data={"target": "target", "experiment_mode": "A", "max_attempts": "1"},
        )
        assert resp.status_code == 202
        data = resp.json()
        assert "job_id" in data
        assert isinstance(data["job_id"], str) and len(data["job_id"]) > 0
        assert data["status"] == "running"

    def test_job_id_is_unique_per_request(self, auth_client):
        csv_bytes = _make_csv_bytes()
        ids = set()
        for _ in range(3):
            resp = auth_client.post(
                "/analysis/run-async",
                files={"file": ("data.csv", csv_bytes, "text/csv")},
                data={"target": "target", "experiment_mode": "A", "max_attempts": "1"},
            )
            assert resp.status_code == 202
            ids.add(resp.json()["job_id"])
        assert len(ids) == 3


# ---------------------------------------------------------------------------
# AC4 — Bilinmeyen job_id
# ---------------------------------------------------------------------------

class TestStatusNotFound:
    def test_unknown_job_id_returns_404(self, auth_client):
        resp = auth_client.get("/analysis/status/00000000-0000-0000-0000-000000000000")
        assert resp.status_code == 404


# ---------------------------------------------------------------------------
# AC6 & AC7 — İş tamamlanır; status + run_id doğru
# ---------------------------------------------------------------------------

class TestJobCompletion:
    def test_mode_a_completes_and_has_run_id(self, auth_client):
        """Mod A hızlı çalışır; iş zamanında tamamlanmalı ve run_id dönmeli."""
        csv_bytes = _make_csv_bytes(n=80, seed=1)
        resp = auth_client.post(
            "/analysis/run-async",
            files={"file": ("data.csv", csv_bytes, "text/csv")},
            data={"target": "target", "experiment_mode": "A", "max_attempts": "1"},
        )
        assert resp.status_code == 202
        job_id = resp.json()["job_id"]

        result = _poll_status(auth_client, job_id, timeout=60.0)
        assert result["status"] == "completed"
        assert isinstance(result["run_id"], int)
        assert result["run_id"] > 0

    def test_completed_run_queryable_in_history(self, auth_client):
        """Tamamlanan iş GET /analysis/runs ile görünmeli."""
        csv_bytes = _make_csv_bytes(n=80, seed=2)
        resp = auth_client.post(
            "/analysis/run-async",
            files={"file": ("data.csv", csv_bytes, "text/csv")},
            data={"target": "target", "experiment_mode": "A", "max_attempts": "1"},
        )
        job_id = resp.json()["job_id"]
        result = _poll_status(auth_client, job_id, timeout=60.0)

        assert result["status"] == "completed"
        run_id = result["run_id"]

        history = auth_client.get("/analysis/runs")
        assert history.status_code == 200
        ids = [r["id"] for r in history.json()]
        assert run_id in ids


# ---------------------------------------------------------------------------
# AC8 — Hatalı hedef sütun → iş failed durumuna geçer
# ---------------------------------------------------------------------------

class TestFailedJob:
    def test_wrong_target_column_job_fails(self, auth_client):
        """Hedef sütun CSV'de yoksa orkestrasyon başarısız olmalı."""
        csv_bytes = _make_csv_bytes(n=80, seed=3)
        resp = auth_client.post(
            "/analysis/run-async",
            files={"file": ("data.csv", csv_bytes, "text/csv")},
            data={"target": "nonexistent_column", "experiment_mode": "A", "max_attempts": "1"},
        )
        assert resp.status_code == 202
        job_id = resp.json()["job_id"]

        result = _poll_status(auth_client, job_id, timeout=30.0)
        assert result["status"] == "failed"
        assert result["run_id"] is None


# ---------------------------------------------------------------------------
# NFR-04 — İş sahipliği: başka kullanıcı erişemez
# ---------------------------------------------------------------------------

class TestJobOwnership:
    """
    Sahiplik kontrolü: job_id yalnızca işi başlatan kullanıcı tarafından
    sorgulanabilir. Başka kullanıcı HTTP 404 alır (403 değil — varlık sızdırılmaz).
    """

    def test_other_user_cannot_access_job(self, client):
        """Kullanıcı A'nın işine Kullanıcı B erişemez → HTTP 404."""
        # Kullanıcı A: kayıt + giriş + iş başlat
        client.post("/auth/register", json={"email": "owner_a@test.com", "password": "PassA1234"})
        token_a = client.post("/auth/login", json={"email": "owner_a@test.com", "password": "PassA1234"}).json()["access_token"]

        csv_bytes = _make_csv_bytes(n=80, seed=10)
        start_resp = client.post(
            "/analysis/run-async",
            headers={"Authorization": f"Bearer {token_a}"},
            files={"file": ("data.csv", csv_bytes, "text/csv")},
            data={"target": "target", "experiment_mode": "A", "max_attempts": "1"},
        )
        assert start_resp.status_code == 202
        job_id = start_resp.json()["job_id"]

        # Kullanıcı B: kayıt + giriş + A'nın işine erişmeye çalış
        client.post("/auth/register", json={"email": "intruder_b@test.com", "password": "PassB1234"})
        token_b = client.post("/auth/login", json={"email": "intruder_b@test.com", "password": "PassB1234"}).json()["access_token"]

        status_resp = client.get(
            f"/analysis/status/{job_id}",
            headers={"Authorization": f"Bearer {token_b}"},
        )
        assert status_resp.status_code == 404

    def test_job_id_existence_not_leaked(self, client):
        """404 dönerek iş varlığı başka kullanıcıya sızdırılmamalıdır (403 değil)."""
        client.post("/auth/register", json={"email": "leaktest_a@test.com", "password": "PassLeak1"})
        token_a = client.post("/auth/login", json={"email": "leaktest_a@test.com", "password": "PassLeak1"}).json()["access_token"]

        csv_bytes = _make_csv_bytes(n=80, seed=11)
        start_resp = client.post(
            "/analysis/run-async",
            headers={"Authorization": f"Bearer {token_a}"},
            files={"file": ("data.csv", csv_bytes, "text/csv")},
            data={"target": "target", "experiment_mode": "A", "max_attempts": "1"},
        )
        job_id = start_resp.json()["job_id"]

        client.post("/auth/register", json={"email": "leaktest_b@test.com", "password": "PassLeak2"})
        token_b = client.post("/auth/login", json={"email": "leaktest_b@test.com", "password": "PassLeak2"}).json()["access_token"]

        status_resp = client.get(
            f"/analysis/status/{job_id}",
            headers={"Authorization": f"Bearer {token_b}"},
        )
        # 403 vermemeli: bilmeden olumsuzlama, iş varlığını ele vermez
        assert status_resp.status_code == 404
        assert status_resp.status_code != 403

    def test_owner_can_access_own_job(self, client):
        """İşi başlatan kullanıcı kendi işine erişebilir → HTTP 200."""
        client.post("/auth/register", json={"email": "sole_owner@test.com", "password": "PassSole1"})
        token = client.post("/auth/login", json={"email": "sole_owner@test.com", "password": "PassSole1"}).json()["access_token"]

        csv_bytes = _make_csv_bytes(n=80, seed=12)
        start_resp = client.post(
            "/analysis/run-async",
            headers={"Authorization": f"Bearer {token}"},
            files={"file": ("data.csv", csv_bytes, "text/csv")},
            data={"target": "target", "experiment_mode": "A", "max_attempts": "1"},
        )
        assert start_resp.status_code == 202
        job_id = start_resp.json()["job_id"]

        status_resp = client.get(
            f"/analysis/status/{job_id}",
            headers={"Authorization": f"Bearer {token}"},
        )
        assert status_resp.status_code == 200
        assert status_resp.json()["job_id"] == job_id

    def test_job_persists_in_sqlite(self, client, tmp_path, monkeypatch):
        """İş kaydı SQLite'ta tutulur; yeni bağlantıdan da sorgulanabilir."""
        import sqlite3 as _sqlite3

        client.post("/auth/register", json={"email": "persist@test.com", "password": "PassPer1"})
        token = client.post("/auth/login", json={"email": "persist@test.com", "password": "PassPer1"}).json()["access_token"]

        csv_bytes = _make_csv_bytes(n=80, seed=13)
        start_resp = client.post(
            "/analysis/run-async",
            headers={"Authorization": f"Bearer {token}"},
            files={"file": ("data.csv", csv_bytes, "text/csv")},
            data={"target": "target", "experiment_mode": "A", "max_attempts": "1"},
        )
        assert start_resp.status_code == 202
        job_id = start_resp.json()["job_id"]

        # Bağımsız yeni SQLite bağlantısıyla iş kaydını doğrula
        raw_conn = _sqlite3.connect(_cfg.DB_PATH)
        raw_conn.row_factory = _sqlite3.Row
        row = raw_conn.execute(
            "SELECT job_id, status FROM async_jobs WHERE job_id = ?", (job_id,)
        ).fetchone()
        raw_conn.close()

        assert row is not None
        assert row["job_id"] == job_id
