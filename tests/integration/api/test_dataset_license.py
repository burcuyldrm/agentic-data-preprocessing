"""Veri seti lisansı: araştırma → kayıt → rapor akışı, bilinmeyen lisans ve eski veritabanı (ağ yok)."""

from __future__ import annotations

import io
import sqlite3
import time
from pathlib import Path
from unittest.mock import patch

import pandas as pd
import pytest
from fastapi.testclient import TestClient

import src.agents.research_agent as research_agent
import src.config as config
from src.agents.openml_provider import enrich_openml_candidate
from src.agents.schemas import DatasetCandidate
from src.agents.uci_provider import enrich_uci_candidate
from src.agents.validator import store_dataframe
from src.api.main import app
from src.datasets.repository import save_dataset
from src.persistence.db import init_db

_UNKNOWN = {"license": None, "license_status": "unknown", "license_source": None}
_CSV = "yas,gelir,hedef\n" + "".join(
    f"{20 + i % 13},{1000 + 50 * (i % 17)},{int(i % 13 > 6)}\n" for i in range(120)
)
_API_URL = "https://www.openml.org/api/v1/json/data/53"
_PAGE_URL = "https://archive.ics.uci.edu/dataset/45"
_PAGE = ('<h1 class="x">License</h1> <div class="prose"><p>This dataset is licensed under a\n'
         '<a href="https://creativecommons.org/licenses/by/4.0/legalcode">Creative Commons Attribution 4.0 '
         'International</a>\n(CC BY 4.0) license.</p></div>')
_LINKED = '<h1>License</h1> <div><p>See linked dataset for licensing information.</p></div>'


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "DB_PATH", str(tmp_path / "lisans.db"))
    monkeypatch.setenv("UPLOAD_DIR", str(tmp_path / "uploads"))
    monkeypatch.setenv("RESEARCH_STORAGE_DIR", str(tmp_path / "research"))
    # conftest ağa çıkmasın diye zenginleştirmeyi kapatır; burada yalnızca HTTP katmanı sahtedir.
    monkeypatch.setattr(research_agent, "enrich_candidate", lambda c: (
        enrich_openml_candidate if c.source == "openml" else enrich_uci_candidate)(c))
    with TestClient(app) as c:
        c.post("/auth/register", json={"email": "a@t.com", "password": "Pass1234"})
        token = c.post("/auth/login", json={"email": "a@t.com", "password": "Pass1234"}).json()["access_token"]
        c.headers["Authorization"] = f"Bearer {token}"
        yield c


@pytest.fixture
def openml(monkeypatch):
    """OpenML metadata yanıtı; `state["licence"]` değiştirilebilir."""
    state = {"licence": "CC BY 4.0"}

    def download(candidate, storage_dir):
        df = pd.read_csv(io.StringIO(_CSV))
        return (*store_dataframe(df, storage_dir, "openml", candidate.source_id, "kalp"), "hedef")

    monkeypatch.setattr("src.agents.openml_provider.fetch_json", lambda url, **_: {
        "data_set_description": {"default_target_attribute": "hedef", "licence": state["licence"]}})
    monkeypatch.setattr(research_agent, "download_openml_dataset", download)
    return state


def _dataset_in_report(client, dataset_id: int) -> list[dict]:
    """Aynı veri setini analiz eder; lisansın göründüğü bütün yanıtları döndürür."""
    job = client.post("/analysis/jobs", json={
        "dataset_id": dataset_id, "target": "hedef", "experiment_mode": "A", "llm_mode": "deterministic"})
    assert job.status_code == 202, job.text
    return _views(client, job.json()["job_id"], dataset_id)


def _views(client, job_id: str, dataset_id: int) -> list[dict]:
    for _ in range(600):
        result = client.get(f"/results/{job_id}").json()
        if result["ready"]:
            break
        time.sleep(0.1)
    assert result["status"] == "completed", result
    run = result["results"][0]
    detail = client.get(f"/analysis/runs/{run['run_id']}").json()
    return [
        run, detail, detail["report"],
        client.get(f"/analysis/runs/{run['run_id']}/report").json(),
        client.get(f"/analysis/runs/{run['run_id']}/export").json(),
        client.get(f"/datasets/{dataset_id}").json(),
        next(d for d in client.get("/datasets").json() if d["id"] == dataset_id),
    ]


def _assert_all(views: list[dict], expected: dict) -> None:
    for view in views:
        assert {k: view[k] for k in expected} == expected


# ---------------------------------------------------------------------------
# Araştırma → kayıt → rapor
# ---------------------------------------------------------------------------

def test_registered_license_reaches_every_report(client, openml):
    body = client.post("/research/register", json={
        "source": "openml", "source_id": "53", "name": "kalp",
        # İstemcinin gönderdiği lisans yok sayılır; sağlayıcınınki geçerlidir.
        "license": "UYDURMA", "license_source": "https://kotu.test", "license_status": "known",
    }).json()
    expected = {"license": "CC BY 4.0", "license_status": "known", "license_source": _API_URL,
                "source_url": "https://www.openml.org/d/53"}
    assert body["status"] == "success", body
    _assert_all([body, *_dataset_in_report(client, body["dataset_id"])], expected)


def test_autonomous_research_stores_license(client, openml):
    candidate = DatasetCandidate(name="heart", source="openml", source_id="53", row_count=120, feature_count=2,
                                 default_target="hedef", reported_task_type="classification")
    with patch.object(research_agent, "search_openml", return_value=[candidate]), \
         patch.object(research_agent, "search_uci", return_value=[]):
        job = client.post("/analysis/jobs", json={
            "query": "heart classification", "experiment_mode": "A", "llm_mode": "deterministic"}).json()
        views = _views(client, job["job_id"], 1)
    _assert_all([*views, views[1]["research"]],
                {"license": "CC BY 4.0", "license_status": "known", "license_source": _API_URL})


@pytest.mark.parametrize("licence", [None, "", "Unknown"])
def test_unknown_license_is_never_invented(client, openml, licence):
    openml["licence"] = licence
    body = client.post("/research/register", json={
        "source": "openml", "source_id": "53", "license": "MIT"}).json()
    _assert_all([body, *_dataset_in_report(client, body["dataset_id"])], _UNKNOWN)


def test_metadata_failure_keeps_dataset_with_unknown_license(client, openml, monkeypatch):
    monkeypatch.setattr(research_agent, "enrich_candidate",
                        lambda c: c.model_copy(update={"metadata_status": "unavailable"}))
    body = client.post("/research/register", json={"source": "openml", "source_id": "53"}).json()
    assert body["status"] == "success"
    _assert_all([body, client.get(f"/datasets/{body['dataset_id']}").json()], _UNKNOWN)


def test_upload_license_is_unknown(client):
    body = client.post("/datasets/upload", files={"file": ("a.csv", _CSV.encode(), "text/csv")}).json()
    _assert_all([body, *_dataset_in_report(client, body["id"])], {**_UNKNOWN, "source_url": None})


# ---------------------------------------------------------------------------
# Paylaşılan kayıt
# ---------------------------------------------------------------------------

def _info(**extra) -> dict:
    return {"name": "x", "file_path": "/yok/x.csv", "file_hash": "h", "source": "openml",
            "source_dataset_id": "53", **extra}


def _license(conn, dataset_id: int):
    return tuple(conn.execute(
        "SELECT license, license_status, license_source FROM datasets WHERE id = ?", (dataset_id,)).fetchone())


def test_re_registration_completes_unknown_but_never_overwrites(tmp_path):
    conn = init_db(str(tmp_path / "t.db"))
    try:
        dataset_id = save_dataset(conn, _info())
        assert _license(conn, dataset_id) == (None, "unknown", None)
        for licence in ("CC0", None, "MIT"):
            assert save_dataset(conn, _info(license=licence, license_source=f"https://k/{licence}")) == dataset_id
            assert _license(conn, dataset_id) == ("CC0", "known", "https://k/CC0")
    finally:
        conn.close()


@pytest.mark.parametrize("existing", [{"source": "upload", "source_dataset_id": None}, {"source_dataset_id": "99"}])
def test_same_content_from_another_source_does_not_receive_license(tmp_path, existing):
    conn = init_db(str(tmp_path / "t.db"))
    try:
        dataset_id = save_dataset(conn, _info(**existing))
        save_dataset(conn, _info(license="CC0", license_source="https://k"))
        assert _license(conn, dataset_id) == (None, "unknown", None)
    finally:
        conn.close()


# ---------------------------------------------------------------------------
# Sağlayıcı: UCI sayfası
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("page, licence", [
    (_PAGE, "Creative Commons Attribution 4.0 International (CC BY 4.0)"),
    (_LINKED, None),
    ("<h1>License</h1><div></div>", None),
    ("<p>This dataset is licensed under a CC0 license.</p>", None),  # License bölümü dışında
    ("", None),
])
def test_uci_license_comes_from_dataset_page(page, licence):
    candidate = DatasetCandidate(name="Heart", source="uci", source_id="45")
    with patch("src.agents.uci_provider.fetch_json", return_value={"status": 200, "data": {"num_instances": 5}}), \
         patch("src.agents.uci_provider.fetch_text", return_value=page) as fetch:
        c = enrich_uci_candidate(candidate)
    assert fetch.call_args[0][0] == _PAGE_URL
    assert (c.license, c.license_status, c.metadata_status) == (licence, "known" if licence else "unknown", "fetched")


# ---------------------------------------------------------------------------
# Eski veritabanı
# ---------------------------------------------------------------------------

_NEW = ("license", "license_status", "license_source", "source_url")


def _old_database(path: str) -> None:
    """Lisans sütunları eklenmeden önceki sürüm (user_version = 1)."""
    conn = init_db(path)
    for i, (source, source_id) in enumerate([("openml", "53"), ("uci", "45"), ("upload", None), ("openml", "a/b")]):
        save_dataset(conn, {"name": f"d{i}", "file_path": f"/yok/{i}", "file_hash": str(i),
                            "source": source, "source_dataset_id": source_id})
    for column in _NEW:
        conn.execute(f"ALTER TABLE datasets DROP COLUMN {column}")
    conn.execute("PRAGMA user_version = 1")
    conn.commit()
    conn.close()


def test_old_database_is_migrated_once_without_data_loss(tmp_path):
    path = str(tmp_path / "eski.db")
    _old_database(path)
    raw = sqlite3.connect(path)
    before = raw.execute("SELECT id, name, source, source_dataset_id, file_path, file_hash, created_at FROM datasets").fetchall()
    raw.close()

    conn = init_db(path)
    try:
        assert conn.execute("PRAGMA user_version").fetchone()[0] == 2
        assert [tuple(r) for r in conn.execute(
            "SELECT id, name, source, source_dataset_id, file_path, file_hash, created_at FROM datasets")] == before
        assert {tuple(r) for r in conn.execute("SELECT license, license_status, license_source FROM datasets")} \
            == {(None, "unknown", None)}
        assert [r[0] for r in conn.execute("SELECT source_url FROM datasets ORDER BY id")] == [
            "https://www.openml.org/d/53", _PAGE_URL, None, None]
        # Doldurma tekrarlanmaz
        conn.execute("UPDATE datasets SET source_url = NULL")
        conn.commit()
        conn.close()
        conn = init_db(path)
        assert conn.execute("SELECT COUNT(source_url) FROM datasets").fetchone()[0] == 0
        with pytest.raises(sqlite3.IntegrityError):
            conn.execute("UPDATE datasets SET license_status = 'belki'")
    finally:
        conn.close()


def test_schema_file_and_migration_produce_same_columns(tmp_path):
    old = str(tmp_path / "eski.db")
    _old_database(old)
    columns = []
    for path in (old, str(tmp_path / "yeni.db")):
        conn = init_db(path)
        columns.append({tuple(r)[1:5] for r in conn.execute("PRAGMA table_info(datasets)")})
        conn.close()
    assert columns[0] == columns[1]
    schema = Path(config.__file__).parents[1] / "docs" / "database" / "schema.sql"
    fresh = sqlite3.connect(":memory:")
    fresh.executescript(schema.read_text(encoding="utf-8"))
    assert set(_NEW) <= {r[1] for r in fresh.execute("PRAGMA table_info(datasets)")}
    fresh.close()
