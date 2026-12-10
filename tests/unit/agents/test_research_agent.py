"""
ResearchAgent birim testleri.

Tüm ağ ve DB çağrıları mock.patch ile devre dışı bırakılır;
yalnızca agent iş akışı ve hata yönetimi test edilir.
"""

from __future__ import annotations

import os
import tempfile
import pandas as pd
import pytest
from unittest.mock import MagicMock, patch

from src.agents.research_agent import ResearchAgent
from src.agents.schemas import DatasetCandidate, ResearchIntent, ResearchResult
from src.llm_client import StubLLMClient


# ---------------------------------------------------------------------------
# Test yardımcıları
# ---------------------------------------------------------------------------

def _make_candidate(name="heart-disease", source="openml", source_id="40536", rows=303):
    return DatasetCandidate(name=name, source=source, source_id=source_id, row_count=rows)


def _write_tmp_csv(content: str = "a,b,c\n1,2,3\n4,5,6\n") -> str:
    with tempfile.NamedTemporaryFile(
        delete=False, suffix=".csv", mode="w", encoding="utf-8"
    ) as f:
        f.write(content)
        return f.name


# ---------------------------------------------------------------------------
# Testler
# ---------------------------------------------------------------------------

class TestResearchAgentInit:
    def test_default_uses_stub_in_tests(self):
        agent = ResearchAgent()
        assert isinstance(agent.llm, StubLLMClient)

    def test_custom_llm_client(self):
        custom = StubLLMClient()
        agent  = ResearchAgent(llm_client=custom)
        assert agent.llm is custom


class TestResearchAgentIntentExtraction:
    def test_stub_extracts_classification_intent(self):
        agent  = ResearchAgent()
        intent = agent.llm.extract_research_intent(
            "Find a suitable tabular dataset for heart disease classification"
        )
        assert intent is not None
        assert intent["task_type"] == "classification"
        assert "heart" in intent["keywords"]

    def test_stub_extracts_regression_intent(self):
        agent  = ResearchAgent()
        intent = agent.llm.extract_research_intent(
            "Find a suitable tabular dataset for predicting house prices"
        )
        assert intent is not None
        assert intent["task_type"] == "regression"
        assert "house" in intent["keywords"] or "prices" in intent["keywords"]


class TestResearchAgentNoResults:
    def test_returns_failed_when_no_candidates(self):
        agent = ResearchAgent()
        with patch("src.agents.research_agent.search_openml", return_value=[]):
            with patch("src.agents.research_agent.search_uci", return_value=[]):
                result = agent.research(query="nonexistent dataset xyz")
        assert result.status == "failed"
        assert result.error is not None

    def test_failed_when_all_downloads_fail(self):
        candidates = [_make_candidate()]
        agent = ResearchAgent()
        with patch("src.agents.research_agent.search_openml", return_value=candidates):
            with patch("src.agents.research_agent.search_uci", return_value=[]):
                with patch(
                    "src.agents.research_agent.download_openml_dataset",
                    side_effect=RuntimeError("network error"),
                ):
                    result = agent.research(query="heart disease classification")
        assert result.status == "failed"


class TestResearchAgentSuccessfulRun:
    def test_success_without_db(self, tmp_path):
        """DB yolu verilmezse 'partial' durum döner."""
        csv_rows = "col1,col2,target\n" + "\n".join(f"{i},{i*2},{i%2}" for i in range(50))
        tmp_csv  = _write_tmp_csv(csv_rows)

        candidates = [_make_candidate(rows=50)]
        agent = ResearchAgent(storage_dir=str(tmp_path))

        with patch("src.agents.research_agent.search_openml", return_value=candidates):
            with patch("src.agents.research_agent.search_uci", return_value=[]):
                with patch(
                    "src.agents.research_agent.download_openml_dataset",
                    return_value=(tmp_csv, "abc123" * 10 + "ab12", "target"),
                ):
                    result = agent.research(query="heart disease classification", db_path=None)

        assert result.status == "partial"
        assert result.row_count == 50
        os.unlink(tmp_csv)

    def test_success_with_db(self, tmp_path):
        """DB yolu verilince 'success' ve dataset_id döner."""
        csv_rows = "col1,col2,target\n" + "\n".join(f"{i},{i*2},{i%2}" for i in range(50))
        tmp_csv  = _write_tmp_csv(csv_rows)
        db_path  = str(tmp_path / "test.db")

        import hashlib
        with open(tmp_csv, "rb") as f:
            real_hash = hashlib.sha256(f.read()).hexdigest()

        candidates = [_make_candidate(rows=50)]
        agent = ResearchAgent(storage_dir=str(tmp_path))

        with patch("src.agents.research_agent.search_openml", return_value=candidates):
            with patch("src.agents.research_agent.search_uci", return_value=[]):
                with patch(
                    "src.agents.research_agent.download_openml_dataset",
                    return_value=(tmp_csv, real_hash, "target"),
                ):
                    result = agent.research(
                        query="heart disease classification",
                        db_path=db_path,
                    )

        assert result.status == "success"
        assert result.dataset_id is not None
        assert result.row_count == 50
        os.unlink(tmp_csv)


class TestResearchAgentEventLog:
    def test_events_populated(self):
        agent = ResearchAgent()
        with patch("src.agents.research_agent.search_openml", return_value=[]):
            with patch("src.agents.research_agent.search_uci", return_value=[]):
                result = agent.research(query="test query abc123")
        assert len(result.events) >= 2
        assert any("Niyet" in e for e in result.events)


class TestResearchAgentFallbackToNextCandidate:
    def test_falls_through_to_second_candidate(self, tmp_path):
        """İlk aday başarısız olunca ikincisine geçer."""
        csv_rows = "a,b,c\n" + "\n".join(f"{i},{i},{i}" for i in range(50))
        tmp_csv  = _write_tmp_csv(csv_rows)

        import hashlib
        with open(tmp_csv, "rb") as f:
            real_hash = hashlib.sha256(f.read()).hexdigest()

        c1 = _make_candidate("bad-dataset",  source_id="1")
        c2 = _make_candidate("good-dataset", source_id="2")
        agent = ResearchAgent(storage_dir=str(tmp_path))

        call_count = {"n": 0}

        def mock_download(candidate, storage_dir):
            call_count["n"] += 1
            if candidate.source_id == "1":
                raise RuntimeError("Simulated failure")
            return tmp_csv, real_hash, None

        # Bypass ranker so c1 is always first (sıralama bu testte önemsiz).
        with patch("src.agents.research_agent.search_openml", return_value=[c1, c2]):
            with patch("src.agents.research_agent.search_uci", return_value=[]):
                with patch("src.agents.research_agent.rank_candidates", return_value=[c1, c2]):
                    with patch(
                        "src.agents.research_agent.download_openml_dataset",
                        side_effect=mock_download,
                    ):
                        result = agent.research(
                            query="classification dataset",
                            db_path=str(tmp_path / "test.db"),
                        )

        assert call_count["n"] == 2
        assert result.status == "success"
        os.unlink(tmp_csv)
