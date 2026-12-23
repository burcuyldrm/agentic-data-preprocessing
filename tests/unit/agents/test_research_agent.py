"""
ResearchAgent birim testleri.

Tüm ağ ve DB çağrıları mock.patch ile devre dışı bırakılır;
yalnızca agent iş akışı ve hata yönetimi test edilir.
"""

from __future__ import annotations

import json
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
    def test_returns_no_suitable_when_catalogs_return_nothing(self):
        """Kataloglar yanıt verdi ama aday yok → no_suitable_dataset (sağlayıcı hatası değil)."""
        agent = ResearchAgent()
        with patch("src.agents.research_agent.search_openml", return_value=[]):
            with patch("src.agents.research_agent.search_uci", return_value=[]):
                result = agent.research(query="nonexistent dataset xyz")
        assert result.status == "no_suitable_dataset"
        assert result.dataset_id is None
        assert result.error is not None

    def test_returns_failed_when_catalogs_unavailable(self):
        """Her iki katalog da hata verirse → failed (sağlayıcı hatası, sahte başarı yok)."""
        agent = ResearchAgent()
        with patch("src.agents.research_agent.search_openml", side_effect=RuntimeError("openml down")):
            with patch("src.agents.research_agent.search_uci", side_effect=RuntimeError("uci down")):
                result = agent.research(query="heart disease")
        assert result.status == "failed"
        assert result.failure_reason == "catalog_unavailable"
        assert len(result.source_errors) == 2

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


# ---------------------------------------------------------------------------
# Regresyon testleri — gerçek testte tespit edilen hatalar
# ---------------------------------------------------------------------------

class TestSemanticValidation:
    """İndirilen veri setinin konuyla ilgisini kontrol eden doğrulama."""

    def test_irrelevant_dataset_rejected_and_next_tried(self, tmp_path):
        """
        Regresyon: konuyla alakasız veri seti (sütunlarında konu kelimeleri yok)
        başarılı araştırma sonucu olarak kaydedilmemelidir.
        """
        db_path = str(tmp_path / "test.db")

        # Kalp hastalığı sorgusu ama algorithm sütunları olan veri seti
        irrelevant_csv = "algorithm,solver,score\n" + "\n".join(
            f"a{i},b{i},{i}" for i in range(50)
        )
        relevant_csv = "age,sex,chest_pain,diagnosis\n" + "\n".join(
            f"{i},{i%2},{i%3},{i%2}" for i in range(50)
        )

        with tempfile.NamedTemporaryFile(delete=False, suffix=".csv", mode="w") as f1:
            f1.write(irrelevant_csv)
            irrelevant_path = f1.name

        with tempfile.NamedTemporaryFile(delete=False, suffix=".csv", mode="w") as f2:
            f2.write(relevant_csv)
            relevant_path = f2.name

        import hashlib
        with open(relevant_path, "rb") as fh:
            good_hash = hashlib.sha256(fh.read()).hexdigest()
        with open(irrelevant_path, "rb") as fh:
            bad_hash = hashlib.sha256(fh.read()).hexdigest()

        c_bad  = _make_candidate("CPMP-2015-classification", source_id="41701")
        c_good = _make_candidate("heart-disease", source_id="40536")

        agent = ResearchAgent(storage_dir=str(tmp_path))

        def mock_download(candidate, storage_dir):
            if candidate.source_id == "41701":
                return irrelevant_path, bad_hash, "algorithm"
            return relevant_path, good_hash, "diagnosis"

        with patch("src.agents.research_agent.search_openml", return_value=[c_bad, c_good]):
            with patch("src.agents.research_agent.search_uci", return_value=[]):
                with patch("src.agents.research_agent.rank_candidates", return_value=[c_bad, c_good]):
                    with patch("src.agents.research_agent.download_openml_dataset",
                               side_effect=mock_download):
                        result = agent.research(
                            query="heart disease classification dataset",
                            db_path=db_path,
                        )

        assert result.status == "success"
        assert result.dataset_name == "heart-disease", (
            "Anlamsal doğrulamadan geçemeyen CPMP atlanmalı; heart-disease seçilmeli."
        )
        any_rejection = any("Anlamsal doğrulama başarısız" in e for e in result.events)
        assert any_rejection, "CPMP'nin anlamsal reddedilmesi event günlüğünde görünmeli."
        os.unlink(irrelevant_path)
        os.unlink(relevant_path)

    def test_relevant_dataset_accepted(self, tmp_path):
        """Konu anahtar kelimeleri sütun isimlerinde bulunan veri seti kabul edilir."""
        db_path  = str(tmp_path / "test.db")
        csv_rows = "age,chest_pain,heart_rate,diagnosis\n" + "\n".join(
            f"{i},{i%3},{60+i},{i%2}" for i in range(50)
        )
        tmp_csv = _write_tmp_csv(csv_rows)

        import hashlib
        with open(tmp_csv, "rb") as fh:
            real_hash = hashlib.sha256(fh.read()).hexdigest()

        agent = ResearchAgent(storage_dir=str(tmp_path))
        c = _make_candidate("Heart-Disease-Cleveland")

        with patch("src.agents.research_agent.search_openml", return_value=[c]):
            with patch("src.agents.research_agent.search_uci", return_value=[]):
                with patch("src.agents.research_agent.download_openml_dataset",
                           return_value=(tmp_csv, real_hash, "diagnosis")):
                    result = agent.research(
                        query="heart disease classification",
                        db_path=db_path,
                    )

        assert result.status == "success"
        assert result.suggested_target == "diagnosis"
        os.unlink(tmp_csv)

    def test_no_suitable_dataset_returns_failed(self, tmp_path):
        """
        Regresyon: Tüm adaylar anlamsal doğrulamadan geçemezse status=failed döner.
        """
        irrelevant_csv = "algorithm,solver\n" + "\n".join(f"a{i},{i}" for i in range(50))
        with tempfile.NamedTemporaryFile(delete=False, suffix=".csv", mode="w") as f:
            f.write(irrelevant_csv)
            irr_path = f.name

        import hashlib
        with open(irr_path, "rb") as fh:
            irr_hash = hashlib.sha256(fh.read()).hexdigest()

        agent = ResearchAgent(storage_dir=str(tmp_path))
        candidates = [
            _make_candidate("CPMP-classification", source_id="1"),
            _make_candidate("CPMP-regression",     source_id="2"),
        ]

        with patch("src.agents.research_agent.search_openml", return_value=candidates):
            with patch("src.agents.research_agent.search_uci", return_value=[]):
                with patch("src.agents.research_agent.rank_candidates", return_value=candidates):
                    with patch("src.agents.research_agent.download_openml_dataset",
                               return_value=(irr_path, irr_hash, "algorithm")):
                        result = agent.research(
                            query="heart disease classification",
                            db_path=str(tmp_path / "test.db"),
                        )

        # Alakasız adaylar doğrulamadan geçemez → no_suitable_dataset; kayıt yapılmaz.
        assert result.status == "no_suitable_dataset"
        assert result.dataset_id is None
        assert any(r["stage"] == "semantic" for r in result.rejected_candidates)
        os.unlink(irr_path)


class TestLLMReranking:
    """LLM ikinci aşama sıralama testleri."""

    def test_stub_llm_skips_reranking(self):
        """StubLLMClient evaluate_candidates döndürmez; deterministik sıra korunur."""
        agent      = ResearchAgent()
        candidates = [
            _make_candidate("heart-disease", source_id="1"),
            _make_candidate("diabetes",      source_id="2"),
        ]
        from src.agents.schemas import ResearchIntent
        intent = ResearchIntent(task_type="classification", keywords=["heart"])
        events: list = []
        result = agent._llm_rerank_candidates(candidates, intent, events)
        # Sıra değişmemeli
        assert result[0].source_id == "1"
        assert any("atlandı" in e.lower() for e in events)

    def test_hallucinated_candidate_id_ignored(self):
        """LLM hayali aday ID üretirse uyarı verilir, gerçek adaylar korunur."""
        from unittest.mock import patch as _patch
        from src.agents.schemas import ResearchIntent

        agent = ResearchAgent()
        c1    = _make_candidate("heart-disease", source_id="1")
        c2    = _make_candidate("diabetes",      source_id="2")
        intent = ResearchIntent(task_type="classification", keywords=["heart"])

        fake_response = json.dumps({
            "evaluations": [
                {"candidate_id": "openml_FAKE999", "relevance_score": 1.0, "recommended": True},
                {"candidate_id": "openml_1",       "relevance_score": 0.8, "recommended": False},
            ]
        })

        with _patch.object(agent.llm, "evaluate_candidates", return_value=fake_response):
            events = []
            result = agent._llm_rerank_candidates([c1, c2], intent, events)

        assert any("hayali" in e.lower() for e in events), "Hayali ID uyarısı bekleniyor"
        real_ids = {c.source_id for c in result}
        assert "1" in real_ids and "2" in real_ids, "Gerçek adaylar korunmalı"
        assert "FAKE999" not in real_ids

    def test_budget_exhausted_falls_back_to_deterministic(self):
        """Bütçe tükenince LLM sıralaması atlanır, orijinal sıra döner."""
        from src.agents.schemas import ResearchIntent

        agent  = ResearchAgent()
        intent = ResearchIntent(task_type="classification", keywords=["heart"])
        c1     = _make_candidate("heart-disease", source_id="1")
        c2     = _make_candidate("diabetes",      source_id="2")

        # Bütçeyi tüket
        agent.llm.begin_session(0)

        events = []
        result = agent._llm_rerank_candidates([c1, c2], intent, events)
        assert result[0].source_id == "1"  # Sıra değişmedi


class TestStorageDirSafety:
    def test_path_traversal_rejected(self):
        """'..' içeren storage_dir ValueError fırlatır."""
        with pytest.raises(ValueError, match="güvenli değil"):
            ResearchAgent(storage_dir="../../../etc/evil")

    def test_valid_relative_path_accepted(self):
        agent = ResearchAgent(storage_dir="data/research")
        assert agent.storage_dir == "data/research"

    def test_absolute_path_accepted(self, tmp_path):
        agent = ResearchAgent(storage_dir=str(tmp_path))
        assert agent.storage_dir == str(tmp_path)


class TestUCIFixRegression:
    def test_search_uci_does_not_use_invalid_filter(self):
        """
        Regresyon: search_uci artık list_available_datasets'e classification/regression
        filtresi göndermemeli; bunun yerine doğrudan HTTP API çağrısı kullanır.
        """
        from src.agents.schemas import ResearchIntent
        from unittest.mock import patch as _patch

        intent = ResearchIntent(task_type="classification", keywords=["heart"])

        with _patch("src.agents.uci_provider.urllib.request.urlopen") as mock_open:
            import io, json as _json
            mock_resp = MagicMock()
            mock_resp.__enter__ = lambda s: s
            mock_resp.__exit__ = MagicMock(return_value=False)
            mock_resp.read = MagicMock(return_value=_json.dumps({
                "status": 200,
                "data": [{"id": 45, "name": "Heart Disease", "description": "Classification task"}],
            }).encode())
            mock_open.return_value = mock_resp

            # JSON load üzerinden mock
            with _patch("src.agents.uci_provider.json.load", return_value={
                "status": 200,
                "data": [{"id": 45, "name": "Heart Disease", "description": "Classification task"}],
            }):
                from src.agents.uci_provider import search_uci
                candidates = search_uci(intent)

        # Çağrı URL'inde "classification" veya "regression" filter parametresi olmamalı
        call_url = mock_open.call_args[0][0].full_url if hasattr(mock_open.call_args[0][0], "full_url") else str(mock_open.call_args)
        assert "filter=classification" not in call_url
        assert "filter=regression" not in call_url


# ---------------------------------------------------------------------------
# Manuel aday seçimi doğrulamayı atlamaz; araştırma olayları ve yapılandırılmış çıktı
# ---------------------------------------------------------------------------

class TestManualRegistrationAndEvents:
    def _csv(self, tmp_path, rows: int, target_values) -> tuple[str, str]:
        import hashlib
        df = pd.DataFrame({
            "age": range(rows), "chol": [200 + i % 7 for i in range(rows)],
            "target": [target_values[i % len(target_values)] for i in range(rows)],
        })
        path = tmp_path / "cand.csv"
        df.to_csv(path, index=False)
        return str(path), hashlib.sha256(path.read_bytes()).hexdigest()

    def test_manual_selection_still_validates_task_type(self, tmp_path):
        path, digest = self._csv(tmp_path, 40, ["only"])  # tek sınıflı hedef
        agent = ResearchAgent(llm_client=StubLLMClient(), storage_dir=str(tmp_path))
        intent = ResearchIntent(task_type="classification", keywords=["heart"],
                                topic_keywords=["heart"]).model_dump()
        with patch("src.agents.research_agent.download_openml_dataset",
                   return_value=(path, digest, "target")):
            result = agent.register_candidate("openml", "53", str(tmp_path / "t.db"), intent=intent)
        assert result.status == "failed"
        assert result.dataset_id is None
        assert result.rejected_candidates[0]["stage"] == "target_task"

    def test_manual_selection_rejects_invalid_source(self, tmp_path):
        agent = ResearchAgent(llm_client=StubLLMClient(), storage_dir=str(tmp_path))
        assert agent.register_candidate("kaggle", "x").status == "failed"
        assert agent.register_candidate("openml", "../etc").status == "failed"

    def test_manual_selection_registers_valid_dataset(self, tmp_path):
        path, digest = self._csv(tmp_path, 40, ["yes", "no"])
        agent = ResearchAgent(llm_client=StubLLMClient(), storage_dir=str(tmp_path))
        with patch("src.agents.research_agent.download_openml_dataset",
                   return_value=(path, digest, "target")):
            result = agent.register_candidate("openml", "53", str(tmp_path / "t.db"), name="heart-x")
        assert result.status == "success"
        assert result.dataset_id is not None
        assert result.row_count == 40
        assert result.validation["structure"] == "ok"

    def test_research_emits_structured_events_and_no_false_success(self):
        emitted = []
        agent = ResearchAgent(llm_client=StubLLMClient(),
                              emit=lambda a, t, m, p=None: emitted.append(t))
        with patch("src.agents.research_agent.search_openml", return_value=[]), \
             patch("src.agents.research_agent.search_uci", return_value=[]):
            result = agent.research("Zorblax-927 sınıflandırma veri seti")
        assert result.status == "no_suitable_dataset"
        assert result.original_query == "Zorblax-927 sınıflandırma veri seti"
        assert result.duration_seconds is not None
        assert "research_started" in emitted
        assert "research_intent_extracted" in emitted
