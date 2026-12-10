"""Araştırma ajanı Pydantic şema doğrulama testleri."""

import pytest
from pydantic import ValidationError

from src.agents.schemas import DatasetCandidate, ResearchIntent, ResearchResult


class TestResearchIntent:
    def test_valid_classification(self):
        intent = ResearchIntent(task_type="classification", keywords=["heart", "disease"])
        assert intent.task_type == "classification"
        assert intent.keywords == ["heart", "disease"]

    def test_valid_regression(self):
        intent = ResearchIntent(
            task_type="regression",
            keywords=["house", "price"],
            domain="finance",
            row_count_min=100,
            row_count_max=50000,
        )
        assert intent.row_count_min == 100

    def test_invalid_task_type(self):
        with pytest.raises(ValidationError):
            ResearchIntent(task_type="clustering", keywords=["test"])

    def test_empty_keywords_rejected(self):
        with pytest.raises(ValidationError):
            ResearchIntent(task_type="classification", keywords=[])

    def test_negative_row_count_rejected(self):
        with pytest.raises(ValidationError):
            ResearchIntent(task_type="classification", keywords=["test"], row_count_min=-1)


class TestDatasetCandidate:
    def test_valid_openml_candidate(self):
        c = DatasetCandidate(name="heart", source="openml", source_id="40536")
        assert c.source == "openml"
        assert c.score == 0.0

    def test_valid_uci_candidate(self):
        c = DatasetCandidate(
            name="Heart Disease", source="uci", source_id="45",
            row_count=303, feature_count=13,
        )
        assert c.row_count == 303

    def test_invalid_source(self):
        with pytest.raises(ValidationError):
            DatasetCandidate(name="x", source="github", source_id="1")


class TestResearchResult:
    def test_success_result(self):
        r = ResearchResult(
            status="success",
            dataset_id=5,
            dataset_name="heart",
            source="openml",
            source_dataset_id="40536",
            row_count=303,
            column_count=14,
        )
        assert r.status == "success"
        assert r.dataset_id == 5

    def test_failed_result(self):
        r = ResearchResult(status="failed", error="No results found.")
        assert r.dataset_id is None
        assert r.events == []

    def test_invalid_status(self):
        with pytest.raises(ValidationError):
            ResearchResult(status="unknown")
