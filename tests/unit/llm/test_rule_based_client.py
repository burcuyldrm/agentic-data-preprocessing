"""
RuleBasedStrategyClient birim testleri — kural tabanlı öz-düzeltme politikası.

Politikanın geri bildirimi GERÇEKTEN kullandığını doğrular: iyileştiren
değişiklik korunur, iyileştirmeyen geri alınır, imza tekrarlanmaz.
"""

import pytest

from src.core.hashing import compute_strategy_signature
from src.evaluation.metrics import validate_strategy
from src.llm_client import LLMConfig, RuleBasedStrategyClient, StubLLMClient, create_llm_client

_FIELDS = (
    "imputation_numeric", "imputation_categorical", "scaling_method",
    "encoding_method", "outlier_handling", "feature_selection",
)

_PROFILE = {
    "rows": 400, "feature_count": 8, "numeric_features": 6, "categorical_features": 2,
    "missing_ratio": 0.08, "skewed_numeric_columns": 1, "outlier_heavy_columns": 2,
    "mean_outlier_ratio": 0.04,
}


def _entry(strategy, score, status="success"):
    return {"strategy": strategy, "status": status, "cv_primary_score": score}


def _suggest(client, history=(), task="classification", profile=_PROFILE, **feedback):
    tried = {compute_strategy_signature(h["strategy"]) for h in history}
    return client.suggest_strategy(
        {}, task, tried, len(history) + 1,
        feedback={"profile": profile, "history": list(history), **feedback},
    )


def _diff(a, b):
    return [f for f in _FIELDS if a[f] != b[f]]


def test_first_suggestion_depends_on_profile():
    client = RuleBasedStrategyClient()
    symmetric = _suggest(client, profile={**_PROFILE, "skewed_numeric_columns": 0})
    skewed    = _suggest(client, profile={**_PROFILE, "skewed_numeric_columns": 5})
    assert (symmetric["imputation_numeric"], symmetric["scaling_method"]) == ("mean", "standard")
    assert (skewed["imputation_numeric"], skewed["scaling_method"]) == ("median", "robust")


def test_each_step_changes_exactly_one_dimension_of_best():
    client  = RuleBasedStrategyClient()
    first   = _suggest(client)
    second  = _suggest(client, [_entry(first, 0.70)])
    assert len(_diff(first, second)) == 1
    assert client.last_rationale and "LLM kullanılmadı" in client.last_rationale


@pytest.mark.parametrize("task,better,worse", [
    ("classification", 0.80, 0.60),
    ("regression", 1.0, 3.0),
])
def test_feedback_keeps_improvement_and_reverts_failure(task, better, worse):
    """Aynı ilk iki deneme, farklı CV sonucu → farklı üçüncü öneri."""
    client = RuleBasedStrategyClient()
    middle = (better + worse) / 2
    first  = _suggest(client, task=task)
    second = _suggest(client, [_entry(first, middle)], task=task)
    changed = _diff(first, second)[0]

    kept     = _suggest(client, [_entry(first, middle), _entry(second, better)], task=task)
    reverted = _suggest(client, [_entry(first, middle), _entry(second, worse)], task=task)

    assert kept[changed] == second[changed] and len(_diff(second, kept)) == 1
    assert reverted[changed] == first[changed] and len(_diff(first, reverted)) == 1
    assert kept != reverted


def test_failed_attempt_is_not_used_as_base():
    client = RuleBasedStrategyClient()
    first  = _suggest(client)
    second = _suggest(client, [_entry(first, 0.7)])
    third  = _suggest(client, [_entry(first, 0.7), _entry(second, None, status="failed")])
    assert len(_diff(first, third)) == 1 and third != second


def test_never_repeats_and_terminates_with_none():
    client, history = RuleBasedStrategyClient(), []
    for _ in range(100):
        s = _suggest(client, history)
        if s is None:
            break
        assert validate_strategy(s)
        assert s not in [h["strategy"] for h in history]
        history.append(_entry(s, 0.5))
    else:
        pytest.fail("Politika sonlanmadı")
    assert len(history) >= 5
    assert client.last_rationale is None


def test_constraints_and_irrelevant_dimensions_are_respected():
    client = RuleBasedStrategyClient()

    def explore(profile, constraints):
        history = []
        while (s := _suggest(client, history, profile=profile, constraints=constraints)) is not None:
            history.append(_entry(s, 0.5))
        return [h["strategy"] for h in history]

    big = explore(_PROFILE, ["imputation_numeric='knn' is NOT allowed (training rows 30000 > 20000)."])
    assert all(s["imputation_numeric"] != "knn" for s in big)

    clean = explore({**_PROFILE, "missing_ratio": 0.0}, ["x"])
    assert len({s["imputation_numeric"] for s in clean}) == 1
    assert len({s["imputation_categorical"] for s in clean}) == 1

    no_num = explore({**_PROFILE, "numeric_features": 0}, ["There are no numeric features: ..."])
    assert len({(s["scaling_method"], s["outlier_handling"], s["imputation_numeric"]) for s in no_num}) == 1


def test_avoid_list_is_skipped():
    client = RuleBasedStrategyClient()
    first  = _suggest(client)
    normal = _suggest(client, [_entry(first, 0.7)])
    other  = _suggest(client, [_entry(first, 0.7)], avoid=[normal])
    assert other != normal


def test_starts_from_best_memory_strategy():
    """Mod D: bellekten gelen en iyi strateji politikanın başlangıç noktası olur."""
    client = RuleBasedStrategyClient()
    memory = {"imputation_numeric": "knn", "imputation_categorical": "constant",
              "scaling_method": "minmax", "encoding_method": "onehot",
              "outlier_handling": "none", "feature_selection": "none"}
    assert len(_diff(memory, _suggest(client, [_entry(memory, 0.9)]))) == 1


def test_deterministic_across_instances():
    history = [_entry(_suggest(RuleBasedStrategyClient()), 0.7)]
    assert _suggest(RuleBasedStrategyClient(), history) == _suggest(RuleBasedStrategyClient(), history)


def test_identity_is_not_llm():
    client = RuleBasedStrategyClient()
    assert client.is_real_provider is False
    assert client.session_provider_calls == 0
    assert client.decision_source == "rule_based_feedback"
    query = "kalp hastalığı sınıflandırma"
    assert client.extract_research_intent(query) == StubLLMClient().extract_research_intent(query)


def test_factory_supports_rule_based_provider():
    assert type(create_llm_client(LLMConfig(provider="rule_based"))) is RuleBasedStrategyClient
    assert type(create_llm_client(LLMConfig(provider="stub"))) is StubLLMClient


def test_works_without_feedback():
    s = RuleBasedStrategyClient().suggest_strategy(
        {"numeric_column_count": 3, "categorical_column_count": 1, "total_missing_pct": 0.0},
        "classification", set(), 1,
    )
    assert validate_strategy(s)
