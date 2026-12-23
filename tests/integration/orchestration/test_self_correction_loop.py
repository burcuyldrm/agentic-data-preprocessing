"""
#29 / #11 / #12: öz-düzeltme döngüsü, bellek ve ajan entegrasyonu (mock servisli).

CV skorları gerektiğinde evaluate_strategy patch'lenerek kontrol edilir; ağ ve
gerçek LLM kullanılmaz.
"""

import json
from types import SimpleNamespace
from unittest.mock import patch

import numpy as np
import pytest

from src.core.hashing import compute_strategy_signature
from src.llm_client import LLMClient, RuleBasedStrategyClient
from src.orchestration.runner import Orchestrator
from src.persistence.db import init_db
from tests.integration.orchestration.helpers import make_frame, query, run, write_csv
from tests.unit.llm.test_llm_fallback_cache import _VALID, _Transient, _client

_BASE = {
    "imputation_numeric": "median", "imputation_categorical": "most_frequent",
    "scaling_method": "standard", "encoding_method": "onehot",
    "outlier_handling": "none", "feature_selection": "none",
}


class _Scripted(LLMClient):
    """Verilen stratejileri sırayla önerir."""

    def __init__(self, *overrides):
        self._queue = [{**_BASE, **o} for o in overrides]

    def suggest_strategy(self, *args, feedback=None, **kwargs):
        return self._queue.pop(0) if self._queue else None


def _scores(values):
    values = iter(values)

    def fake(*args, **kwargs):
        score = next(values)
        if isinstance(score, Exception):
            raise score
        return {"primary_metric_name": "macro_f1", "cv_primary_score": score, "cv_secondary_score": score,
                "cv_scores_detail": {"fold_scores": [score], "n_splits": 3},
                "model_type": "logistic_regression", "duration_seconds": 0.0}
    return patch("src.orchestration.runner.evaluate_strategy", side_effect=fake)


@pytest.fixture
def csv(tmp_path):
    return write_csv(make_frame(1), tmp_path / "veri.csv")


@pytest.fixture
def db(tmp_path):
    return tmp_path / "t.db"


# ---------------------------------------------------------------------------
# Döngü sınırları ve geri bildirimin etkisi
# ---------------------------------------------------------------------------

class TestLoop:
    def test_at_most_five_attempts_without_repetition(self, csv, db):
        with _scores([0.50, 0.55, 0.60, 0.65, 0.70, 0.75]):
            result, _ = run(csv, db)
        signatures = [compute_strategy_signature(a.strategy) for a in result.attempts]
        assert len(signatures) == 5 == len(set(signatures))
        assert result.termination_reason == "max_attempts_reached"
        assert {a.decision_source for a in result.attempts} == {"rule_based_feedback"}
        assert (result.provider_calls, result.llm_fallback_used) == (0, False)

    def test_stops_after_two_non_improving(self, csv, db):
        with _scores([0.80, 0.70, 0.75, 0.99]):
            result, _ = run(csv, db)
        assert len(result.attempts) == 3
        assert result.termination_reason == "early_stopping"
        assert result.best_strategy == result.attempts[0].strategy

    def test_scores_steer_the_next_strategy(self, csv, tmp_path):
        """Aynı veri, farklı CV geri bildirimi → farklı üçüncü strateji (gerçek özdenetim)."""
        third = []
        for name, second_score in (("iyi.db", 0.90), ("kotu.db", 0.10)):
            with _scores([0.50, second_score, 0.95, 0.96, 0.97]):
                result, _ = run(csv, tmp_path / name)
            assert result.attempts[1].strategy is not None
            third.append(result.attempts[2].strategy)
        assert third[0] != third[1]

    def test_single_pipeline_error_skips_only_that_attempt(self, csv, db):
        with _scores([0.50, RuntimeError("hat hatası"), 0.60, 0.61, 0.62]):
            result, _ = run(csv, db)
        assert result.status == "completed"
        assert [a.status for a in result.attempts][:3] == ["success", "failed", "success"]
        # Skoru olmayan deneme eski bellek tablosuna 0.0 olarak yazılmaz.
        assert query(db, "SELECT MIN(cv_score_avg) AS m FROM experience_memory")[0]["m"] >= 0.50


# ---------------------------------------------------------------------------
# Reddedilen denemelerin kaydı (#11)
# ---------------------------------------------------------------------------

class TestRejectedAttempts:
    def test_infeasible_strategy_is_persisted_as_invalid(self, csv, db):
        llm = _Scripted({"imputation_numeric": "knn"}, {})
        with patch("src.agents.analysis_agent.KNN_MAX_TRAIN_ROWS", 10):
            result, _ = run(csv, db, llm=llm)
        rows = query(db, "SELECT ea.*, ps.imputation_numeric FROM evaluation_attempts ea "
                         "JOIN preprocessing_strategies ps ON ps.id = ea.strategy_id ORDER BY attempt_number")
        assert [(r["attempt_number"], r["status"]) for r in rows] == [(1, "invalid"), (2, "success")]
        assert rows[0]["imputation_numeric"] == "knn"
        assert rows[0]["cv_primary_score"] is None
        assert "KNN" in rows[0]["error_message"]
        assert rows[0]["decision_source"] == "custom_client"
        assert result.attempts[0].strategy_id == rows[0]["strategy_id"] > 0

    def test_schema_incompatible_strategy_does_not_break_run(self, csv, db):
        """Şemaya yazılamayan değer uydurma bir stratejiye çevrilmez; analiz sürer."""
        result, _ = run(csv, db, llm=_Scripted({"scaling_method": "quantile"}, {}))
        assert result.status == "completed"
        assert [a.status for a in result.attempts] == ["invalid", "success"]
        rows = query(db, "SELECT attempt_number, status FROM evaluation_attempts")
        assert rows == [{"attempt_number": 2, "status": "success"}]

    def test_missing_field_is_not_silently_defaulted(self, csv, db):
        llm = _Scripted({}, {"scaling_method": "robust"})
        del llm._queue[0]["imputation_numeric"]
        result, _ = run(csv, db, llm=llm)
        assert result.status == "completed"
        assert len(query(db, "SELECT id FROM evaluation_attempts")) == 1


# ---------------------------------------------------------------------------
# Fallback etiketi ve maliyet kaydı (#12, #13)
# ---------------------------------------------------------------------------

class TestProviderAccounting:
    def test_outage_mid_run_is_labelled_per_attempt(self, csv, db):
        llm = _client("openai", [_VALID, _Transient()])
        with _scores([0.50, 0.60, 0.70, 0.80, 0.90]), patch("time.sleep"):
            result, _ = run(csv, db, llm=llm)
        sources = [a.decision_source for a in result.attempts]
        assert sources == ["llm"] + ["llm_fallback_rule_based"] * 4
        assert result.llm_fallback_used is True
        stored = query(db, "SELECT decision_source, metrics_json FROM evaluation_attempts ORDER BY attempt_number")
        assert [r["decision_source"] for r in stored] == sources
        usage = [json.loads(r["metrics_json"])["llm"] for r in stored]
        assert [u["fallback_used"] for u in usage] == [False, True, True, True, True]
        assert [u["provider_calls"] for u in usage] == [1, 1, 0, 0, 0]

    def test_tokens_and_seed_reach_result_and_database(self, csv, db):
        llm = _client("gemini", [_VALID])
        with _scores([0.50]):
            result, _ = run(csv, db, llm=llm, seed=11, max_attempts=1)
        assert llm.sent()["seed"] == 11
        assert result.llm_token_usage == {
            "prompt_tokens": 100, "completion_tokens": 25,
            "calls_with_token_usage": 1, "calls_without_token_usage": 0,
        }
        protocol = json.loads(query(db, "SELECT protocol_json FROM analysis_runs")[0]["protocol_json"])
        assert protocol["llm"]["usage"]["prompt_tokens"] == 100
        assert (protocol["llm"]["model"], protocol["llm"]["seed"]) == ("m-1", 11)

    def test_cached_rerun_reports_hits_not_calls(self, csv, tmp_path):
        results = []
        for name, replies in (("a.db", [_VALID]), ("b.db", [])):
            with _scores([0.50]):
                llm = _client("openai", replies, tmp_path)
                results.append(run(csv, tmp_path / name, llm=llm, max_attempts=1)[0])
        assert [(r.provider_calls, r.llm_cache_hits) for r in results] == [(1, 0), (0, 1)]
        assert results[0].best_strategy == results[1].best_strategy


# ---------------------------------------------------------------------------
# Bellek strateji sırasını değiştirir (Mod D)
# ---------------------------------------------------------------------------

def test_memory_changes_strategy_order_in_mode_d(tmp_path, csv):
    """Benzer geçmiş veri setinin en iyi stratejisi Mod D'de İLK denenir; belleksiz sırada denenmez."""
    past = write_csv(make_frame(2), tmp_path / "gecmis.csv")
    with_memory, empty = tmp_path / "dolu.db", tmp_path / "bos.db"
    winner = {"scaling_method": "minmax", "outlier_handling": "clip", "feature_selection": "variance_threshold"}
    with _scores([0.60, 0.90]):
        run(past, with_memory, "C", llm=_Scripted({}, winner))

    outcome = {}
    for label, db, mode in (("C", with_memory, "C"), ("D-boş", empty, "D"), ("D-dolu", with_memory, "D")):
        with _scores([0.50, 0.60, 0.70, 0.80, 0.90]):
            outcome[label] = run(csv, db, mode)[0]

    order = {k: [a.strategy for a in r.attempts] for k, r in outcome.items()}
    assert order["D-boş"] == order["C"]           # bellek yoksa D, C ile aynı davranır
    assert outcome["D-boş"].memory["hit"] is False
    assert order["D-dolu"] != order["C"]
    assert outcome["D-dolu"].memory["hit"] is True
    assert order["D-dolu"][0] == {**_BASE, **winner}
    assert order["C"][0] != {**_BASE, **winner}
    assert outcome["D-dolu"].attempts[0].decision_source == "memory_reuse"
    # Bellek önerileri bitince politika en iyi denemeden devam eder.
    assert outcome["D-dolu"].attempts[-1].decision_source == "rule_based_feedback"


# ---------------------------------------------------------------------------
# Research → Analysis → Evaluation tek iş akışı (#29)
# ---------------------------------------------------------------------------

def _start_job(db, job_id, request):
    from src.workflow.runner import run_workflow_job
    conn = init_db(str(db))
    conn.execute("INSERT INTO async_jobs (job_id, user_id, status) VALUES (?, 1, 'running')", (job_id,))
    conn.commit()
    conn.close()
    run_workflow_job(job_id, request, 1, str(db))
    return query(db, "SELECT * FROM async_jobs WHERE job_id = ?", (job_id,))[0]


class _FakeResearch:
    """Research Agent'ın sözleşmesini (kayıtlı dataset_id + hedef önerisi) taklit eder."""

    dataset_id = None
    status     = "success"

    def __init__(self, **kwargs):
        self.emit = kwargs["emit"]

    def research(self, query_text, db_path, **kwargs):
        self.emit("research", "dataset_selected", "seçildi", {"dataset_id": self.dataset_id})
        ok = self.status == "success"
        return SimpleNamespace(
            dataset_name="sahte_kaynak",
            status=self.status, dataset_id=self.dataset_id if ok else None, suggested_target="target",
            intent={"task_type": "classification"}, llm_calls_used=0, all_candidates=[],
            error=None if ok else "kaynak erişilemiyor", failure_reason=None if ok else "source_error",
            model_dump=lambda **kw: {"status": self.status},
        )


def test_research_selection_flows_through_all_agents(csv, db):
    from src.datasets.repository import save_dataset
    from src.orchestration.utils import _file_hash
    conn = init_db(str(db))
    dataset_id = save_dataset(conn, {"name": "secilen", "file_path": csv, "file_hash": _file_hash(csv),
                                     "row_count": 160, "column_count": 5})
    conn.commit()
    conn.close()
    fake = type("R", (_FakeResearch,), {"dataset_id": dataset_id})
    with patch("src.agents.research_agent.ResearchAgent", fake):
        job = _start_job(db, "is-1", {"query": "örnek", "experiment_mode": "D", "llm_mode": "deterministic"})

    assert job["status"] == "completed", job["error_message"]
    run_row = query(db, "SELECT * FROM analysis_runs WHERE id = ?", (job["run_id"],))[0]
    assert (run_row["job_id"], run_row["dataset_id"]) == ("is-1", dataset_id)
    # Her aşama aynı run_id üzerinden izlenebilir.
    for table in ("evaluation_attempts", "memory_experiences", "memory_retrievals", "analysis_reports"):
        assert query(db, f"SELECT 1 FROM {table} WHERE analysis_run_id = ?", (job["run_id"],)), table


def test_research_failure_stops_before_analysis(db):
    fake = type("R", (_FakeResearch,), {"status": "error"})
    with patch("src.agents.research_agent.ResearchAgent", fake):
        job = _start_job(db, "is-2", {"query": "örnek", "llm_mode": "deterministic"})
    assert (job["status"], job["termination_reason"]) == ("failed", "research_failed")
    assert query(db, "SELECT id FROM analysis_runs") == []


def test_ineffective_memory_repeat_is_rejected_and_not_counted_as_non_improving(tmp_path, db):
    """
    Bellekten gelen iki strateji bu veri setinde aynı hatta karşılık geliyorsa
    ikincisi değerlendirilmez ve erken durdurma sayacını artırmaz.
    """
    full = make_frame(3)
    full["x2"] = full["x2"].fillna(0.0)
    full["cat"] = np.where(full["x1"] > 0, "a", "b")
    past = write_csv(make_frame(2), tmp_path / "gecmis.csv")
    with _scores([0.60, 0.70]):
        run(past, db, "C", llm=_Scripted({"scaling_method": "minmax"},
                                         {"scaling_method": "minmax", "imputation_numeric": "knn"}))
    events = []
    with _scores([0.50, 0.40, 0.60, 0.61, 0.62]):
        result, _ = run(write_csv(full, tmp_path / "tam.csv"), db, "D", events=events)

    assert [a.decision_source.startswith("memory") for a in result.attempts][:2] == [True, False]
    rejected = [e[3] for e in events if e[1] == "strategy_rejected"]
    assert [(r["attempt_number"], r["reason"]) for r in rejected] == [(2, "duplicate")]
    # 0.50 → 0.40 tek iyileşmeyen denemedir; döngü sürer ve 0.60'a ulaşır.
    assert result.best_cv_score > 0.50
