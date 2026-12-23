"""OpenML sağlayıcısı: katalog, metadata ve ARFF dönüşümü (ağ yok)."""

from __future__ import annotations

import hashlib
import os
from unittest.mock import patch

import pandas as pd
import pytest

import src.agents.openml_provider as provider
from src.agents.downloader import DownloadError
from src.agents.schemas import DatasetCandidate, ResearchIntent

_ARFF = b"""@RELATION t
@ATTRIBUTE rid NUMERIC
@ATTRIBUTE age NUMERIC
@ATTRIBUTE chol REAL
@ATTRIBUTE junk STRING
@ATTRIBUTE diag {yes,no}
@DATA
1,50,1.5,'a b',yes
2,60,?,c,no
"""


@pytest.fixture(autouse=True)
def _clear_cache(monkeypatch):
    monkeypatch.setattr(provider, "_catalog_cache", (0.0, []))


def _item(did, name, rows=300, features=10, classes=2, fmt="ARFF"):
    return {"did": did, "name": name, "format": fmt, "quality": [
        {"name": "NumberOfInstances", "value": str(float(rows))},
        {"name": "NumberOfFeatures", "value": str(float(features))},
        {"name": "NumberOfClasses", "value": str(float(classes))},
    ]}


def _candidate():
    return DatasetCandidate(name="heart", source="openml", source_id="7")


def _describe(**extra) -> dict:
    return {"data_set_description": {
        "format": "ARFF", "url": "http://www.openml.org/data/v1/download/7/t.arff",
        "md5_checksum": hashlib.md5(_ARFF).hexdigest(), "default_target_attribute": "diag",
        "row_id_attribute": "rid", "ignore_attribute": ["junk"], "licence": "CC BY 4.0", **extra,
    }}


def _download(tmp_path, content=_ARFF, **extra):
    src = tmp_path / "raw.arff"
    src.write_bytes(content)
    with patch.object(provider, "fetch_json", return_value=_describe(**extra)), \
         patch.object(provider, "download_url_to_tempfile", return_value=(str(src), "x")) as dl:
        result = provider.download_openml_dataset(_candidate(), str(tmp_path / "store"))
    assert not os.path.exists(src), "geçici dosya silinmeli"
    return result, dl


def test_search_filters_and_caches_catalog():
    catalog = {"data": {"dataset": [
        _item(1, "heart-a"), _item(2, "iris"), _item(3, "heart-big", rows=900),
        _item(4, "heart-sparse", fmt="Sparse_ARFF"), _item(5, "heart-reg", classes=0),
    ]}}
    intent = ResearchIntent(task_type="classification", keywords=["heart"], row_count_max=500)
    with patch.object(provider, "fetch_json", return_value=catalog) as fetch:
        found = provider.search_openml(intent)
        provider.search_openml(intent)
    assert [c.source_id for c in found] == ["1", "5"]
    assert found[0].reported_task_type == "classification" and found[1].reported_task_type == "regression"
    assert fetch.call_count == 1


def test_catalog_failure_is_reported():
    errors: list[str] = []
    with patch.object(provider, "fetch_json", side_effect=DownloadError("gizli ayrıntı")):
        assert provider.search_openml(
            ResearchIntent(task_type="classification", keywords=["heart"]), errors=errors) == []
    assert errors == ["openml: kataloğa erişilemedi"]


def test_download_converts_and_drops_id_columns(tmp_path):
    (path, digest, target), dl = _download(tmp_path)
    df = pd.read_csv(path)
    assert list(df.columns) == ["age", "chol", "diag"]
    assert df["age"].tolist() == [50, 60] and str(df["age"].dtype) == "int64"
    assert df["chol"].isna().sum() == 1
    assert target == "diag" and len(digest) == 64
    assert dl.call_args[0][0].startswith("https://")


def test_checksum_mismatch_rejected(tmp_path):
    with pytest.raises(DownloadError, match="bütünlüğü"):
        _download(tmp_path, md5_checksum="0" * 32)


def test_corrupt_arff_rejected(tmp_path):
    with pytest.raises(DownloadError, match="bozuk"):
        _download(tmp_path, content=b"<html>hata</html>", md5_checksum="")


def test_row_limit_enforced_while_reading(tmp_path, monkeypatch):
    monkeypatch.setattr(provider, "MAX_ROWS", 1)
    with pytest.raises(DownloadError, match="Satır sayısı"):
        _download(tmp_path)


def test_multi_target_does_not_pick_one(tmp_path):
    (_, _, target), _ = _download(tmp_path, default_target_attribute="age,diag")
    assert target is None


@pytest.mark.parametrize("licence, expected", [("CC BY 4.0", "CC BY 4.0"), ("", None), ("Unknown", None), (None, None)])
def test_enrich_does_not_invent_license(licence, expected):
    with patch.object(provider, "fetch_json", return_value=_describe(licence=licence)):
        c = provider.enrich_openml_candidate(_candidate())
    assert c.license == expected
    assert c.license_status == ("known" if expected else "unknown")
    assert c.default_target == "diag" and c.metadata_status == "fetched"
