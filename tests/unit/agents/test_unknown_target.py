"""M1: otonom akış hedefi bilinmeyen adayda takılmaz; hedefi bilinen adaya geçer."""

from unittest.mock import patch

import pandas as pd

from src.agents.ranker import rank_candidates
from src.agents.research_agent import ResearchAgent
from src.agents.schemas import DatasetCandidate, ResearchIntent
from src.agents.validator import store_dataframe
from src.llm_client import StubLLMClient
from src.persistence.db import init_db

_TARGETS = {"1": None, "2": "sonuc"}


def _candidate(source_id, target=None):
    return DatasetCandidate(name=f"heart {'alpha' if source_id == '1' else 'beta'}", source="openml",
                            source_id=source_id, row_count=300, feature_count=3, default_target=target,
                            reported_task_type="classification", metadata_status="fetched")


def _research(tmp_path, candidates, **kwargs):
    downloaded = []

    def download(candidate, storage_dir):
        downloaded.append(candidate.source_id)
        n = int(candidate.source_id)
        df = pd.DataFrame({"heart": range(n, n + 40), "sonuc": [i % 2 for i in range(40)],
                           "diger": [i % 2 for i in range(40)]})
        return (*store_dataframe(df, storage_dir, "openml", candidate.source_id, "x"), _TARGETS[candidate.source_id])

    agent = ResearchAgent(llm_client=StubLLMClient(), storage_dir=str(tmp_path))
    with patch("src.agents.research_agent.search_openml", return_value=candidates), \
         patch("src.agents.research_agent.search_uci", return_value=[]), \
         patch("src.agents.research_agent.download_openml_dataset", side_effect=download):
        return agent.research("heart classification", str(tmp_path / "t.db"), **kwargs), downloaded


def test_known_target_ranks_above_unknown():
    intent = ResearchIntent(task_type="classification", keywords=["heart"])
    ranked = rank_candidates([_candidate("1"), _candidate("2", "sonuc")], intent)
    assert [c.source_id for c in ranked] == ["2", "1"]


def test_autonomous_flow_tries_known_target_first(tmp_path):
    result, downloaded = _research(tmp_path, [_candidate("1"), _candidate("2", "sonuc")], require_target=True)
    assert (result.status, result.source_dataset_id, result.suggested_target) == ("success", "2", "sonuc")
    assert downloaded == ["2"]


def test_unknown_target_after_download_moves_to_next(tmp_path):
    # Metadata hedef bildiriyor ama indirilen dosyada kullanılabilir hedef yok
    result, downloaded = _research(tmp_path, [_candidate("1", "a, b"), _candidate("2", "sonuc")], require_target=True)
    assert result.source_dataset_id == "2" and downloaded == ["1", "2"]
    assert result.rejected_candidates[0]["stage"] == "target_task"


def test_no_usable_target_is_explained(tmp_path):
    result, _ = _research(tmp_path, [_candidate("1")], require_target=True)
    assert result.status == "no_suitable_dataset" and result.dataset_id is None
    assert "hedef" in result.error


def test_user_target_is_used_and_not_stored_as_shared_default(tmp_path):
    result, _ = _research(tmp_path, [_candidate("1")], require_target=True, user_target="diger")
    assert result.status == "success" and result.suggested_target == "diger"
    conn = init_db(str(tmp_path / "t.db"))
    assert conn.execute("SELECT default_target FROM datasets").fetchone()[0] is None
    conn.close()


def test_without_require_target_user_can_still_pick(tmp_path):
    result, _ = _research(tmp_path, [_candidate("1")])
    assert result.status == "success" and result.suggested_target is None
