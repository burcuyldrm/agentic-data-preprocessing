"""Keşifsel H1/H2 tanısı: saf hesaplar ve belge üretimi."""

import pandas as pd
import pytest

from experiments import catalog_sweep, diagnose
from experiments.protocol import ROOT, ProtocolError
from experiments.run_grid import source_tree_hash

BASE = {
    "imputation_numeric": "median", "imputation_categorical": "most_frequent", "scaling_method": "standard",
    "encoding_method": "onehot", "outlier_handling": "none", "feature_selection": "none",
}


def test_catalog_covers_every_combination_once():
    keys = [catalog_sweep.strategy_key(s) for s in catalog_sweep.full_catalog()]
    assert len(keys) == len(set(keys)) == 216


def test_canonical_merges_only_imputation_without_missing_values():
    variant = {**BASE, "imputation_numeric": "knn", "imputation_categorical": "constant", "scaling_method": "robust"}
    none = {"numeric_missing": False, "categorical_missing": False}
    both = {"numeric_missing": True, "categorical_missing": True}
    assert catalog_sweep.canonical(variant, none) == {**BASE, "scaling_method": "robust"}
    assert catalog_sweep.canonical(variant, both) == variant


@pytest.mark.parametrize("a, b, expected", [
    (["x", "y"], ["x", "y"], None),
    (["x", "y"], ["z", "y"], 1),
    (["x", "y"], ["x", "z"], 2),
    (["x"], ["x", "y"], 2),
])
def test_first_divergence(a, b, expected):
    assert diagnose.first_divergence(a, b) == expected


def test_saving_ceiling_counts_only_eligible_runs():
    sequences = pd.DataFrame({
        "dataset": ["a", "b", "c"], "hit": [True, True, False], "c_to_best": [3, 1, 5], "c_attempts": [5, 3, 5],
    })
    hit_best, hit_total, all_best, _ = diagnose.saving_ceiling(sequences)
    assert hit_best["max_saving"] == pytest.approx(2 / 3) and hit_best["datasets_with_room"] == 1
    assert hit_total["max_saving"] == pytest.approx(2 / 3)
    assert all_best["max_saving"] == pytest.approx(2) and all_best["datasets_with_room"] == 2


class _Agent:
    def effective_signature(self, strategy, data):
        return catalog_sweep.strategy_key(strategy)


def _problem(scores: dict[str, float]) -> diagnose.Problem:
    problem = object.__new__(diagnose.Problem)
    problem.agent, problem.data, problem.task = _Agent(), None, "classification"
    problem.table = {"scores": {catalog_sweep.strategy_key({**BASE, "scaling_method": k}): {"cv": v} for k, v in scores.items()}}
    return problem


def test_loop_applies_early_stop_and_ties_are_not_improvements():
    problem = _problem({"standard": 0.5, "robust": 0.5, "minmax": 0.4, "none": 0.9})
    order = [{**BASE, "scaling_method": s} for s in ("standard", "robust", "minmax", "none")]

    def propose(tried, history):
        return order[len(history)] if len(history) < len(order) else None

    stopped, full = problem.loop(propose), problem.loop(propose, early_stop=False)
    assert (stopped["attempts"], stopped["best_at"], stopped["best"]) == (3, 1, 0.5)
    assert (full["attempts"], full["best_at"], full["best"]) == (4, 4, 0.9)


def test_loop_uses_memory_first_and_duplicates_consume_a_slot():
    problem = _problem({"standard": 0.5, "none": 0.9})
    result = problem.loop(lambda tried, history: BASE, memory=[{**BASE, "scaling_method": "none"}])
    assert result["attempts"] == 2 and result["best_at"] == 1
    assert result["keys"][0].split("|")[2] == "none"


def test_sweep_from_other_code_or_scores_is_rejected():
    code = source_tree_hash(diagnose.CODE_ROOT)
    run = {"src_sha256": code, "attempts": [{**BASE, "cv_primary": 0.5}]}
    table = {"src_sha256": code, "scores": {catalog_sweep.strategy_key(BASE): {"cv": 0.5}}}
    assert diagnose.verify_inputs({("a", 42, "C"): run}, {("a", 42): table}) == 1
    with pytest.raises(ProtocolError):
        diagnose.verify_inputs({("a", 42, "C"): run}, {("a", 42): {**table, "src_sha256": "başka"}})
    table["scores"][catalog_sweep.strategy_key(BASE)]["cv"] = 0.6
    with pytest.raises(ProtocolError):
        diagnose.verify_inputs({("a", 42, "C"): run}, {("a", 42): table})


def test_report_is_labelled_exploratory():
    report = (ROOT / "docs/deneyler/tani_h1_h2.md").read_text(encoding="utf-8")
    assert "keşifsel, sonradan yapılan analiz" in report.lower() and "{{" not in report


def test_runs_are_read_from_the_export_when_run_files_are_absent(tmp_path):
    import json

    run = {"dataset": "a", "seed": 42, "mode": "C", "attempts": []}
    (tmp_path / "results.json").write_text(json.dumps([run]), encoding="utf-8")
    assert diagnose.load_runs(tmp_path / "runs") == {("a", 42, "C"): run}
