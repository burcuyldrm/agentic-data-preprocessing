"""
UCI sağlayıcı birim testleri.

Regresyon: search_uci artık list_available_datasets kullanmamalı
(bu fonksiyon None döndürür) ve geçersiz filtre göndermemelidir.
"""

from __future__ import annotations

import json
import pytest
from unittest.mock import MagicMock, patch

from src.agents.schemas import ResearchIntent
from src.agents.uci_provider import search_uci, download_uci_dataset, _UCI_API_LIST_URL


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
        with patch("src.agents.uci_provider.urllib.request.urlopen") as mock_open, \
             patch("src.agents.uci_provider.json.load",
                   return_value=_mock_api_response([
                       {"id": 45, "name": "Heart Disease", "description": "Classification"},
                   ])):
            mock_ctx = MagicMock()
            mock_ctx.__enter__ = lambda s: s
            mock_ctx.__exit__ = MagicMock(return_value=False)
            mock_open.return_value = mock_ctx

            search_uci(_intent())

        assert mock_open.called
        req = mock_open.call_args[0][0]
        url = req.full_url
        assert "filter=classification" not in url
        assert "filter=regression"     not in url

    def test_uses_python_filter(self):
        """API isteğinde filter=python bulunmalıdır."""
        with patch("src.agents.uci_provider.urllib.request.urlopen") as mock_open, \
             patch("src.agents.uci_provider.json.load",
                   return_value=_mock_api_response([])):
            mock_ctx = MagicMock()
            mock_ctx.__enter__ = lambda s: s
            mock_ctx.__exit__ = MagicMock(return_value=False)
            mock_open.return_value = mock_ctx

            search_uci(_intent())

        req = mock_open.call_args[0][0]
        url = req.full_url
        assert "filter=python" in url

    def test_uses_keyword_as_search_param(self):
        """topic_keywords değerleri arama parametresi olarak gönderilmelidir."""
        with patch("src.agents.uci_provider.urllib.request.urlopen") as mock_open, \
             patch("src.agents.uci_provider.json.load",
                   return_value=_mock_api_response([])):
            mock_ctx = MagicMock()
            mock_ctx.__enter__ = lambda s: s
            mock_ctx.__exit__ = MagicMock(return_value=False)
            mock_open.return_value = mock_ctx

            search_uci(_intent(keywords=["heart", "disease"]))

        # Birden fazla çağrı yapılabilir (her keyword için); herhangi birinde search param olmalı
        all_urls = [call[0][0].full_url for call in mock_open.call_args_list]
        has_search = any("search=" in url for url in all_urls)
        assert has_search, f"Hiçbir URL'de search parametresi yok: {all_urls}"


class TestSearchUCIResults:
    def test_returns_candidates_on_success(self):
        with patch("src.agents.uci_provider.urllib.request.urlopen") as mock_open, \
             patch("src.agents.uci_provider.json.load",
                   return_value=_mock_api_response([
                       {"id": 45,  "name": "Heart Disease",    "description": "Classification"},
                       {"id": 920, "name": "Heart Failure",    "description": "Classification"},
                   ])):
            mock_ctx = MagicMock()
            mock_ctx.__enter__ = lambda s: s
            mock_ctx.__exit__ = MagicMock(return_value=False)
            mock_open.return_value = mock_ctx

            candidates = search_uci(_intent())

        assert len(candidates) >= 1
        names = [c.name for c in candidates]
        assert "Heart Disease" in names or "Heart Failure" in names

    def test_returns_empty_on_network_error(self):
        with patch("src.agents.uci_provider.urllib.request.urlopen",
                   side_effect=Exception("Network error")):
            candidates = search_uci(_intent())
        assert candidates == []

    def test_returns_empty_on_api_error_status(self):
        with patch("src.agents.uci_provider.urllib.request.urlopen") as mock_open, \
             patch("src.agents.uci_provider.json.load",
                   return_value={"status": 400, "message": "Filter not recognized"}):
            mock_ctx = MagicMock()
            mock_ctx.__enter__ = lambda s: s
            mock_ctx.__exit__ = MagicMock(return_value=False)
            mock_open.return_value = mock_ctx

            candidates = search_uci(_intent())

        assert candidates == []

    def test_deduplicates_by_id(self):
        """Birden fazla keyword araması aynı ID'yi tekrar döndürürse tekilleştirilmeli."""
        same_item = {"id": 45, "name": "Heart Disease", "description": "Classification"}
        with patch("src.agents.uci_provider.urllib.request.urlopen") as mock_open, \
             patch("src.agents.uci_provider.json.load",
                   return_value=_mock_api_response([same_item, same_item])):
            mock_ctx = MagicMock()
            mock_ctx.__enter__ = lambda s: s
            mock_ctx.__exit__ = MagicMock(return_value=False)
            mock_open.return_value = mock_ctx

            candidates = search_uci(_intent(keywords=["heart"]))

        ids = [c.source_id for c in candidates]
        assert len(ids) == len(set(ids)), "Tekrarlı ID'ler temizlenmeli"

    def test_infers_classification_from_description(self):
        with patch("src.agents.uci_provider.urllib.request.urlopen") as mock_open, \
             patch("src.agents.uci_provider.json.load",
                   return_value=_mock_api_response([
                       {"id": 45, "name": "Heart Disease",
                        "description": "binary classification task"},
                   ])):
            mock_ctx = MagicMock()
            mock_ctx.__enter__ = lambda s: s
            mock_ctx.__exit__ = MagicMock(return_value=False)
            mock_open.return_value = mock_ctx

            candidates = search_uci(_intent())

        assert candidates[0].reported_task_type == "classification"


class TestDownloadUCIRegression:
    def test_uses_fetch_ucirepo_not_fetch_dataset(self):
        """
        Regresyon: fetch_dataset ucimlrepo'da mevcut değildir.
        fetch_ucirepo kullanılmalıdır.
        """
        import pandas as pd
        from src.agents.schemas import DatasetCandidate

        c = DatasetCandidate(name="Heart Disease", source="uci", source_id="45")

        mock_data = MagicMock()
        mock_data.features = pd.DataFrame({"age": [1, 2], "sex": [0, 1]})
        mock_data.targets  = pd.DataFrame({"num": [0, 1]})

        mock_dataset = MagicMock()
        mock_dataset.data = mock_data

        # fetch_ucirepo fonksiyon içinde import edildiğinden ucimlrepo modülünde patch yap
        with patch("ucimlrepo.fetch_ucirepo",
                   return_value=mock_dataset) as mock_fetch:
            import tempfile, os
            with tempfile.TemporaryDirectory() as tmpdir:
                path, sha, target = download_uci_dataset(c, tmpdir)

        mock_fetch.assert_called_once_with(id=45)
        assert target == "num"
