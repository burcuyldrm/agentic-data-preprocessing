"""v1–v2 karşılaştırması: etkisiz denemelerin yeniden sayımı ve bütünlük denetimi."""

import pytest

from experiments.catalog_sweep import FIELDS
from experiments.compare_versions import SAME_FIELDS, compare_versions, recount
from experiments.protocol import ProtocolError


def _run(scalers, best):
    attempts = [{**dict.fromkeys(FIELDS, "x"), "scaling_method": s, "ordinal": i} for i, s in enumerate(scalers, start=1)]
    return {"attempts": attempts, "best_attempt_ordinal": best}


def test_recount_drops_only_repeated_effects():
    def signature(strategy):
        return strategy["scaling_method"][0]

    assert recount(_run(["a1", "a2", "b", "c"], best=3), signature) == {"total": 3, "to_best": 2, "no_effect": 1}
    assert recount(_run(["a", "b", "b2"], best=1), signature) == {"total": 2, "to_best": 1, "no_effect": 1}


def test_changed_baseline_blocks_the_comparison():
    old = {("a", 42, "A"): dict.fromkeys(SAME_FIELDS, 1)}
    new = {("a", 42, "A"): {**old[("a", 42, "A")], "test_primary": 2}}
    with pytest.raises(ProtocolError, match="A/B"):
        compare_versions(old, new)
    with pytest.raises(ProtocolError, match="aynı koşuları"):
        compare_versions(old, {})
