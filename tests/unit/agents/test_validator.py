"""CSV doğrulama ve depolama testleri (FR-03)."""

from __future__ import annotations

import os

import pandas as pd
import pytest

from src.agents.schemas import DatasetCandidate
from src.agents.validator import (
    MAX_ROWS, ValidationError, compute_file_hash, find_dataset_by_hash,
    register_dataset, store_dataframe, validate_csv,
)
from src.persistence.db import init_db


def _write(tmp_path, data: bytes) -> str:
    path = tmp_path / "f.csv"
    path.write_bytes(data)
    return str(path)


def _rows(n: int) -> bytes:
    return b"a,b\n" + b"1,2\n" * n


def test_row_limit_boundary(tmp_path):
    assert len(validate_csv(_write(tmp_path, _rows(MAX_ROWS)))) == 50_000
    with pytest.raises(ValidationError, match="50000"):
        validate_csv(_write(tmp_path, _rows(MAX_ROWS + 1)))


@pytest.mark.parametrize("data, label", [
    (b"PK\x03\x04" + b"x" * 50, "ZIP/Excel"),
    (b"%PDF-1.7\n" + b"a,b\n" * 20, "PDF"),
    (b"\x89PNG\r\n\x1a\n" + b"x" * 50, "PNG"),
    (b"\x1f\x8b\x08" + b"x" * 50, "GZIP"),
    (b"a,b\n\x00\x01\x02" + b"1,2\n" * 20, "ikili"),
    (b"\n<!DOCTYPE html><html>" + b"a,b\n" * 20, "HTML"),
])
def test_non_csv_content_rejected(tmp_path, data, label):
    with pytest.raises(ValidationError, match=label):
        validate_csv(_write(tmp_path, data))


@pytest.mark.parametrize("data", [
    b"",
    b"a,b\n",
    b"a,b\n" + b"1,2\n" * 20 + b"1,2,3,4\n",          # tutarsız sütun sayısı
    b"a,b\n" + b"1,2\n" * 20 + b'"kapanmayan,2\n',    # kapanmayan tırnak
    b"a,b\n" + b"\xff\xfe\xfa,2\n" * 20,               # çözülemeyen kodlama
])
def test_corrupt_or_empty_file_rejected(tmp_path, data):
    with pytest.raises(ValidationError):
        validate_csv(_write(tmp_path, data))


def test_utf8_bom_csv_accepted(tmp_path):
    assert len(validate_csv(_write(tmp_path, b"\xef\xbb\xbf" + _rows(20)))) == 20


def test_store_is_content_addressed(tmp_path):
    first, h1 = store_dataframe(pd.DataFrame({"a": [1]}), str(tmp_path), "openml", "1", "a/b ç")
    second, h2 = store_dataframe(pd.DataFrame({"a": [2]}), str(tmp_path), "openml", "1", "a/b ç")
    assert first != second and h1 != h2
    assert compute_file_hash(first) == h1
    assert sorted(os.listdir(tmp_path)) == sorted(os.path.basename(p) for p in (first, second))


def test_duplicate_detected_by_hash(tmp_path):
    df = pd.DataFrame({"a": range(20), "b": range(20)})
    path, digest = store_dataframe(df, str(tmp_path), "openml", "1", "x")
    conn = init_db(str(tmp_path / "t.db"))
    try:
        assert find_dataset_by_hash(conn, digest) is None
        candidate = DatasetCandidate(name="x", source="openml", source_id="1")
        dataset_id = register_dataset(conn, candidate, path, digest, df)
        assert find_dataset_by_hash(conn, digest) == dataset_id
        assert register_dataset(conn, candidate, path, digest, df) == dataset_id
    finally:
        conn.close()
