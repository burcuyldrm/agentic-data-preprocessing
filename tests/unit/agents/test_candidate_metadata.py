"""FR-02: aday listesinin lisans/boyut/hedef bilgisi, sınırlı metadata isteği ve kısmi sonuç."""

from __future__ import annotations

from unittest.mock import patch

import pandas as pd

from src.agents.research_agent import ResearchAgent, enrich_candidate
from src.agents.schemas import DatasetCandidate
from src.agents.validator import store_dataframe
from src.llm_client import StubLLMClient

_NAMES = ["heart alpha", "heart beta", "heart gamma", "heart delta", "heart epsilon", "heart zeta",
          "heart eta", "heart theta", "heart iota", "heart kappa", "heart lambda", "heart mu",
          "heart nu", "heart xi", "heart omicron"]


def _candidates(n: int, rows=300) -> list[DatasetCandidate]:
    return [DatasetCandidate(name=_NAMES[i], source="openml", source_id=str(i), row_count=rows,
                             feature_count=5, reported_task_type="classification") for i in range(n)]


def _enriched(c: DatasetCandidate, **extra) -> DatasetCandidate:
    return c.model_copy(update={"license": "Public", "default_target": "target",
                                "metadata_status": "fetched", **extra})


def _search(tmp_path, openml, uci=None, enrich=_enriched, **kwargs):
    uci_kw = {"side_effect": uci} if isinstance(uci, Exception) else {"return_value": uci or []}
    agent = ResearchAgent(llm_client=StubLLMClient(), storage_dir=str(tmp_path))
    with patch("src.agents.research_agent.search_openml", return_value=openml), \
         patch("src.agents.research_agent.search_uci", **uci_kw), \
         patch("src.agents.research_agent.enrich_candidate", side_effect=enrich) as mock_enrich:
        return agent.research("heart classification", search_only=True, **kwargs), mock_enrich


def test_listed_candidates_carry_required_fields_with_bounded_requests(tmp_path):
    result, enrich = _search(tmp_path, _candidates(15))
    assert result.status == "candidates_found"
    assert len(result.all_candidates) == 10 and enrich.call_count == 10
    for c in (c.model_dump() for c in result.all_candidates):
        assert c["license"] == "Public" and c["license_status"] == "known"
        assert c["default_target"] == "target" and c["target_status"] == "known"
        assert c["row_count"] == 300 and c["size_status"] == "known"
        assert c["source"] == "openml" and c["source_url"].startswith("https://www.openml.org/")


def test_rejected_candidates_are_replaced_by_next_ones(tmp_path):
    result, enrich = _search(
        tmp_path, _candidates(15),
        enrich=lambda c: _enriched(c, row_count=60_000 if int(c.source_id) < 3 else 300),
    )
    assert len(result.all_candidates) == 10 and enrich.call_count == 13
    assert sum("50000" in r["reason"] for r in result.rejected_candidates) == 3


def test_source_failure_returns_partial_results_without_raw_error(tmp_path):
    result, _ = _search(tmp_path, _candidates(5), uci=RuntimeError("10.0.0.5 gizli"))
    assert result.status == "candidates_found" and len(result.all_candidates) == 5
    assert result.source_errors == ["uci: arama başarısız oldu"]
    assert "gizli" not in result.model_dump_json()


def test_missing_metadata_is_marked_not_invented():
    c = _candidates(1)[0]
    with patch("src.agents.research_agent.enrich_openml_candidate", side_effect=RuntimeError("x")):
        c = enrich_candidate(c)
    assert c.metadata_status == "unavailable"
    assert c.license is None and c.license_status == "unknown" and c.target_status == "unknown"


def test_license_filter(tmp_path):
    def enrich(c):
        return _enriched(c, license={"0": "CC BY 4.0", "1": None}.get(c.source_id, "Public"))

    result, _ = _search(tmp_path, _candidates(5), enrich=enrich, constraints={"license": "cc by"})
    assert [c.source_id for c in result.all_candidates] == ["0"]
    result, _ = _search(tmp_path, _candidates(5), enrich=enrich, constraints={"require_license": True})
    assert "1" not in [c.source_id for c in result.all_candidates]


def test_oversized_dataset_rejected_from_catalog_metadata(tmp_path):
    result, enrich = _search(tmp_path, _candidates(3, rows=50_001))
    assert result.status == "no_suitable_dataset" and not enrich.called


def test_duplicate_download_is_reported(tmp_path):
    df = pd.DataFrame({"heart": range(40), "target": [i % 2 for i in range(40)]})
    path, digest = store_dataframe(df, str(tmp_path), "openml", "1", "heart")
    agent = ResearchAgent(llm_client=StubLLMClient(), storage_dir=str(tmp_path))
    with patch("src.agents.research_agent.download_openml_dataset", return_value=(path, digest, "target")):
        first = agent.register_candidate("openml", "1", str(tmp_path / "t.db"))
        second = agent.register_candidate("openml", "1", str(tmp_path / "t.db"))
    assert first.already_registered is False and second.already_registered is True
    assert first.dataset_id == second.dataset_id
    assert any("daha önce kaydedilmiş" in e for e in second.events)
