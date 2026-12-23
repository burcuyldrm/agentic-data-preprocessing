"""
Analysis Agent, Evaluation Agent, genişletilmiş profil ve bellek benzerliği
birim testleri (deterministik; ağ ve LLM yok).
"""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from src.agents.analysis_agent import AnalysisAgent, AnalysisError
from src.agents.evaluation_agent import EvaluationAgent, is_better
from src.experience_memory.retrieval import compute_fingerprint, similarity
from src.profiling.extended import build_extended_profile, summarize_for_llm


def _df(n: int = 120, seed: int = 0) -> pd.DataFrame:
    rng = np.random.default_rng(seed)
    df = pd.DataFrame({
        "row_id": np.arange(n),                       # kimlik sütunu
        "const": 1,                                   # sabit sütun
        "x1": rng.normal(size=n),
        "x2": rng.exponential(size=n) * 10,           # çarpık
        "city": rng.choice(["a", "b", "c"], size=n),
        "price": rng.normal(100, 20, size=n),
        "label": rng.choice(["yes", "no"], size=n, p=[0.8, 0.2]),
    })
    df.loc[:9, "x1"] = np.nan
    return df


class TestResolveTaskType:
    def test_missing_target_raises(self):
        with pytest.raises(AnalysisError, match="yok"):
            AnalysisAgent().resolve_task_type(_df(), "nope", None)

    def test_regression_on_text_target_rejected(self):
        with pytest.raises(AnalysisError, match="sayısal değil"):
            AnalysisAgent().resolve_task_type(_df(), "label", "regression")

    def test_classification_on_continuous_target_rejected(self):
        with pytest.raises(AnalysisError, match="benzersiz"):
            AnalysisAgent().resolve_task_type(_df(), "price", "classification")

    def test_detects_when_not_requested(self):
        task, source = AnalysisAgent().resolve_task_type(_df(), "label", None)
        assert (task, source) == ("classification", "detected")


class TestPrepare:
    def test_profile_uses_train_split_and_drops_useless_columns(self):
        prepared = AnalysisAgent().prepare(_df(), "label", None, random_seed=1)
        dropped = {d["column"] if isinstance(d, dict) else d for d in prepared.dropped_columns}
        assert {"row_id", "const"} <= dropped
        assert "x1" in prepared.numeric_cols and "city" in prepared.categorical_cols
        assert len(prepared.X_train) + len(prepared.X_test) == 120
        assert prepared.extended_profile["rows"] == len(prepared.X_train)
        # LLM özeti ham veri içermez
        summary = prepared.llm_summary
        assert "preview" not in summary
        assert "rows" in str(summary)

    def test_effective_signature_ignores_inert_parameters(self):
        df = pd.DataFrame({
            "c1": list("abcabcabca") * 6, "c2": list("xyxyxyxyxy") * 6,
            "y": ["p", "q"] * 30,
        })
        agent = AnalysisAgent()
        prepared = agent.prepare(df, "y", "classification", random_seed=0)
        base = {"imputation_numeric": "mean", "imputation_categorical": "most_frequent",
                "scaling_method": "standard", "encoding_method": "onehot",
                "outlier_handling": "none", "feature_selection": "none"}
        variant = dict(base, imputation_numeric="median", scaling_method="minmax")
        assert agent.effective_signature(base, prepared) == agent.effective_signature(variant, prepared)


class TestExtendedProfile:
    def test_profile_fields(self):
        df = _df()
        prof = build_extended_profile(df, "label", "classification")
        assert prof["rows"] == 120
        assert "const" in prof["constant_columns"]
        assert "row_id" in prof["identifier_columns"]
        assert prof["missing"]["total_missing_cells"] == 10
        assert prof["target"]["class_count"] == 2
        # minority/majority oranı: 0.8/0.2 dağılımda belirgin dengesizlik
        assert prof["target"]["imbalance_ratio"] < 0.5
        assert len(prof["preview"]["rows"]) <= 10
        summary = summarize_for_llm(prof, [])
        assert "preview" not in summary and "distributions" not in summary


class TestEvaluationAgent:
    def test_is_better_direction(self):
        assert is_better(0.8, 0.7, "classification")
        assert not is_better(12.0, 10.0, "regression")
        assert is_better(9.0, 10.0, "regression")

    def test_assess_reports_non_improvement(self):
        ev = EvaluationAgent()
        strategy = {"imputation_numeric": "mean", "imputation_categorical": "most_frequent",
                    "scaling_method": "standard", "encoding_method": "onehot",
                    "outlier_handling": "none", "feature_selection": "none"}
        fb = ev.assess(
            task_type="classification", attempt_number=2,
            strategy=dict(strategy, scaling_method="robust"),
            cv_result={"cv_primary_score": 0.60, "cv_primary_std": 0.2,
                       "cv_secondary_score": 0.58, "n_splits": 5},
            previous_best_score=0.70, previous_best_strategy=strategy, status="success",
        )
        assert fb["improved"] is False
        assert fb["delta_vs_best"] < 0
        assert "scaling_method" in fb["changed_parameters"]
        assert fb["recommendation"]

    def test_history_for_llm_has_no_test_metrics(self):
        from src.orchestration.models import AttemptRecord
        rec = AttemptRecord(attempt_number=1, strategy_id=1, strategy={"scaling_method": "standard"},
                            primary_metric="macro_f1", duration_seconds=0.1,
                            cv_primary_score=0.7, cv_secondary_score=0.6, status="success")
        hist = EvaluationAgent.history_for_llm([rec])
        text = str(hist).lower()
        assert "test" not in text


class TestMemorySimilarity:
    def test_identical_fingerprints_score_one(self):
        prof = build_extended_profile(_df(seed=1), "label", "classification")
        fp = compute_fingerprint(prof)
        score, contributions = similarity(fp, fp)
        assert score == pytest.approx(1.0, abs=1e-6)
        assert set(contributions) == set(fp)

    def test_different_shapes_score_lower(self):
        a = compute_fingerprint(build_extended_profile(_df(seed=1), "label", "classification"))
        rng = np.random.default_rng(5)
        big = pd.DataFrame({f"c{i}": rng.normal(size=5000) for i in range(40)})
        big["label"] = rng.choice(["a", "b", "c", "d"], size=5000, p=[0.7, 0.1, 0.1, 0.1])
        b = compute_fingerprint(build_extended_profile(big, "label", "classification"))
        score, _ = similarity(a, b)
        assert score < 0.8
