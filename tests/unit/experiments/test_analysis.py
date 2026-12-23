"""EXP-03 — istatistikler ve hipotez karar kuralları."""

import numpy as np
import pandas as pd
import pytest
from scipy.stats import wilcoxon

from experiments.analyze import NOT_SUPPORTED, PARTIAL, SMOKE_ONLY, SUPPORTED, UNDECIDED, analyze
from experiments.protocol import ProtocolError
from experiments.stats import bootstrap_mean, holm, relative_improvement, wilcoxon_exact
from tests.unit.experiments.helpers import write_results


def test_wilcoxon_matches_scipy_without_ties():
    x = np.random.default_rng(3).normal(0.4, 1, 10)
    assert wilcoxon_exact(x).p_value == pytest.approx(wilcoxon(x, alternative="greater", method="exact").pvalue)


def test_wilcoxon_zero_handling():
    assert wilcoxon_exact([0.0] * 5).p_value == 1.0
    result = wilcoxon_exact([0, 0, 0, 0, 1, 1, 1, 1, 1, 1])
    assert result.n_nonzero == 6 and result.p_value == pytest.approx(1 / 64) and result.rank_biserial == 1
    with pytest.raises(ValueError):
        wilcoxon_exact([0.1, float("nan")])


def test_holm_and_direction_and_bootstrap():
    assert holm([0.04, 0.01]) == pytest.approx([0.04, 0.02])
    assert relative_improvement(0.55, 0.5, "classification") == pytest.approx(0.1)
    assert relative_improvement(9, 10, "regression") == pytest.approx(0.1)
    values = [0.01, 0.02, 0.05, -0.01]
    assert bootstrap_mean(values) == bootstrap_mean(values)


def test_known_effects_support_both_hypotheses(tmp_path):
    result = analyze(write_results(tmp_path / "in"), tmp_path / "docs")
    assert result["h1"]["decision"] == SUPPORTED and result["h2"]["decision"] == SUPPORTED
    assert all(t["met"] for t in result["targets"])
    assert result["reach_c_best"] == {"runs": 50, "reached": 50, "not_reached": 0, "mean_ordinal_when_reached": 2.0}
    out = tmp_path / "docs"
    assert {p.name for p in (out / "figurler").iterdir()} == {"rule_based_goreli_iyilesme.png", "rule_based_deneme_sayisi.png"}
    report = (out / "sonuclar.md").read_text(encoding="utf-8")
    assert "**H1:** desteklendi" in report and "LLM kullanılmadı" in report


def test_no_or_negative_effect_is_not_supported(tmp_path):
    for name, gain in (("sifir", 0.0), ("negatif", -0.03)):
        result = analyze(write_results(tmp_path / name, gain=gain), tmp_path / f"docs-{name}")
        assert result["h1"]["decision"] == NOT_SUPPORTED
        assert not result["targets"][1]["met"]


def test_fewer_attempts_cannot_compensate_for_worse_score(tmp_path):
    result = analyze(write_results(tmp_path / "in", d_loss=0.03), tmp_path / "docs")
    assert result["h2"]["fewer_attempts_to_best"] and not result["h2"]["non_inferior"]
    assert result["h2"]["decision"] == NOT_SUPPORTED


def test_only_total_attempts_gives_partial_support(tmp_path):
    path = write_results(tmp_path / "in")
    frame = pd.read_csv(path / "results.csv")
    frame["best_attempt_ordinal"] = 1
    frame.to_csv(path / "results.csv", index=False)
    assert analyze(path, tmp_path / "docs")["h2"]["decision"] == PARTIAL


def test_missing_runs_block_decision_and_count_as_unsuccessful(tmp_path):
    drop = {(d, s, "D") for d in ("k0", "r0") for s in (1, 2, 3, 4, 5)} | {("k1", 1, "A")}
    result = analyze(write_results(tmp_path / "in", drop=drop), tmp_path / "docs")
    assert len(result["missing_runs"]) == 11
    assert result["h1"]["decision"] == result["h2"]["decision"] == UNDECIDED
    assert not result["targets"][0]["met"]


def test_failed_runs_are_reported_and_sparse_dataset_excluded(tmp_path):
    fail = {("k0", s, "C") for s in (1, 2, 3)}
    result = analyze(write_results(tmp_path / "in", fail=fail), tmp_path / "docs")
    comparison = result["h1"]["comparisons"][0]
    assert comparison["excluded_datasets"] == ["k0"] and comparison["n_datasets"] == 9
    assert result["targets"][0]["measured"].startswith("197/200")
    assert "yapay / hata" in (tmp_path / "docs" / "sonuclar.md").read_text(encoding="utf-8")


@pytest.mark.parametrize("column, value", [("split_sha256", "farklı"), ("test_evaluations", 2), ("provider_calls", 1)])
def test_protocol_violation_stops_analysis(tmp_path, column, value):
    path = write_results(tmp_path / "in")
    frame = pd.read_csv(path / "results.csv")
    frame.loc[0, column] = value
    frame.to_csv(path / "results.csv", index=False)
    with pytest.raises(ProtocolError):
        analyze(path, tmp_path / "docs")


def test_smoke_output_never_reaches_docs(tmp_path):
    result = analyze(write_results(tmp_path / "in", smoke=True), tmp_path / "docs")
    assert result["h1"]["decision"] == result["h2"]["decision"] == SMOKE_ONLY
    assert not (tmp_path / "docs").exists()
    assert "Duman testidir" in (tmp_path / "in" / "analiz" / "rapor.md").read_text(encoding="utf-8")
