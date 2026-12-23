"""
NFR-04 / NFR-01 — istek sınırlama, üretim SECRET_KEY denetimi, standart hata biçimi.
"""

import os
import re
import subprocess
import sys
import threading
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from starlette.requests import Request

from src.api import rate_limit
from src.api.dependencies import get_db
from src.api.main import app
from src.api.rate_limit import SlidingWindowLimiter
from src.memory import init_db

ROOT = Path(__file__).resolve().parents[3]
PASSWORD = "Pass1234"


@pytest.fixture
def client(tmp_path):
    db_file = str(tmp_path / "sec.db")
    init_db(db_file).close()

    def override_get_db():
        conn = init_db(db_file)
        try:
            yield conn
        finally:
            conn.close()

    app.dependency_overrides[get_db] = override_get_db
    with TestClient(app, raise_server_exceptions=False) as c:
        yield c
    app.dependency_overrides.clear()


def _register(client, email):
    return client.post("/auth/register", json={"email": email, "password": PASSWORD})


def _login(client, email, password=PASSWORD, **kw):
    return client.post("/auth/login", json={"email": email, "password": password}, **kw)


def _headers(client, email):
    _register(client, email)
    return {"Authorization": f"Bearer {_login(client, email).json()['access_token']}"}


# --- İstek sınırlama --------------------------------------------------------

def test_failed_logins_are_limited_per_email(client, monkeypatch):
    monkeypatch.setenv("RATE_LIMIT_LOGIN_PER_MINUTE", "3")
    _register(client, "a@test.com")
    _register(client, "b@test.com")
    assert [_login(client, "a@test.com", "yanlis-parola").status_code for _ in range(3)] == [401] * 3

    # Büyük/küçük harf ve sahte X-Forwarded-For sınırı atlatmaz; doğru parola da beklemelidir
    resp = _login(client, "A@test.com", headers={"X-Forwarded-For": "9.9.9.9"})
    assert resp.status_code == 429
    assert 1 <= int(resp.headers["retry-after"]) <= 60
    assert resp.json()["status_code"] == 429 and resp.json()["detail"]
    assert _login(client, "a@test.com").status_code == 429
    # Host başlığıyla yol sahteleme (CVE-2026-48710) auth kovasını atlatmaz
    assert rate_limit._general_bucket(Request({
        "type": "http", "method": "POST", "path": "/auth/login", "query_string": b"", "scheme": "http",
        "headers": [(b"host", b"x/baska?")], "client": ("1.1.1.1", 1), "server": ("x", 80),
    }))[0] == "auth-ip:1.1.1.1"
    # Aynı IP'deki (frontend vekili) başka kullanıcı etkilenmez
    assert _login(client, "b@test.com").status_code == 200


def test_successful_logins_do_not_consume_limit(client, monkeypatch):
    monkeypatch.setenv("RATE_LIMIT_LOGIN_PER_MINUTE", "2")
    _register(client, "a@test.com")
    assert all(_login(client, "a@test.com").status_code == 200 for _ in range(5))


def test_auth_endpoints_limited_per_ip(client, monkeypatch):
    monkeypatch.setenv("RATE_LIMIT_AUTH_IP_PER_MINUTE", "4")
    codes = [_register(client, f"u{i}@test.com").status_code for i in range(5)]
    assert codes == [201] * 4 + [429]


def test_general_limit_is_per_user(client, monkeypatch):
    a, b = _headers(client, "a@test.com"), _headers(client, "b@test.com")
    monkeypatch.setenv("RATE_LIMIT_USER_PER_MINUTE", "3")
    assert [client.get("/auth/me", headers=a).status_code for _ in range(4)] == [200, 200, 200, 429]
    assert client.get("/auth/me", headers=b).status_code == 200


def test_random_tokens_share_anonymous_bucket(client, monkeypatch):
    monkeypatch.setenv("RATE_LIMIT_ANON_PER_MINUTE", "2")
    codes = [client.get("/auth/me", headers={"Authorization": f"Bearer x{i}"}).status_code for i in range(3)]
    assert codes == [401, 401, 429]
    assert client.get("/system/health").status_code == 200  # sağlık denetimi muaf


def test_limit_can_be_disabled_and_bad_value_falls_back(client, monkeypatch):
    monkeypatch.setenv("RATE_LIMIT_ANON_PER_MINUTE", "1")
    monkeypatch.setenv("RATE_LIMIT_ENABLED", "false")
    assert [client.get("/auth/me").status_code for _ in range(3)] == [401] * 3
    monkeypatch.setenv("RATE_LIMIT_ANON_PER_MINUTE", "abc")
    assert rate_limit._limit("RATE_LIMIT_ANON_PER_MINUTE") == 300


def test_defaults_allow_twenty_concurrent_users(client):
    """20 kullanıcı: kayıt + giriş + 30'ar istek varsayılan sınırlarla 429 almaz."""
    codes = []

    def user(i):
        h = _headers(client, f"yuk{i}@test.com")
        codes.extend(client.get("/auth/me", headers=h).status_code for _ in range(30))

    threads = [threading.Thread(target=user, args=(i,)) for i in range(20)]
    [t.start() for t in threads]
    [t.join() for t in threads]
    assert codes == [200] * 600


def test_limiter_is_thread_safe_and_bounded(monkeypatch):
    lim = SlidingWindowLimiter(max_keys=5)
    allowed = []
    threads = [threading.Thread(target=lambda: allowed.extend(lim.hit("k", 50) is None for _ in range(20)))
               for _ in range(10)]
    [t.start() for t in threads]
    [t.join() for t in threads]
    assert sum(allowed) == 50
    for i in range(20):
        lim.hit(f"key{i}", 1)
    assert len(lim._hits) <= 5

    now = [1000.0]
    monkeypatch.setattr(rate_limit.time, "monotonic", lambda: now[0])
    lim.reset()
    assert lim.hit("t", 1) is None and lim.hit("t", 1) == 60
    now[0] += 60.0
    assert lim.hit("t", 1) is None


# --- Standart hata biçimi ---------------------------------------------------

def _assert_error(resp, code):
    assert resp.status_code == code
    body = resp.json()
    assert set(body) == {"status_code", "message", "detail"}
    assert body["status_code"] == code
    assert isinstance(body["message"], str) and body["message"]
    return body


def test_error_format_is_consistent(client):
    h = _headers(client, "a@test.com")
    _assert_error(client.get("/auth/me"), 401)
    body = _assert_error(client.get("/datasets/999", headers=h), 404)
    assert body["detail"] == body["message"]
    _assert_error(client.get("/boyle-bir-yol-yok"), 404)
    _assert_error(client.delete("/auth/login"), 405)
    _assert_error(_register(client, "a@test.com"), 409)
    _assert_error(client.get("/datasets?limit=0", headers=h), 422)


def test_validation_error_does_not_echo_password(client):
    resp = client.post("/auth/register", json={"email": "a@test.com", "password": "gizli"})
    body = _assert_error(resp, 422)
    assert "gizli" not in resp.text
    assert "en az 8 karakter" in body["message"]
    assert body["detail"][0]["loc"] == ["body", "password"]


def test_unhandled_exception_returns_safe_500_and_logs(client, monkeypatch, caplog):
    import src.api.routers.auth as auth_router

    def boom(_):
        raise RuntimeError("gizli-ic-ayrinti")

    monkeypatch.setattr(auth_router, "hash_password", boom)
    resp = _register(client, "a@test.com")
    _assert_error(resp, 500)
    assert "gizli-ic-ayrinti" not in resp.text
    assert any(r.name == "src.api.errors" and r.exc_info for r in caplog.records)


def test_password_over_72_bytes_is_rejected_cleanly(client):
    long_password = "ş" * 40  # 80 bayt
    resp = client.post("/auth/register", json={"email": "a@test.com", "password": long_password})
    assert resp.status_code == 422
    _register(client, "b@test.com")
    assert _login(client, "b@test.com", long_password).status_code == 401


@pytest.mark.parametrize("content", [b"\xff\xfe\x00\x01\x02", b"a,b\n1,2,3\n4\n5,6,7,8\n", b"   "])
def test_invalid_csv_returns_422(client, content, tmp_path, monkeypatch):
    monkeypatch.setenv("UPLOAD_DIR", str(tmp_path / "up"))
    h = _headers(client, "a@test.com")
    resp = client.post("/datasets/upload", headers=h, files={"file": ("bozuk.csv", content, "text/csv")})
    _assert_error(resp, 422)


# --- Yapılandırma -----------------------------------------------------------

def _import_config(tmp_path, **env):
    # cwd boş dizin: load_dotenv gerçek .env dosyasını bulmasın diye dotenv etkisizleştirilir.
    code = "import dotenv; dotenv.load_dotenv = lambda *a, **k: False; import src.core.config"
    base = {k: v for k, v in os.environ.items() if k not in ("SECRET_KEY", "APP_ENV")}
    return subprocess.run([sys.executable, "-c", code], cwd=tmp_path, capture_output=True, text=True,
                          env={**base, "PYTHONPATH": str(ROOT), **env})


@pytest.mark.parametrize("key", [None, "", "CHANGE_ME_before_production", "kisa"])
def test_production_refuses_weak_secret(tmp_path, key):
    env = {} if key is None else {"SECRET_KEY": key}
    result = _import_config(tmp_path, APP_ENV="production", **env)
    assert result.returncode != 0 and "SECRET_KEY" in result.stderr


def test_production_accepts_strong_secret_and_dev_only_warns(tmp_path):
    assert _import_config(tmp_path, APP_ENV="production", SECRET_KEY="k" * 64).returncode == 0
    dev = _import_config(tmp_path)
    assert dev.returncode == 0 and "SECRET_KEY" in dev.stderr


def test_env_example_lists_every_variable_without_secrets():
    text = (ROOT / ".env.example").read_text(encoding="utf-8")
    documented = set(re.findall(r"^#?\s?([A-Z][A-Z0-9_]+)=", text, re.M))
    used = set()
    for path in (ROOT / "src").rglob("*.py"):
        used |= set(re.findall(r"(?:getenv|environ\.get)\(\s*[\"']([A-Z0-9_]+)[\"']",
                               path.read_text(encoding="utf-8")))
    used |= set(rate_limit._DEFAULTS)
    assert used - documented == set()
    for secret in ("SECRET_KEY", "LLM_API_KEY"):
        assert re.search(rf"^#?\s?{secret}=\s*$", text, re.M)
