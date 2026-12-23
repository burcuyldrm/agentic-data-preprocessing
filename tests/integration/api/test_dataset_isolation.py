"""
NFR-04 — Yüklenen veri setlerinde kullanıcı izolasyonu (A/B kullanıcı testleri).
"""

import json
import threading
import time

import pytest
from fastapi.testclient import TestClient

import src.config as _cfg
from src.api.dependencies import get_db
from src.api.main import app
from src.datasets.access import can_access_dataset, grant_dataset_access, visible_dataset_name
from src.memory import init_db, save_dataset

_CSV = "yas,gelir,hedef\n" + "".join(f"{20 + i},{1000 + 7 * i},{i % 2}\n" for i in range(60))


@pytest.fixture
def client(tmp_path, monkeypatch):
    db_file = str(tmp_path / "iso.db")
    monkeypatch.setattr(_cfg, "DB_PATH", db_file)
    monkeypatch.setenv("UPLOAD_DIR", str(tmp_path / "uploads"))

    def override_get_db():
        conn = init_db(db_file)
        try:
            yield conn
        finally:
            conn.close()

    app.dependency_overrides[get_db] = override_get_db
    with TestClient(app) as c:
        c.db_file = db_file
        yield c
    app.dependency_overrides.clear()


@pytest.fixture
def db(client):
    conn = init_db(client.db_file)
    yield conn
    conn.close()


def _login(client, email):
    uid = client.post("/auth/register", json={"email": email, "password": "Pass1234"}).json()["user_id"]
    token = client.post("/auth/login", json={"email": email, "password": "Pass1234"}).json()["access_token"]
    return {"Authorization": f"Bearer {token}"}, uid


def _upload(client, headers, name, content=_CSV):
    resp = client.post("/datasets/upload", headers=headers, files={"file": (name, content, "text/csv")})
    assert resp.status_code == 201, resp.text
    return resp.json()


def _public_dataset(db, tmp_path, name="heart"):
    path = tmp_path / f"{name}.csv"
    path.write_text(_CSV + "99,1,0\n")
    return save_dataset(db, {"source": "openml", "source_dataset_id": "53", "name": name,
                             "file_path": str(path), "file_hash": f"hash-{name}",
                             "row_count": 61, "column_count": 3})


def _add_run(db, user_id, dataset_id):
    cur = db.execute("INSERT INTO analysis_runs (user_id, dataset_id, user_request) VALUES (?, ?, 'x')",
                     (user_id, dataset_id))
    db.commit()
    return cur.lastrowid


def _add_experience(db, user_id, dataset_id, run_id):
    cur = db.execute(
        """INSERT INTO memory_experiences (dataset_id, dataset_hash, analysis_run_id, user_id,
               experiment_mode, task_type, profile_fingerprint, strategy_json, strategy_signature,
               primary_metric, attempt_number, status, failure_reason, protocol_version, random_seed)
           VALUES (?, 'gizli-hash', ?, ?, 'C', 'classification', '{}', '{"scaling_method": "robust"}',
                   's', 'macro_f1', 1, 'failed', 'could not convert: Ahmet', 'v', 42)""",
        (dataset_id, run_id, user_id))
    db.commit()
    return cur.lastrowid


@pytest.mark.parametrize("suffix", ["", "/preview", "/profile", "/profile/full?target=hedef"])
def test_other_user_gets_same_404_as_missing(client, suffix):
    a, _ = _login(client, "a@test.com")
    b, _ = _login(client, "b@test.com")
    ds = _upload(client, a, "gizli_hastalar.csv")["id"]

    resp = client.get(f"/datasets/{ds}{suffix}", headers=b)
    missing = client.get(f"/datasets/{ds + 999}{suffix}", headers=b)
    assert resp.status_code == missing.status_code == 404
    assert resp.json()["detail"].replace(str(ds), "N") == missing.json()["detail"].replace(str(ds + 999), "N")
    if suffix != "/profile":  # analiz yapılmadığı için profil kaydı yok
        assert client.get(f"/datasets/{ds}{suffix}", headers=a).status_code == 200


def test_list_is_scoped_and_public_sources_shared(client, db, tmp_path):
    a, _ = _login(client, "a@test.com")
    b, _ = _login(client, "b@test.com")
    _upload(client, a, "gizli.csv")
    public = _public_dataset(db, tmp_path)

    assert {d["name"] for d in client.get("/datasets", headers=a).json()} == {"gizli.csv", "heart"}
    assert [d["id"] for d in client.get("/datasets", headers=b).json()] == [public]
    assert client.get(f"/datasets/{public}/preview", headers=b).status_code == 200


def test_same_content_shares_row_but_not_name(client, db):
    a, uid_a = _login(client, "a@test.com")
    b, uid_b = _login(client, "b@test.com")
    first = _upload(client, a, "a_gizli_ad.csv")
    db.execute("UPDATE dataset_access SET created_at = '2020-01-01 00:00:00'")
    db.commit()
    second = _upload(client, b, "b_dosyasi.csv")

    assert first["id"] == second["id"]
    assert second["name"] == "b_dosyasi.csv"
    # Tekrar yalnızca kendi erişimi olana bildirilir; B, A'nın yüklediğini öğrenmez
    assert first["duplicate"] is False and second["duplicate"] is False
    assert _upload(client, b, "b_yeniden.csv")["duplicate"] is True
    assert not second["created_at"].startswith("2020")
    for path in ("", f"/{first['id']}", f"/{first['id']}/preview", f"/{first['id']}/profile/full?target=hedef"):
        body = client.get(f"/datasets{path}", headers=b).text
        assert "a_gizli_ad" not in body and "b_dosyasi.csv" in body
    assert client.get(f"/datasets/{first['id']}", headers=a).json()["name"] == "a_gizli_ad.csv"
    assert visible_dataset_name(db, uid_a, first["id"]) == "a_gizli_ad.csv"
    assert visible_dataset_name(db, uid_b, first["id"]) == "b_dosyasi.csv"


def test_orchestrator_style_row_is_closed_until_granted(client, db):
    _, uid_a = _login(client, "a@test.com")
    _, uid_b = _login(client, "b@test.com")
    # Orkestratör source vermez; save_dataset varsayılanı 'upload'tır.
    ds = save_dataset(db, {"name": "x.csv", "file_path": "/tmp/x.csv", "file_hash": "h"})
    assert not can_access_dataset(db, uid_a, ds)
    grant_dataset_access(db, uid_a, ds)
    grant_dataset_access(db, uid_a, ds, "benim.csv")
    grant_dataset_access(db, uid_a, ds, "baska.csv")
    assert can_access_dataset(db, uid_a, ds)
    assert visible_dataset_name(db, uid_a, ds) == "benim.csv"
    assert not can_access_dataset(db, uid_b, ds)
    assert not can_access_dataset(db, uid_a, 999)


def test_memory_hides_private_name_hash_and_error(client, db):
    a, uid_a = _login(client, "a@test.com")
    b, _ = _login(client, "b@test.com")
    ds = _upload(client, a, "gizli_hastalar.csv")["id"]
    exp = _add_experience(db, uid_a, ds, _add_run(db, uid_a, ds))

    for path in ("/memory/experiences", f"/memory/experiences/{exp}"):
        body = client.get(path, headers=b)
        assert body.status_code == 200
        for secret in ("gizli_hastalar", "gizli-hash", "Ahmet"):
            assert secret not in body.text
        own = client.get(path, headers=a).text
        assert "gizli_hastalar.csv" in own and "Ahmet" in own
    item = client.get(f"/memory/experiences/{exp}", headers=b).json()
    assert item["dataset_name"] == "Özel veri seti" and item["user_id"] is None

    # Arama, gizli adı evet/hayır yanıtıyla da sızdırmamalı
    assert client.get("/memory/experiences?q=gizli_has", headers=b).json() == {"total": 0, "items": []}
    assert client.get("/memory/experiences?q=gizli_has", headers=a).json()["total"] == 1
    assert client.get("/memory/experiences?q=robust", headers=b).json()["total"] == 1


def test_stored_retrievals_are_redacted(client, db, tmp_path):
    a, uid_a = _login(client, "a@test.com")
    b, uid_b = _login(client, "b@test.com")
    ds_a = _upload(client, a, "gizli_a.csv")["id"]
    run_a = _add_run(db, uid_a, ds_a)
    run_b = _add_run(db, uid_b, _public_dataset(db, tmp_path))
    db.execute(
        "INSERT INTO memory_retrievals (analysis_run_id, hit, threshold, result_json) VALUES (?, 1, 0.8, ?)",
        (run_b, json.dumps({
            "experiences": [{"experience_id": 1, "source_dataset_id": ds_a, "source_dataset_name": "gizli_a.csv"}],
            "nearest_below_threshold": {"source_run_id": run_a, "source_dataset_name": "gizli_a.csv"},
        })))
    db.commit()
    resp = client.get("/memory/retrievals", headers=b)
    assert resp.status_code == 200 and len(resp.json()) == 1
    assert "gizli_a" not in resp.text
    assert resp.json()[0]["dataset_name"] == "heart"


def test_system_counts_are_scoped(client):
    a, _ = _login(client, "a@test.com")
    b, _ = _login(client, "b@test.com")
    _upload(client, a, "gizli.csv")
    counts_a = client.get("/system/status", headers=a).json()["database"]["row_counts"]
    counts_b = client.get("/system/status", headers=b).json()["database"]["row_counts"]
    assert counts_a["datasets"] == 1 and counts_b["datasets"] == 0
    assert "users" not in counts_b


def test_migration_backfills_once_and_keeps_data(tmp_path):
    path = str(tmp_path / "eski.db")
    conn = init_db(path)
    for i in (2, 3):
        conn.execute("INSERT INTO users (id, email, password_hash) VALUES (?, ?, 'x')", (i, f"u{i}@t.com"))
    owned, by_job, orphan, late = (
        save_dataset(conn, {"name": f"{n}.csv", "file_path": n, "file_hash": n})
        for n in ("owned", "by_job", "orphan", "late"))
    _add_run(conn, 2, owned)
    conn.execute(
        "INSERT INTO async_jobs (job_id, user_id, job_type, dataset_id, request_json) "
        "VALUES ('j', 3, 'upload_analysis', ?, '{\"upload_name\": \"u3.csv\"}')", (by_job,))
    # Eski sürüm veritabanı: tablo yok, user_version = 0
    conn.execute("DROP TABLE dataset_access")
    conn.execute("PRAGMA user_version = 0")
    conn.commit()
    before = [tuple(r) for r in conn.execute("SELECT * FROM datasets")]
    conn.close()

    conn = init_db(path)
    try:
        assert [tuple(r) for r in conn.execute("SELECT * FROM datasets")] == before
        granted = {tuple(r) for r in conn.execute("SELECT dataset_id, user_id, display_name FROM dataset_access")}
        assert granted == {(owned, 2, "owned.csv"), (by_job, 3, "u3.csv")}
        assert not any(can_access_dataset(conn, u, orphan) for u in (2, 3))
        # Doldurma tekrarlanmaz: sonradan oluşan çalıştırma kendiliğinden erişim vermez
        _add_run(conn, 3, late)
        conn.close()
        conn = init_db(path)
        assert not can_access_dataset(conn, 3, late)
    finally:
        conn.close()


def test_concurrent_first_open_does_not_race_migrations(tmp_path):
    """Yeni veritabanını aynı anda açan bağlantılar 'duplicate column' hatası almaz."""
    path = str(tmp_path / "yaris.db")
    errors = []

    def open_db():
        try:
            init_db(path).close()
        except Exception as exc:
            errors.append(repr(exc))

    threads = [threading.Thread(target=open_db) for _ in range(20)]
    [t.start() for t in threads]
    [t.join() for t in threads]
    assert [e for e in errors if "duplicate column" in e] == []


# ---------------------------------------------------------------------------
# Uçtan uca: iş akışı, senkron analiz, geçmiş ve deneyim belleği
# ---------------------------------------------------------------------------

# Değerler tekrar eder; tümü benzersiz sütunlar kimlik sayılıp atılırdı.
_MODEL_CSV = "yas,gelir,hedef\n" + "".join(
    f"{20 + i % 13},{1000 + 50 * (i % 17)},{int(i % 13 > 6)}\n" for i in range(120)
)


def _wait_job(client, headers, job_id, timeout=90):
    deadline = time.time() + timeout
    while time.time() < deadline:
        body = client.get(f"/analysis/status/{job_id}", headers=headers).json()
        if body.get("status") not in ("running", "queued"):
            return body
        time.sleep(0.2)
    raise AssertionError("iş zamanında bitmedi")


def test_other_user_cannot_start_workflow_on_private_dataset(client, db):
    ha, _ = _login(client, "wa@x.com")
    hb, _ = _login(client, "wb@x.com")
    ds = _upload(client, ha, "gizli_a.csv", _MODEL_CSV)["id"]
    body = {"dataset_id": ds, "target": "hedef", "llm_mode": "deterministic", "experiment_mode": "A"}
    denied = client.post("/analysis/jobs", headers=hb, json=body)
    missing = client.post("/analysis/jobs", headers=hb, json={**body, "dataset_id": 999999})
    assert denied.status_code == missing.status_code == 404
    assert "gizli_a" not in denied.text
    assert db.execute("SELECT COUNT(*) FROM async_jobs").fetchone()[0] == 0

    accepted = client.post("/analysis/jobs", headers=ha, json=body)
    assert accepted.status_code == 202, accepted.text
    assert _wait_job(client, ha, accepted.json()["job_id"])["status"] == "completed"


def test_sync_run_upload_is_visible_only_to_uploader(client):
    ha, _ = _login(client, "sa@x.com")
    hb, _ = _login(client, "sb@x.com")
    resp = client.post("/analysis/run", headers=ha, data={"target": "hedef"},
                       files={"file": ("senkron_a.csv", _MODEL_CSV, "text/csv")})
    assert resp.status_code == 200, resp.text
    assert resp.json()["status"] == "completed"
    assert "senkron_a.csv" in client.get("/datasets", headers=ha).text
    assert "senkron_a" not in client.get("/datasets", headers=hb).text


def test_same_content_and_memory_do_not_leak_file_name(client, db):
    """B aynı içeriği ve benzer bir dosyayı kullanınca A'nın dosya adını hiçbir yanıtta görmez."""
    ha, _ = _login(client, "ma@x.com")
    hb, _ = _login(client, "mb@x.com")
    similar = _MODEL_CSV + "25,1100,0\n30,1200,1\n"
    ds_a = _upload(client, ha, "cok_gizli_a.csv", _MODEL_CSV)["id"]
    base = {"target": "hedef", "llm_mode": "deterministic"}
    job = client.post("/analysis/jobs", headers=ha, json={**base, "dataset_id": ds_a, "experiment_mode": "C"})
    assert _wait_job(client, ha, job.json()["job_id"])["status"] == "completed"

    same = _upload(client, hb, "b_ayni.csv", _MODEL_CSV)["id"]
    other = _upload(client, hb, "b_benzer.csv", similar)["id"]
    assert same == ds_a
    for ds, mode in ((same, "A"), (other, "D")):
        job_id = client.post("/analysis/jobs", headers=hb,
                             json={**base, "dataset_id": ds, "experiment_mode": mode}).json()["job_id"]
        done = _wait_job(client, hb, job_id)
        assert done["status"] == "completed"
        events = client.get(f"/analysis/jobs/{job_id}/events", headers=hb)
        assert events.status_code == 200
        assert "cok_gizli_a" not in json.dumps(done) + events.text
        assert "cok_gizli_a" not in client.get(f"/results/{job_id}", headers=hb).text
    # Bellek gerçekten A'nın deneyimini getirmiş olmalı; aksi halde test bir şey kanıtlamaz.
    hit = db.execute("SELECT hit, result_json FROM memory_retrievals ORDER BY id DESC LIMIT 1").fetchone()
    assert hit["hit"] == 1
    assert "cok_gizli_a" not in hit["result_json"]
    runs = client.get("/analysis/runs", headers=hb)
    assert "b_ayni.csv" in runs.text and "cok_gizli_a" not in runs.text
    for run in runs.json():
        assert "cok_gizli_a" not in client.get(f"/analysis/runs/{run['id']}", headers=hb).text
    assert client.get("/analysis/runs?q=cok_gizli", headers=hb).json() == []


def test_sync_run_keeps_file_usable_and_broken_record_heals(client, db):
    """/analysis/run kaydı sonradan da kullanılabilir; dosyası kaybolan kayıt yeniden yüklemede onarılır."""
    h, _ = _login(client, "kalici@x.com")
    resp = client.post("/analysis/run", headers=h, data={"target": "hedef", "experiment_mode": "A"},
                       files={"file": ("k.csv", _MODEL_CSV, "text/csv")})
    assert resp.status_code == 200, resp.text
    ds = db.execute("SELECT id, file_path FROM datasets").fetchone()
    assert client.get(f"/datasets/{ds['id']}/preview", headers=h).status_code == 200

    db.execute("UPDATE datasets SET file_path = '/yok/eski.csv' WHERE id = ?", (ds["id"],))
    db.commit()
    assert client.get(f"/datasets/{ds['id']}/preview", headers=h).status_code != 200
    assert _upload(client, h, "k.csv", _MODEL_CSV)["id"] == ds["id"]
    assert client.get(f"/datasets/{ds['id']}/preview", headers=h).status_code == 200


def test_sync_run_rejects_more_than_five_attempts(client):
    h, _ = _login(client, "sinir@x.com")
    resp = client.post("/analysis/run", headers=h, data={"target": "hedef", "max_attempts": "6"},
                       files={"file": ("k.csv", _MODEL_CSV, "text/csv")})
    assert resp.status_code == 422
