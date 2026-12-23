"""Aday sıralama birim testleri."""

import pytest

from src.agents.ranker import (
    rank_candidates,
    _keyword_score,
    _size_score,
    _type_score,
    _topic_score,
    _target_score,
    _quality_score,
    _TOPIC_MIN_THRESHOLD,
    _TOPIC_PENALTY,
)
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


# ---------------------------------------------------------------------------
# Regresyon testleri — gerçek testte tespit edilen hatalar
# ---------------------------------------------------------------------------

class TestTopicScore:
    def test_uses_topic_keywords_when_present(self):
        from src.agents.schemas import ResearchIntent
        intent = ResearchIntent(
            task_type="classification",
            keywords=["heart", "disease", "classification"],
            topic_keywords=["heart", "disease"],
        )
        c     = _candidate("heart-disease-dataset")
        score = _topic_score(c, intent)
        assert score == 1.0, "topic_keywords ile tam eşleşme"

    def test_falls_back_to_keywords_when_no_topic_keywords(self):
        intent = _intent(keywords=["heart", "disease"])
        c      = _candidate("heart-disease-dataset")
        assert _topic_score(c, intent) == 1.0

    def test_ml_term_in_name_does_not_inflate_score(self):
        """'classification' adında geçen dataset, konu anahtar kelimelerinde yoksa 0 alır."""
        from src.agents.schemas import ResearchIntent
        intent = ResearchIntent(
            task_type="classification",
            keywords=["heart", "disease"],
            topic_keywords=["heart", "disease"],
        )
        c = _candidate("CPMP-2015-classification")
        assert _topic_score(c, intent) == 0.0

    def test_description_contributes_to_topic_score(self):
        from src.agents.schemas import ResearchIntent
        intent = ResearchIntent(
            task_type="classification",
            keywords=["heart", "disease"],
            topic_keywords=["heart", "disease"],
        )
        c = DatasetCandidate(
            name="medical-data",
            source="openml",
            source_id="1",
            description="heart failure and cardiovascular disease classification",
        )
        score = _topic_score(c, intent)
        assert score > 0.0, "açıklama konu puanına katkı sağlamalı"


class TestTargetScore:
    def test_matching_target_scores_one(self):
        from src.agents.schemas import ResearchIntent
        intent = ResearchIntent(
            task_type="classification",
            keywords=["heart"],
            expected_target_variable="diagnosis",
        )
        c = DatasetCandidate(name="x", source="openml", source_id="1", default_target="diagnosis")
        assert _target_score(c, intent) == 1.0

    def test_no_expected_target_scores_neutral(self):
        intent = _intent()
        c      = _candidate()
        assert _target_score(c, intent) == 0.5

    def test_mismatch_scores_low(self):
        from src.agents.schemas import ResearchIntent
        intent = ResearchIntent(
            task_type="classification",
            keywords=["heart"],
            expected_target_variable="diagnosis",
        )
        c = DatasetCandidate(name="x", source="openml", source_id="1", default_target="algorithm")
        assert _target_score(c, intent) < 0.5


class TestQualityScore:
    def test_full_metadata_scores_one(self):
        c = DatasetCandidate(
            name="x", source="openml", source_id="1",
            row_count=303, feature_count=14,
            description="heart disease data",
            reported_task_type="classification",
        )
        assert _quality_score(c) == 1.0

    def test_no_metadata_scores_zero(self):
        c = _candidate(rows=None, task=None)
        c = c.model_copy(update={"description": None, "feature_count": None})
        assert _quality_score(c) == 0.0


class TestRankingRegression:
    def test_irrelevant_ml_keyword_dataset_does_not_beat_domain_match(self):
        """
        Regresyon: 'CPMP-2015-classification' kalp hastalığı aramasında
        'Cardiovascular-Disease-dataset'in önüne geçmemelidir.
        """
        from src.agents.schemas import ResearchIntent
        intent = ResearchIntent(
            task_type="classification",
            keywords=["heart", "disease", "cardiovascular"],
            topic_keywords=["heart", "disease", "cardiovascular"],
        )
        cpmp   = _candidate("CPMP-2015-classification", rows=527)
        cardio = _candidate("Cardiovascular-Disease-dataset", rows=70000)
        ranked = rank_candidates([cpmp, cardio], intent)
        assert ranked[0].name == "Cardiovascular-Disease-dataset", (
            f"Kardiyovasküler veri seti ilk sırada olmalı, ama {ranked[0].name!r} seçildi"
        )

    def test_equal_scores_prevented_by_quality_difference(self):
        """
        Regresyon: Aynı anahtar kelime eşleşmesine sahip iki aday quality farkı ile ayrılmalı.
        """
        intent = _intent(keywords=["heart", "disease"])
        rich = DatasetCandidate(
            name="heart-disease-data", source="openml", source_id="1",
            row_count=303, feature_count=14,
            reported_task_type="classification", description="medical data",
        )
        poor = DatasetCandidate(
            name="heart-failure-data", source="openml", source_id="2",
        )
        ranked = rank_candidates([poor, rich], intent)
        assert ranked[0].score != ranked[1].score, "metadata farklı adaylar eşit puan almamalı"
        assert ranked[0].name == "heart-disease-data"

    def test_zero_topic_match_penalized(self):
        """
        Zorunlu konu eşiği: topic_score=0 olan aday düşük toplam puan alır.
        """
        from src.agents.schemas import ResearchIntent
        intent = ResearchIntent(
            task_type="classification",
            keywords=["heart", "disease"],
            topic_keywords=["heart", "disease"],
        )
        irrelevant = DatasetCandidate(
            name="CPMP-2015-classification", source="openml", source_id="99",
            row_count=527, feature_count=27, reported_task_type="classification",
        )
        relevant = _candidate("heart-disease-cleveland", rows=303)
        ranked = rank_candidates([irrelevant, relevant], intent)
        assert ranked[0].name == "heart-disease-cleveland"
        assert ranked[1].score < ranked[0].score * 0.6, (
            "Konuyla alakasız aday ceza ile çok düşük puan almalı"
        )

    def test_no_suitable_match_returns_low_scores(self):
        """Hiçbir aday konuyla ilgili değilse tüm skorlar düşük kalır."""
        from src.agents.schemas import ResearchIntent
        intent = ResearchIntent(
            task_type="classification",
            keywords=["heart", "disease"],
            topic_keywords=["heart", "disease"],
        )
        c1 = _candidate("iris-flowers",          rows=150)
        c2 = _candidate("CPMP-classification",   rows=527)
        c3 = _candidate("wine-quality",           rows=1000)
        ranked = rank_candidates([c1, c2, c3], intent)
        for c in ranked:
            assert c.score < 0.5, f"Alakasız aday {c.name!r} yüksek puan almamalı (puan={c.score})"
