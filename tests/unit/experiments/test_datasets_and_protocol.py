"""EXP-01 — veri seti bildirimi, indirme doğrulaması ve protokol kilidi."""

import re

import pytest

from experiments import protocol
from experiments.download_datasets import (
    DatasetError, check_url, download, load_manifest, sha256_bytes, to_csv_bytes, verify_local,
)

SPEC = {"name": "ornek", "format": "csv", "target": "y", "download_url": "https://archive.ics.uci.edu/x.csv",
        "dropped_columns": {"kimlik": "sıra numarası"}}
RAW = b"kimlik,x,y\n1,2,3\n2,3,4\n"


def _spec():
    return {**SPEC, "raw_sha256": sha256_bytes(RAW), "csv_sha256": sha256_bytes(to_csv_bytes(RAW, SPEC))}


def test_manifest_meets_selection_criteria():
    specs = load_manifest()
    assert 6 <= len(specs) <= 10
    assert sum(s["task_type"] == "regression" for s in specs) >= 3
    assert len({s["csv_sha256"] for s in specs}) == len({s["name"] for s in specs}) == len(specs)
    for s in specs:
        check_url(s["download_url"])
        assert 300 <= s["rows"] <= 50_000 and s["target_missing"] == 0
        assert s["license"] and s["license_source"].startswith("https://")
        assert re.fullmatch(r"[0-9a-f]{64}", s["raw_sha256"]) and re.fullmatch(r"[0-9a-f]{64}", s["csv_sha256"])


def test_manifest_drops_known_leakage():
    dropped = {s["name"]: set(s["dropped_columns"]) for s in load_manifest()}
    assert {"casual", "registered"} <= dropped["bike_sharing"]
    assert {"G1", "G2"} <= dropped["student_performance"]
    assert "outcome" in dropped["colic"]


@pytest.mark.parametrize("url", ["http://archive.ics.uci.edu/a", "https://example.com/a", "file:///etc/passwd"])
def test_untrusted_url_rejected(url):
    with pytest.raises(DatasetError):
        check_url(url)


def test_download_drops_columns_and_reuses_verified_file(tmp_path):
    path = download(_spec(), tmp_path, fetcher=lambda url: RAW)
    assert path.read_text().splitlines()[0] == "x,y"
    # Doğrulanmış dosya varken ağa çıkılmaz.
    assert download(_spec(), tmp_path, fetcher=lambda url: pytest.fail("yeniden indirildi")) == path


def test_hash_mismatch_leaves_no_file(tmp_path):
    with pytest.raises(DatasetError, match="uyuşmuyor"):
        download(_spec(), tmp_path, fetcher=lambda url: RAW + b"3,4,5\n")
    assert not list(tmp_path.iterdir())


def test_modified_local_file_rejected(tmp_path):
    path = download(_spec(), tmp_path, fetcher=lambda url: RAW)
    path.write_text("x,y\n0,0\n")
    with pytest.raises(DatasetError, match="uyuşmuyor"):
        verify_local(_spec(), tmp_path)


def test_repository_protocol_matches_lock():
    assert protocol.verify_protocol() == protocol.protocol_hash()


def test_changed_protocol_detected_and_history_kept(tmp_path):
    doc, lock = tmp_path / "p.md", tmp_path / "lock.json"
    doc.write_text("bir")
    first = protocol.lock_protocol("ilk", doc, lock)
    doc.write_text("iki")
    with pytest.raises(protocol.ProtocolError):
        protocol.verify_protocol(doc, lock)
    protocol.lock_protocol("değişiklik", doc, lock)
    assert protocol.verify_protocol(doc, lock)
    assert first["sha256"] in lock.read_text()


def test_protocol_text_matches_constants():
    text = protocol.PROTOCOL_PATH.read_text(encoding="utf-8")
    assert ", ".join(map(str, protocol.SEEDS)) in text
    assert "δ = %1" in text and protocol.EQUIVALENCE_MARGIN == 0.01
    assert str(protocol.BOOTSTRAP_SEED) in text
