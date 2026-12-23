"""
Etkisiz tekrarın önlenmesi (FR-07, deney protokolü 4. bölüm).

Bu veri setinde birebir aynı hattı üreten iki strateji tek deneme sayılmalıdır.
Testler sentetik veriyle, deney sonuçlarından bağımsız yazıldı.
"""

import numpy as np
import pandas as pd
import pytest

from src.agents.analysis_agent import AnalysisAgent
from src.core.hashing import compute_strategy_signature
from src.evaluation.metrics import build_preprocessor_from_strategy, evaluate_strategy
from src.llm_client import RuleBasedStrategyClient

_BASE = {
    "imputation_numeric": "median", "imputation_categorical": "most_frequent",
    "scaling_method": "standard", "encoding_method": "onehot",
    "outlier_handling": "none", "feature_selection": "none",
}
_AGENT = AnalysisAgent()


def _prepared(num_missing=False, cat_missing=False, categorical=True, wide=False):
    rng, n = np.random.default_rng(3), 200
    df = pd.DataFrame({f"x{i}": rng.normal(size=n) for i in range(24 if wide else 3)})
    if categorical:
        df["cat"] = rng.choice(["a", "b", "c"], size=n)
    df["y"] = np.where(df["x0"] + rng.normal(size=n) > 0, "e", "h")
    if num_missing:
        df.loc[::7, "x1"] = np.nan
    if cat_missing:
        df.loc[::9, "cat"] = np.nan
    return _AGENT.prepare(df, "y", "classification", 1)


def _same(prepared, change, base=None):
    base = {**_BASE, **(base or {})}
    return (_AGENT.effective_signature(base, prepared)
            == _AGENT.effective_signature({**base, **change}, prepared))


def _cv(prepared, change):
    strategy = {**_BASE, **change}
    result = evaluate_strategy(
        prepared.X_train, prepared.y_train,
        build_preprocessor_from_strategy(strategy, prepared.numeric_cols, prepared.categorical_cols, "classification"),
        "classification", random_seed=1, numeric_cols=prepared.numeric_cols,
    )
    return result["cv_scores_detail"]["fold_scores"], result["cv_secondary_score"]


@pytest.mark.parametrize("change,kwargs", [
    ({"imputation_numeric": "knn"}, {"cat_missing": True}),
    ({"imputation_numeric": "mean"}, {}),
    ({"imputation_categorical": "constant"}, {"num_missing": True}),
    ({"feature_selection": "selectkbest"}, {}),
    ({"feature_selection": "variance_threshold"}, {"categorical": False}),
])
def test_ineffective_change_has_same_signature_and_identical_cv(change, kwargs):
    prepared = _prepared(**kwargs)
    assert compute_strategy_signature(_BASE) != compute_strategy_signature({**_BASE, **change})
    assert _cv(prepared, {}) == _cv(prepared, change)
    assert _same(prepared, change)


@pytest.mark.parametrize("change,kwargs,base", [
    ({"imputation_numeric": "knn"}, {"num_missing": True}, {}),
    ({"imputation_categorical": "constant"}, {"cat_missing": True}, {}),
    ({"feature_selection": "selectkbest"}, {"wide": True}, {}),
    ({"feature_selection": "variance_threshold"}, {}, {}),
    # Standart ölçekleme dışında varyans 1'e eşitlenmez; eşik sütun eleyebilir.
    ({"feature_selection": "variance_threshold"}, {"categorical": False}, {"scaling_method": "minmax"}),
    ({"scaling_method": "robust"}, {}, {}),
    ({"outlier_handling": "clip"}, {}, {}),
])
def test_potentially_effective_change_keeps_distinct_signature(change, kwargs, base):
    assert not _same(_prepared(**kwargs), change, base)


def test_invalid_value_is_not_masked_as_duplicate():
    assert not _same(_prepared(), {"imputation_numeric": "gecersiz"})


@pytest.mark.parametrize("kwargs,frozen", [
    ({"num_missing": True}, "imputation_categorical"),
    ({"cat_missing": True}, "imputation_numeric"),
])
def test_rule_based_policy_never_proposes_ineffective_imputation(kwargs, frozen):
    """Politika belgesi: etkisi olmayacak doldurma değişikliği önerilmez."""
    prepared, client, history = _prepared(**kwargs), RuleBasedStrategyClient(), []
    while len(history) < 60:
        strategy = client.suggest_strategy(
            {}, "classification", {compute_strategy_signature(h["strategy"]) for h in history}, len(history) + 1,
            feedback={"profile": prepared.llm_summary, "history": history,
                      "constraints": _AGENT.feasibility_constraints(prepared)},
        )
        if strategy is None:
            break
        history.append({"strategy": strategy, "status": "success", "cv_primary_score": 0.5})
    assert len(history) > 1
    assert len({h["strategy"][frozen] for h in history}) == 1
