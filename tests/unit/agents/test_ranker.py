"""Aday sıralama birim testleri."""

import pytest

from src.agents.ranker import rank_candidates, _keyword_score, _size_score, _type_score
from src.agents.schemas import DatasetCandidate, ResearchIntent


def _intent(task="classification", keywords=None, row_min=None, row_max=None):
    return ResearchIntent(
        task_type=task,
        keywords=keywords or ["heart", "disease"],
        row_count_min=row_min,
        row_count_max=row_max,
    )


def _candidate(name="heart-disease", source="openml", rows=None, task=None, score=0.0):
    return DatasetCandidate(
        name=name,
        source=source,
        source_id="1",
        row_count=rows,
        reported_task_type=task,
        score=score,
    )


class TestKeywordScore:
    def test_full_match(self):
        c      = _candidate("heart-disease-dataset")
        intent = _intent(keywords=["heart", "disease"])
        score  = _keyword_score(c, intent)
        assert score == 1.0

    def test_partial_match(self):
        c      = _candidate("heart-failure")
        intent = _intent(keywords=["heart", "disease"])
        score  = _keyword_score(c, intent)
        assert score == 0.5

    def test_no_match(self):
        c      = _candidate("iris-flowers")
        intent = _intent(keywords=["heart", "disease"])
        score  = _keyword_score(c, intent)
        assert score == 0.0

    def test_empty_keywords_returns_zero(self):
        c = _candidate("heart")
        # keywords cannot be empty per schema, but test the function directly
        from src.agents.ranker import _keyword_score as ks
        from src.agents.schemas import ResearchIntent
        intent = ResearchIntent(task_type="classification", keywords=["x"])
        intent = intent.model_copy(update={"keywords": []})
        assert ks(c, intent) == 0.0


class TestSizeScore:
    def test_in_range_scores_one(self):
        c      = _candidate(rows=5000)
        intent = _intent(row_min=100, row_max=100000)
        assert _size_score(c, intent) == 1.0

    def test_unknown_rows_scores_half(self):
        c = _candidate(rows=None)
        assert _size_score(c, _intent()) == 0.5

    def test_too_small_scores_less_than_one(self):
        c      = _candidate(rows=50)
        intent = _intent(row_min=1000, row_max=100000)
        assert _size_score(c, intent) < 1.0
        assert _size_score(c, intent) >= 0.0

    def test_too_large_scores_less_than_one(self):
        c      = _candidate(rows=1_000_000)
        intent = _intent(row_min=100, row_max=10000)
        assert _size_score(c, intent) < 1.0


class TestTypeScore:
    def test_matching_type_scores_one(self):
        c      = _candidate(task="classification")
        intent = _intent(task="classification")
        assert _type_score(c, intent) == 1.0

    def test_mismatching_type_scores_zero(self):
        c      = _candidate(task="regression")
        intent = _intent(task="classification")
        assert _type_score(c, intent) == 0.0

    def test_unknown_type_scores_half(self):
        c      = _candidate(task=None)
        intent = _intent(task="classification")
        assert _type_score(c, intent) == 0.5


class TestRankCandidates:
    def test_best_match_first(self):
        intent = _intent(keywords=["heart", "disease"])
        c1 = _candidate("iris-data",         rows=150)
        c2 = _candidate("heart-disease-data", rows=303)
        ranked = rank_candidates([c1, c2], intent)
        assert ranked[0].name == "heart-disease-data"

    def test_scores_assigned(self):
        intent = _intent(keywords=["heart"])
        c = _candidate("heart-data", rows=1000)
        ranked = rank_candidates([c], intent)
        assert ranked[0].score > 0.0

    def test_empty_list_returns_empty(self):
        assert rank_candidates([], _intent()) == []

    def test_original_list_not_mutated(self):
        intent = _intent(keywords=["heart"])
        c = _candidate("heart", rows=1000)
        original_score = c.score
        rank_candidates([c], intent)
        assert c.score == original_score  # original unchanged
