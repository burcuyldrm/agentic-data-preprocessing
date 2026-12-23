"""
UCI sağlayıcı birim testleri.

Regresyon: search_uci artık list_available_datasets kullanmamalı
(bu fonksiyon None döndürür) ve geçersiz filtre göndermemelidir.
"""

from __future__ import annotations

import pytest
from unittest.mock import patch

from src.agents.downloader import DownloadError
from src.agents.schemas import DatasetCandidate, ResearchIntent
from src.agents.uci_provider import download_uci_dataset, enrich_uci_candidate, search_uci
from src.agents.validator import ValidationError


def _intent(task="classification", keywords=None):
    return ResearchIntent(
        task_type=task,
        keywords=keywords or ["heart", "disease"],
        topic_keywords=keywords or ["heart", "disease"],
    )


def _mock_api_response(items: list[dict]) -> dict:
    return {"status": 200, "data": items}


class TestSearchUCIFilterRegression:
    def test_does_not_use_invalid_task_filter(self):
        """
        Regresyon: filter=classification veya filter=regression
        UCI API tarafından tanınmaz — URL'de olmamalıdır.
        """
        with patch("src.agents.uci_provider.fetch_json",
                   return_value=_mock_api_response([
                       {"id": 45, "name": "Heart Disease", "description": "Classification"},
                   ])) as mock_open:
            search_uci(_intent())

        assert mock_open.called
        url = mock_open.call_args[0][0]
        assert "filter=classification" not in url
        assert "filter=regression"     not in url

    def test_uses_python_filter(self):
        """API isteğinde filter=python bulunmalıdır."""
        with patch("src.agents.uci_provider.fetch_json",
                   return_value=_mock_api_response([])) as mock_open:
            search_uci(_intent())

        url = mock_open.call_args[0][0]
        assert "filter=python" in url

    def test_uses_keyword_as_search_param(self):
        """topic_keywords değerleri arama parametresi olarak gönderilmelidir."""
        with patch("src.agents.uci_provider.fetch_json",
                   return_value=_mock_api_response([])) as mock_open:
            search_uci(_intent(keywords=["heart", "disease"]))

        # Birden fazla çağrı yapılabilir (her keyword için); herhangi birinde search param olmalı
        all_urls = [call[0][0] for call in mock_open.call_args_list]
        has_search = any("search=" in url for url in all_urls)
        assert has_search, f"Hiçbir URL'de search parametresi yok: {all_urls}"


class TestSearchUCIResults:
    def test_returns_candidates_on_success(self):
        with patch("src.agents.uci_provider.fetch_json",
                   return_value=_mock_api_response([
                       {"id": 45,  "name": "Heart Disease",    "description": "Classification"},
                       {"id": 920, "name": "Heart Failure",    "description": "Classification"},
                   ])) as mock_open:
            candidates = search_uci(_intent())

        assert len(candidates) >= 1
        names = [c.name for c in candidates]
        assert "Heart Disease" in names or "Heart Failure" in names

    def test_returns_empty_on_network_error(self):
        with patch("src.agents.uci_provider.fetch_json",
                   side_effect=Exception("Network error")) as mock_open:
            candidates = search_uci(_intent())
        assert candidates == []

    def test_returns_empty_on_api_error_status(self):
        with patch("src.agents.uci_provider.fetch_json",
                   return_value={"status": 400, "message": "Filter not recognized"}) as mock_open:
            candidates = search_uci(_intent())

        assert candidates == []

    def test_deduplicates_by_id(self):
        """Birden fazla keyword araması aynı ID'yi tekrar döndürürse tekilleştirilmeli."""
        same_item = {"id": 45, "name": "Heart Disease", "description": "Classification"}
        with patch("src.agents.uci_provider.fetch_json",
                   return_value=_mock_api_response([same_item, same_item])) as mock_open:
            candidates = search_uci(_intent(keywords=["heart"]))

        ids = [c.source_id for c in candidates]
        assert len(ids) == len(set(ids)), "Tekrarlı ID'ler temizlenmeli"

    def test_infers_classification_from_description(self):
        with patch("src.agents.uci_provider.fetch_json",
                   return_value=_mock_api_response([
                       {"id": 45, "name": "Heart Disease",
                        "description": "binary classification task"},
                   ])) as mock_open:
            candidates = search_uci(_intent())

        assert candidates[0].reported_task_type == "classification"


def _metadata(**extra) -> dict:
    return {"status": 200, "data": {
        "data_url": "https://archive.ics.uci.edu/static/public/45/data.csv",
        "num_instances": 303, "num_features": 13, "tasks": ["Classification"],
        "target_col": ["num"], "abstract": "Heart data",
        "variables": [{"name": "pid", "role": "ID"}, {"name": "age", "role": "Feature"},
                      {"name": "num", "role": "Target"}],
        **extra,
    }}


class TestUCIErrorsAndMetadata:
    def test_partial_failure_keeps_other_results(self):
        errors: list = []
        with patch("src.agents.uci_provider.fetch_json", side_effect=[
            Exception("ağ ayrıntısı"), _mock_api_response([{"id": 45, "name": "Heart Disease"}]),
        ]):
            candidates = search_uci(_intent(), errors=errors)
        assert [c.source_id for c in candidates] == ["45"]
        assert len(errors) == 1 and "ağ ayrıntısı" not in errors[0]

    def test_enrich_fills_size_target_and_leaves_license_unknown(self):
        c = DatasetCandidate(name="Heart Disease", source="uci", source_id="45")
        with patch("src.agents.uci_provider.fetch_json", return_value=_metadata()), \
             patch("src.agents.uci_provider.fetch_text", side_effect=DownloadError("sayfa yok")):
            c = enrich_uci_candidate(c)
        assert (c.row_count, c.feature_count, c.default_target) == (303, 13, "num")
        assert c.reported_task_type == "classification"
        assert c.license is None and c.license_status == "unknown"
        assert c.size_status == "known" and c.source_url == "https://archive.ics.uci.edu/dataset/45"

    def test_multiple_tasks_do_not_claim_one(self):
        c = DatasetCandidate(name="Wine", source="uci", source_id="186")
        with patch("src.agents.uci_provider.fetch_json",
                   return_value=_metadata(tasks=["Classification", "Regression"])), \
             patch("src.agents.uci_provider.fetch_text", return_value=""):
            assert enrich_uci_candidate(c).reported_task_type is None


class TestDownloadUCI:
    """
    İndirme artık ucimlrepo yerine güvenli indiriciden geçer (issue #5): paketin
    kendi HTTP katmanı allowlist, boyut sınırı ve yeniden deneme uygulamıyordu.
    """

    def _download(self, tmp_path, content: bytes, **meta):
        raw = tmp_path / "raw.csv"
        raw.write_bytes(content)
        c = DatasetCandidate(name="Heart Disease", source="uci", source_id="45")
        with patch("src.agents.uci_provider.fetch_json", return_value=_metadata(**meta)), \
             patch("src.agents.uci_provider.download_url_to_tempfile",
                   return_value=(str(raw), "x")) as mock_download:
            try:
                return download_uci_dataset(c, str(tmp_path / "store")), mock_download
            finally:
                assert not raw.exists(), "geçici dosya silinmeli"

    def test_uses_secure_downloader_and_drops_id_column(self, tmp_path):
        rows = b"".join(b"%d,%d,%d\n" % (i, 40 + i, i % 2) for i in range(20))
        (path, sha, target), mock_download = self._download(tmp_path, b"pid,age,num\n" + rows)
        assert mock_download.call_args[0][0] == "https://archive.ics.uci.edu/static/public/45/data.csv"
        with open(path) as fh:
            assert fh.readline().strip() == "age,num"
        assert target == "num" and len(sha) == 64

    def test_html_response_rejected(self, tmp_path):
        with pytest.raises(ValidationError, match="HTML"):
            self._download(tmp_path, b"<!DOCTYPE html><html></html>")

    def test_missing_data_url_rejected(self):
        c = DatasetCandidate(name="X", source="uci", source_id="1")
        with patch("src.agents.uci_provider.fetch_json", return_value=_metadata(data_url=None)):
            with pytest.raises(DownloadError, match="CSV"):
                download_uci_dataset(c, "unused")
