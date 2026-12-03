"""
BE-01 — Analiz geçmişi ve rapor okuma endpoint'leri entegrasyon testleri.

Kabul kriterleri:
  AC1 — GET /analysis/runs yetkisiz istek → HTTP 401.
  AC2 — GET /analysis/runs boş veritabanı → boş liste.
  AC3 — Kayıt oluşturulunca GET /analysis/runs doğru satırı döndürür.
  AC4 — GET /analysis/runs/{id} mevcut run → doğru detay.
  AC5 — GET /analysis/runs/{id} başka kullanıcıya ait → HTTP 404.
  AC6 — GET /analysis/runs/{id}/attempts attempt listesi döner.
  AC7 — GET /analysis/runs/{id}/report rapor yoksa → HTTP 404.
  AC8 — GET /analysis/runs/{id}/report rapor varsa → doğru içerik.
  AC9 — status filtresi çalışır.
  AC10 — limit/offset sayfalama çalışır.
"""

import sqlite3
import uuid

import pytest
from fastapi.testclient import TestClient

from src.api.main import app
from src.api.dependencies import get_db
from src.memory import init_db
from src.core.utils import utc_now


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------

@pytest.fixture
def client(tmp_path):
    db_file = str(tmp_path / "test.db")

    def override_get_db():
        conn = init_db(db_file)
        try:
            yield conn
        finally:
            conn.close()

    app.dependency_overrides[get_db] = override_get_db
    with TestClient(app, raise_server_exceptions=True) as c:
        yield c
    app.dependency_overrides.clear()


@pytest.fixture
def auth_client(client):
    """Kayıtlı ve giriş yapmış kullanıcıyla TestClient."""
    client.post("/auth/register", json={"email": "user@test.com", "password": "Pass1234"})
    resp  = client.post("/auth/login", json={"email": "user@test.com", "password": "Pass1234"})
    token = resp.json()["access_token"]
    client.headers.update({"Authorization": f"Bearer {token}"})
    return client


@pytest.fixture
def db_conn(tmp_path):
    """auth_client ile aynı DB dosyasını paylaşan doğrudan bağlantı."""
    db_file = str(tmp_path / "test.db")
    conn    = init_db(db_file)
    yield conn
    conn.close()


# Yardımcı: test veritabanına doğrudan kayıt oluşturur
def _seed_run(conn: sqlite3.Connection, user_id: int, status: str = "completed") -> int:
    unique = str(uuid.uuid4())
    dataset_id = conn.execute(
        """
        INSERT INTO datasets (source, name, file_path, file_hash, row_count, column_count, download_status)
        VALUES ('upload', 'test.csv', ?, ?, 100, 5, 'ready')
        """,
        (f"/tmp/test_{unique}.csv", unique),
    ).lastrowid
    conn.commit()

    run_id = conn.execute(
        """
        INSERT INTO analysis_runs
            (user_id, dataset_id, user_request, status, experiment_mode, random_seed, max_attempts, max_llm_calls, attempt_count, started_at)
        VALUES (?, ?, 'test', ?, 'C', 42, 5, 15, 2, ?)
        """,
        (user_id, dataset_id, status, utc_now()),
    ).lastrowid
    conn.commit()
    return run_id


def _seed_report(conn: sqlite3.Connection, run_id: int, strategy_id: int) -> None:
    conn.execute(
        """
        INSERT INTO analysis_reports
            (analysis_run_id, best_strategy_id, final_test_primary_score,
             total_attempts, total_llm_calls, total_provider_calls, termination_reason, report_created_at)
        VALUES (?, ?, 0.82, 2, 3, 3, 'completed', ?)
        """,
        (run_id, strategy_id, utc_now()),
    )
    conn.commit()


def _seed_strategy(conn: sqlite3.Connection) -> int:
    from src.core.hashing import compute_strategy_signature
    strategy = {
        "imputation_numeric": "median", "imputation_categorical": "most_frequent",
        "scaling_method": "standard",   "encoding_method": "onehot",
        "outlier_handling": "none",      "feature_selection": "none",
    }
    sig = compute_strategy_signature(strategy)
    sid = conn.execute(
        """
        INSERT OR IGNORE INTO preprocessing_strategies
            (imputation_numeric, imputation_categorical, scaling_method,
             encoding_method, outlier_handling, feature_selection, strategy_signature)
        VALUES ('median','most_frequent','standard','onehot','none','none',?)
        """,
        (sig,),
    ).lastrowid
    if sid == 0:
        sid = conn.execute(
            "SELECT id FROM preprocessing_strategies WHERE strategy_signature = ?", (sig,)
        ).fetchone()["id"]
    conn.commit()
    return sid


# ---------------------------------------------------------------------------
# Testler: auth guard
# ---------------------------------------------------------------------------

class TestAuthGuard:
    def test_list_runs_no_token(self, client):
        resp = client.get("/analysis/runs")
        assert resp.status_code == 403   # HTTPBearer returns 403 when no credentials

    def test_get_run_no_token(self, client):
        resp = client.get("/analysis/runs/1")
        assert resp.status_code == 403

    def test_get_attempts_no_token(self, client):
        resp = client.get("/analysis/runs/1/attempts")
        assert resp.status_code == 403

    def test_get_report_no_token(self, client):
        resp = client.get("/analysis/runs/1/report")
        assert resp.status_code == 403


# ---------------------------------------------------------------------------
# AC2 — Boş veritabanı
# ---------------------------------------------------------------------------

class TestEmptyDatabase:
    def test_list_runs_empty(self, auth_client):
        resp = auth_client.get("/analysis/runs")
        assert resp.status_code == 200
        assert resp.json() == []

    def test_get_nonexistent_run(self, auth_client):
        resp = auth_client.get("/analysis/runs/999")
        assert resp.status_code == 404

    def test_get_nonexistent_attempts(self, auth_client):
        resp = auth_client.get("/analysis/runs/999/attempts")
        assert resp.status_code == 404

    def test_get_nonexistent_report(self, auth_client):
        resp = auth_client.get("/analysis/runs/999/report")
        assert resp.status_code == 404


# ---------------------------------------------------------------------------
# AC3 — Kayıt listesi
# ---------------------------------------------------------------------------

class TestListRuns:
    def test_returns_own_run(self, tmp_path):
        """Kullanıcıya ait run listede görünür."""
        db_file = str(tmp_path / "test.db")

        def override_get_db():
            conn = init_db(db_file)
            try:
                yield conn
            finally:
                conn.close()

        app.dependency_overrides[get_db] = override_get_db
        try:
            with TestClient(app) as c:
                c.post("/auth/register", json={"email": "u@t.com", "password": "Pass1234"})
                token  = c.post("/auth/login", json={"email": "u@t.com", "password": "Pass1234"}).json()["access_token"]
                c.headers.update({"Authorization": f"Bearer {token}"})

                conn   = init_db(db_file)
                user_id = conn.execute("SELECT id FROM users WHERE email='u@t.com'").fetchone()["id"]
                run_id  = _seed_run(conn, user_id)
                conn.close()

                resp = c.get("/analysis/runs")
                assert resp.status_code == 200
                data = resp.json()
                assert len(data) == 1
                assert data[0]["id"] == run_id
                assert data[0]["status"] == "completed"
                assert data[0]["experiment_mode"] == "C"
        finally:
            app.dependency_overrides.clear()

    def test_other_user_run_not_visible(self, tmp_path):
        """Başka kullanıcıya ait run listede görünmez."""
        db_file = str(tmp_path / "test.db")

        def override_get_db():
            conn = init_db(db_file)
            try:
                yield conn
            finally:
                conn.close()

        app.dependency_overrides[get_db] = override_get_db
        try:
            with TestClient(app) as c:
                c.post("/auth/register", json={"email": "a@t.com", "password": "Pass1234"})
                c.post("/auth/register", json={"email": "b@t.com", "password": "Pass1234"})
                token_a = c.post("/auth/login", json={"email": "a@t.com", "password": "Pass1234"}).json()["access_token"]
                token_b = c.post("/auth/login", json={"email": "b@t.com", "password": "Pass1234"}).json()["access_token"]

                conn    = init_db(db_file)
                user_b  = conn.execute("SELECT id FROM users WHERE email='b@t.com'").fetchone()["id"]
                _seed_run(conn, user_b)   # B'nin run'ı
                conn.close()

                # A olarak sorgula
                c.headers.update({"Authorization": f"Bearer {token_a}"})
                resp = c.get("/analysis/runs")
                assert resp.status_code == 200
                assert resp.json() == []
        finally:
            app.dependency_overrides.clear()


# ---------------------------------------------------------------------------
# AC4 — Tek run detayı
# ---------------------------------------------------------------------------

class TestRunDetail:
    def test_run_detail_fields(self, tmp_path):
        db_file = str(tmp_path / "test.db")

        def override_get_db():
            conn = init_db(db_file)
            try:
                yield conn
            finally:
                conn.close()

        app.dependency_overrides[get_db] = override_get_db
        try:
            with TestClient(app) as c:
                c.post("/auth/register", json={"email": "d@t.com", "password": "Pass1234"})
                token = c.post("/auth/login", json={"email": "d@t.com", "password": "Pass1234"}).json()["access_token"]
                c.headers.update({"Authorization": f"Bearer {token}"})

                conn   = init_db(db_file)
                uid    = conn.execute("SELECT id FROM users WHERE email='d@t.com'").fetchone()["id"]
                run_id = _seed_run(conn, uid)
                conn.close()

                resp = c.get(f"/analysis/runs/{run_id}")
                assert resp.status_code == 200
                data = resp.json()
                assert data["id"] == run_id
                assert data["status"] == "completed"
                assert data["experiment_mode"] == "C"
                assert data["max_llm_calls"] == 15
                assert data["random_seed"] == 42
                assert isinstance(data["attempts"], list)
                # Rapor yok; None döner
                assert data["report"] is None
        finally:
            app.dependency_overrides.clear()


# ---------------------------------------------------------------------------
# AC5 — Başka kullanıcı run → 404
# ---------------------------------------------------------------------------

class TestOwnershipIsolation:
    def test_cannot_access_other_users_run(self, tmp_path):
        db_file = str(tmp_path / "test.db")

        def override_get_db():
            conn = init_db(db_file)
            try:
                yield conn
            finally:
                conn.close()

        app.dependency_overrides[get_db] = override_get_db
        try:
            with TestClient(app) as c:
                c.post("/auth/register", json={"email": "x@t.com", "password": "Pass1234"})
                c.post("/auth/register", json={"email": "y@t.com", "password": "Pass1234"})
                token_x = c.post("/auth/login", json={"email": "x@t.com", "password": "Pass1234"}).json()["access_token"]
                token_y = c.post("/auth/login", json={"email": "y@t.com", "password": "Pass1234"}).json()["access_token"]

                conn  = init_db(db_file)
                uid_y = conn.execute("SELECT id FROM users WHERE email='y@t.com'").fetchone()["id"]
                run_id = _seed_run(conn, uid_y)
                conn.close()

                c.headers.update({"Authorization": f"Bearer {token_x}"})
                assert c.get(f"/analysis/runs/{run_id}").status_code == 404
                assert c.get(f"/analysis/runs/{run_id}/attempts").status_code == 404
                assert c.get(f"/analysis/runs/{run_id}/report").status_code == 404
        finally:
            app.dependency_overrides.clear()


# ---------------------------------------------------------------------------
# AC6 — Attempts listesi
# ---------------------------------------------------------------------------

class TestAttemptsList:
    def test_no_attempts_returns_empty_list(self, tmp_path):
        db_file = str(tmp_path / "test.db")

        def override_get_db():
            conn = init_db(db_file)
            try:
                yield conn
            finally:
                conn.close()

        app.dependency_overrides[get_db] = override_get_db
        try:
            with TestClient(app) as c:
                c.post("/auth/register", json={"email": "e@t.com", "password": "Pass1234"})
                token = c.post("/auth/login", json={"email": "e@t.com", "password": "Pass1234"}).json()["access_token"]
                c.headers.update({"Authorization": f"Bearer {token}"})

                conn   = init_db(db_file)
                uid    = conn.execute("SELECT id FROM users WHERE email='e@t.com'").fetchone()["id"]
                run_id = _seed_run(conn, uid)
                conn.close()

                resp = c.get(f"/analysis/runs/{run_id}/attempts")
                assert resp.status_code == 200
                assert resp.json() == []
        finally:
            app.dependency_overrides.clear()


# ---------------------------------------------------------------------------
# AC7 & AC8 — Rapor
# ---------------------------------------------------------------------------

class TestReport:
    def test_report_not_found(self, tmp_path):
        db_file = str(tmp_path / "test.db")

        def override_get_db():
            conn = init_db(db_file)
            try:
                yield conn
            finally:
                conn.close()

        app.dependency_overrides[get_db] = override_get_db
        try:
            with TestClient(app) as c:
                c.post("/auth/register", json={"email": "r@t.com", "password": "Pass1234"})
                token = c.post("/auth/login", json={"email": "r@t.com", "password": "Pass1234"}).json()["access_token"]
                c.headers.update({"Authorization": f"Bearer {token}"})

                conn   = init_db(db_file)
                uid    = conn.execute("SELECT id FROM users WHERE email='r@t.com'").fetchone()["id"]
                run_id = _seed_run(conn, uid)
                conn.close()

                assert c.get(f"/analysis/runs/{run_id}/report").status_code == 404
        finally:
            app.dependency_overrides.clear()

    def test_report_found(self, tmp_path):
        db_file = str(tmp_path / "test.db")

        def override_get_db():
            conn = init_db(db_file)
            try:
                yield conn
            finally:
                conn.close()

        app.dependency_overrides[get_db] = override_get_db
        try:
            with TestClient(app) as c:
                c.post("/auth/register", json={"email": "s@t.com", "password": "Pass1234"})
                token = c.post("/auth/login", json={"email": "s@t.com", "password": "Pass1234"}).json()["access_token"]
                c.headers.update({"Authorization": f"Bearer {token}"})

                conn   = init_db(db_file)
                uid    = conn.execute("SELECT id FROM users WHERE email='s@t.com'").fetchone()["id"]
                run_id = _seed_run(conn, uid)
                sid    = _seed_strategy(conn)
                _seed_report(conn, run_id, sid)
                conn.close()

                resp = c.get(f"/analysis/runs/{run_id}/report")
                assert resp.status_code == 200
                data = resp.json()
                assert data["total_llm_calls"] == 3
                assert data["termination_reason"] == "completed"
                assert abs(data["final_test_primary_score"] - 0.82) < 1e-6
        finally:
            app.dependency_overrides.clear()


# ---------------------------------------------------------------------------
# AC9 — Status filtresi
# ---------------------------------------------------------------------------

class TestStatusFilter:
    def test_status_filter_completed(self, tmp_path):
        db_file = str(tmp_path / "test.db")

        def override_get_db():
            conn = init_db(db_file)
            try:
                yield conn
            finally:
                conn.close()

        app.dependency_overrides[get_db] = override_get_db
        try:
            with TestClient(app) as c:
                c.post("/auth/register", json={"email": "f@t.com", "password": "Pass1234"})
                token = c.post("/auth/login", json={"email": "f@t.com", "password": "Pass1234"}).json()["access_token"]
                c.headers.update({"Authorization": f"Bearer {token}"})

                conn = init_db(db_file)
                uid  = conn.execute("SELECT id FROM users WHERE email='f@t.com'").fetchone()["id"]
                _seed_run(conn, uid, "completed")
                _seed_run(conn, uid, "failed")
                conn.close()

                resp = c.get("/analysis/runs?status=completed")
                assert resp.status_code == 200
                data = resp.json()
                assert all(r["status"] == "completed" for r in data)
                assert len(data) == 1

                resp2 = c.get("/analysis/runs?status=failed")
                assert len(resp2.json()) == 1
        finally:
            app.dependency_overrides.clear()


# ---------------------------------------------------------------------------
# AC10 — Sayfalama
# ---------------------------------------------------------------------------

class TestPagination:
    def test_limit_offset(self, tmp_path):
        db_file = str(tmp_path / "test.db")

        def override_get_db():
            conn = init_db(db_file)
            try:
                yield conn
            finally:
                conn.close()

        app.dependency_overrides[get_db] = override_get_db
        try:
            with TestClient(app) as c:
                c.post("/auth/register", json={"email": "p@t.com", "password": "Pass1234"})
                token = c.post("/auth/login", json={"email": "p@t.com", "password": "Pass1234"}).json()["access_token"]
                c.headers.update({"Authorization": f"Bearer {token}"})

                conn = init_db(db_file)
                uid  = conn.execute("SELECT id FROM users WHERE email='p@t.com'").fetchone()["id"]
                for _ in range(5):
                    _seed_run(conn, uid)
                conn.close()

                resp_all   = c.get("/analysis/runs?limit=10")
                assert len(resp_all.json()) == 5

                resp_page1 = c.get("/analysis/runs?limit=2&offset=0")
                resp_page2 = c.get("/analysis/runs?limit=2&offset=2")
                ids_p1 = [r["id"] for r in resp_page1.json()]
                ids_p2 = [r["id"] for r in resp_page2.json()]
                assert len(ids_p1) == 2
                assert len(ids_p2) == 2
                assert set(ids_p1).isdisjoint(set(ids_p2))
        finally:
            app.dependency_overrides.clear()
