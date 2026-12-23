"""NFR-02 (#13): aynı girdi + aynı seed → birebir aynı sonuç; farklı seed → farklı bölme."""

import json
from unittest.mock import patch

import pytest

from src.agents.analysis_agent import AnalysisAgent
from tests.integration.orchestration.helpers import attempts_view, make_frame, query, run, write_csv


def _run_recording_split(csv, db, mode, seed):
    """Çalıştırır ve gerçekte kullanılan bölme indekslerini yakalar."""
    seen, original = [], AnalysisAgent.prepare

    def spy(self, *args, **kwargs):
        prepared = original(self, *args, **kwargs)
        seen.append((prepared.X_train.index.tolist(), prepared.X_test.index.tolist()))
        return prepared

    with patch.object(AnalysisAgent, "prepare", spy):
        result, _ = run(csv, db, mode, seed)
    assert result.status == "completed", result.error_message
    return result, seen[0]


def _seed_memory(tmp_path, db, task):
    run(write_csv(make_frame(99, task=task), tmp_path / f"gecmis_{db.stem}.csv"), db, "C")


@pytest.mark.parametrize("task", ["classification", "regression"])
@pytest.mark.parametrize("mode", ["A", "B", "C", "D"])
def test_same_seed_is_bitwise_identical(tmp_path, mode, task):
    csv = write_csv(make_frame(1, task=task), tmp_path / "veri.csv")
    outcomes = []
    for name in ("bir.db", "iki.db"):
        db = tmp_path / name
        if mode == "D":
            _seed_memory(tmp_path, db, task)
        outcomes.append(_run_recording_split(csv, db, mode, 42))
    (r1, split1), (r2, split2) = outcomes

    assert split1 == split2
    assert attempts_view(r1) == attempts_view(r2)
    assert r1.best_strategy == r2.best_strategy
    assert r1.best_cv_score == r2.best_cv_score
    assert r1.final_test_scores == r2.final_test_scores
    assert r1.termination_reason == r2.termination_reason
    if mode == "D":
        assert r1.memory["hit"] is True  # karşılaştırma bellek yolunu gerçekten kapsar


@pytest.mark.parametrize("task", ["classification", "regression"])
def test_different_seed_changes_split_and_cv(tmp_path, task):
    csv = write_csv(make_frame(1, task=task), tmp_path / "veri.csv")
    r1, split1 = _run_recording_split(csv, tmp_path / "a.db", "A", 1)
    r2, split2 = _run_recording_split(csv, tmp_path / "b.db", "A", 2)
    assert set(split1[1]) != set(split2[1])
    assert r1.best_cv_score != r2.best_cv_score


def test_all_modes_share_the_same_split(tmp_path):
    """A/B/C/D karşılaştırması ancak ortak bölmeyle adildir."""
    csv = write_csv(make_frame(1), tmp_path / "veri.csv")
    splits = [_run_recording_split(csv, tmp_path / f"{m}.db", m, 7)[1] for m in "ABCD"]
    assert all(s == splits[0] for s in splits)


def test_seed_and_client_settings_are_recorded(tmp_path):
    csv = write_csv(make_frame(1), tmp_path / "veri.csv")
    db  = tmp_path / "k.db"
    result, _ = _run_recording_split(csv, db, "C", 7)
    row = query(db, "SELECT random_seed, protocol_json FROM analysis_runs WHERE id = ?", (result.run_id,))[0]
    protocol = json.loads(row["protocol_json"])
    assert row["random_seed"] == protocol["random_seed"] == 7
    assert protocol["llm"]["client"] == "RuleBasedStrategyClient"
