"""
Çalışan backend'e karşı E2E güvenlik ve dayanıklılık testleri (#34).

Mock kullanmaz; E2E_API_URL tanımlı değilse atlanır. pytest.ini'deki testpaths
bu klasörü içermez, dolayısıyla normal test koşusuna karışmaz.

  E2E_API_URL=http://127.0.0.1:8021 python -m pytest tests/e2e -q
  E2E_NETWORK=1 eklenirse OpenML'den gerçek veri seti de sınanır.
"""

import os
import random
import time
import uuid

import httpx
import pytest

API = os.getenv("E2E_API_URL")
pytestmark = pytest.mark.skipif(not API, reason="E2E_API_URL tanımlı değil")
PASSWORD = "Parola123!"
INTERNALS = ("Traceback", "site-packages", 'File "', "sqlite3.", "not finite", "too large to convert")


def _user(tag: str) -> httpx.Client:
    email = f"{tag}-{uuid.uuid4().hex[:10]}@example.com"
    creds = {"email": email, "password": PASSWORD}
    assert httpx.post(f"{API}/auth/register", json=creds).status_code == 201
    token = httpx.post(f"{API}/auth/login", json=creds).json()["access_token"]
    # keep-alive kapalı: uvicorn yakalanmayan hatadan sonra bağlantıyı kapatır.
    return httpx.Client(base_url=API, headers={"Authorization": f"Bearer {token}"}, timeout=120,
                        limits=httpx.Limits(max_keepalive_connections=0))


def _csv(rows: int = 120, header: str = "yas,gelir,sehir,ozel_hedef") -> bytes:
    rnd = random.Random(uuid.uuid4().int)
    lines = [header]
    for _ in range(rows):
        age, income = rnd.randint(18, 80), rnd.randint(1000, 9000)
        lines.append(f"{age},{income},{rnd.choice(['Ankara', 'İzmir'])},{'evet' if age + rnd.random() * 30 > 60 else 'hayir'}")
    return ("\n".join(lines) + "\n").encode()


def _upload(client, name, data):
    return client.post("/datasets/upload", files={"file": (name, data)})


def _run(client, timeout=240, **body):
    body = {"experiment_mode": "ALL", "llm_mode": "deterministic", "max_attempts": 3, **body}
    r = client.post("/analysis/jobs", json=body)
    assert r.status_code == 202, r.text
    end = time.time() + timeout
    while time.time() < end:
        job = client.get(f"/analysis/status/{r.json()['job_id']}", params={"include_events": True}).json()
        if job["status"] != "running":
            return job
        time.sleep(0.5)
    pytest.fail("iş süresinde bitmedi")


@pytest.fixture(scope="module")
def owner():
    client = _user("sahip")
    data = _csv()
    dataset = _upload(client, "SAHIBIN_dosyasi.csv", data).json()["id"]
    job = _run(client, dataset_id=dataset, target="ozel_hedef")
    assert job["status"] == "completed"
    return {"client": client, "data": data, "dataset": dataset, "job": job["job_id"], "run": job["run_id"]}


@pytest.fixture(scope="module")
def stranger():
    return _user("yabanci")


PRIVATE = ["/datasets/{dataset}", "/datasets/{dataset}/preview", "/datasets/{dataset}/profile",
           "/datasets/{dataset}/profile/full?target=yas", "/analysis/status/{job}", "/analysis/jobs/{job}/events",
           "/results/{job}", "/analysis/runs/{run}", "/analysis/runs/{run}/attempts", "/analysis/runs/{run}/report",
           "/analysis/runs/{run}/export"]
LISTS = ["/datasets", "/analysis/jobs", "/analysis/runs", "/analysis/runs/stats", "/analysis/runs/compare", "/memory",
         "/memory/stats", "/memory/experiences", "/memory/experiences/stats", "/memory/retrievals", "/system/status"]


@pytest.mark.parametrize("path", PRIVATE)
def test_private_resource_is_owner_only(owner, stranger, path):
    url = path.format(**owner)
    assert owner["client"].get(url).status_code == 200
    denied = stranger.get(url)
    assert denied.status_code == 404
    assert "SAHIBIN" not in denied.text and "ozel_hedef" not in denied.text
    assert httpx.get(API + url).status_code == 401


@pytest.mark.parametrize("path", LISTS)
def test_lists_do_not_leak(owner, stranger, path):
    r = stranger.get(path)
    assert r.status_code == 200
    assert "SAHIBIN" not in r.text and "ozel_hedef" not in r.text and owner["job"] not in r.text
    assert httpx.get(API + path).status_code == 401


def test_stranger_cannot_start_job_on_private_dataset(owner, stranger):
    assert stranger.post("/analysis/jobs", json={"dataset_id": owner["dataset"], "target": "yas"}).status_code == 404


def test_same_content_does_not_reveal_other_users_name(owner):
    other = _user("ayni")
    r = _upload(other, "kopya.csv", owner["data"]).json()
    assert r["name"] == "kopya.csv" and r["duplicate"] is False and r["analysis_count"] == 0
    assert "SAHIBIN" not in other.get(f"/datasets/{r['id']}/preview").text


def test_same_content_does_not_reveal_other_users_profile(owner):
    """BULGU: dataset_profiles veri seti başına tektir; ilk kullanıcının hedefi ikinciye görünür."""
    other = _user("ayni-profil")
    dataset = _upload(other, "kopya.csv", owner["data"]).json()["id"]
    r = other.get(f"/datasets/{dataset}/profile")
    assert r.status_code == 404, f"başka kullanıcının hedefi göründü: {r.json().get('target_column')}"


@pytest.mark.parametrize("name,data,code", [
    ("a.csv", b"", 422), ("a.csv", b"a,b\n", 422), ("a.csv", b"a,b\n1,2\n", 422), ("a.exe", _csv(20), 422),
    ("a.csv", b"PK\x03\x04" + b"x" * 100, 422), ("a.csv", b'a,b\n"1,2\n' + b"3,4\n" * 30, 422),
    ("a.csv", "ş,b\n".encode("cp1254") * 30, 422), ("a.csv", b"a,b\n" + b"1,2\n" * (51 * 1024 * 256), 413),
], ids=["bos", "baslik", "az-satir", "uzanti", "zip", "tirnak", "kodlama", "51mb"])
def test_bad_files_are_rejected_safely(stranger, name, data, code):
    r = _upload(stranger, name, data)
    assert r.status_code == code
    assert not [k for k in INTERNALS if k in r.text]


@pytest.mark.parametrize("header,target", [
    ("yaş,gelir düzeyi (₺),şehir,İĞÜŞÖÇ hedefi", "İĞÜŞÖÇ hedefi"),
    ("a'; DROP TABLE users;--,b,c,h", "h"), ("<img src=x onerror=alert(1)>,b,c,{{7*7}}", "{{7*7}}"),
], ids=["turkce", "sql", "xss"])
def test_unusual_column_names_complete(stranger, header, target):
    dataset = _upload(stranger, "x.csv", _csv(80, header)).json()["id"]
    assert _run(stranger, dataset_id=dataset, target=target)["status"] == "completed"


@pytest.mark.parametrize("rows", [
    [f"{i},{i % 7},evet" for i in range(60)],
    [f",,{'a' if i % 2 else 'b'}" for i in range(60)],
    [f"{i},{i % 7}," for i in range(60)],
    [f"{'inf' if i % 7 == 0 else i / 3},{i % 5},{'a' if i % 2 else 'b'}" for i in range(60)],
], ids=["tek-sinif", "ozellik-bos", "hedef-bos", "sonsuz"])
def test_unusable_data_fails_with_safe_message(stranger, rows):
    dataset = _upload(stranger, "x.csv", ("x,y,h\n" + "\n".join(rows) + "\n").encode()).json()["id"]
    job = _run(stranger, dataset_id=dataset, target="h", experiment_mode="C")
    assert job["status"] in ("failed", "completed")
    assert job["status"] == "completed" or job["error"]
    assert not [k for k in INTERNALS if k in str(job)], job["error"]


@pytest.mark.parametrize("path", ["/datasets/{n}", "/analysis/runs/{n}", "/analysis/runs?offset={n}", "/memory/experiences/{n}"])
def test_oversized_integers_are_client_errors(stranger, path):
    assert stranger.get(path.format(n=10**30)).status_code < 500


@pytest.mark.skipif(not os.getenv("E2E_NETWORK"), reason="E2E_NETWORK tanımlı değil")
def test_real_openml_dataset_end_to_end():
    client = _user("openml")
    found = client.post("/research/search", json={"query": "breast cancer diagnosis classification",
                                                  "llm_mode": "deterministic", "sources": ["openml"]}).json()
    assert found["candidates"]
    reg = client.post("/research/register", json={"source": "openml", "source_id": "15", "name": "breast-w"}).json()
    assert reg["status"] == "success"
    job = _run(client, dataset_id=reg["dataset_id"], target=reg["suggested_target"], max_attempts=5)
    assert [r["status"] for r in job["result"]["runs"]] == ["completed"] * 4
    for r in job["result"]["runs"]:
        run = client.get(f"/analysis/runs/{r['run_id']}").json()
        assert run["job_id"] == job["job_id"] and run["attempts"] and run["report"]["final_test_primary_score"] is not None
