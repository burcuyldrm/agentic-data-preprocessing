"""EXP-02 — koşucu: devam, sıralama, bellek izolasyonu, maliyet korumaları."""

import copy
import json
from types import SimpleNamespace

import pytest

from experiments import clients, run_grid
from experiments.memory_pool import build_pool, select_sources
from experiments.protocol import ProtocolError
from experiments.run_grid import Grid, ensure_config, execute_run, export, parse_args, verify_records
from tests.unit.experiments.helpers import make_specs


@pytest.fixture
def grid(tmp_path):
    data = tmp_path / "data"
    data.mkdir()
    return Grid(tmp_path / "out", make_specs(data), [7], ["A", "B", "C", "D"], "stub", data_dir=data)


def _run_inline(grid, monkeypatch):
    """Süreç havuzu yerine aynı süreçte yürütür; kayıt ve sıralama mantığı aynıdır."""
    order = []

    def execute(tasks, workers, max_total_calls=None):
        for task in tasks:
            record = execute_run(task)
            order.append(record["mode"])
            run_grid.atomic_write(grid.path(record["dataset"], record["seed"], record["mode"]), json.dumps(record, default=str))

    monkeypatch.setattr(grid, "execute", execute)
    grid.run(1)
    return order


def test_full_grid_is_paired_isolated_and_resumable(grid, monkeypatch, tmp_path):
    order = _run_inline(grid, monkeypatch)
    records = grid.records()
    assert len(records) == 16 and all(r["status"] == "success" for r in records), [r["error"] for r in records]
    assert "D" not in order[:12]
    assert verify_records(records) == []
    for r in records:
        assert r["test_evaluations"] == 1
        assert r["evaluated_attempts"] <= 5 and 1 <= r["best_attempt_ordinal"] <= r["evaluated_attempts"]
        if r["mode"] in "AB":
            assert r["evaluated_attempts"] == 1 and not r["memory_rows"]
        if r["mode"] == "D":
            assert r["dataset"] not in r["memory_pool"]["source_datasets"]
    # İkinci çalıştırmada yapılacak iş kalmaz.
    assert _run_inline(grid, monkeypatch) == []
    export(tmp_path / "out", records)
    assert len((tmp_path / "out" / "results.csv").read_text().splitlines()) == 17


def test_mode_d_is_reproducible(grid, monkeypatch):
    _run_inline(grid, monkeypatch)
    saved = grid.load("r1", 7, "D")
    task = next(t for t in Grid(grid.out_dir / "bos", grid.specs, [7], ["D"], "stub", data_dir=grid.data_dir).pending(["D"])
                if t["spec"]["name"] == "r1")
    again = execute_run(grid.attach_sources(task))
    for field in ("test_primary", "cv_primary", "evaluated_attempts", "split_sha256", "memory_retrieved"):
        assert again[field] == saved[field]


def test_mode_d_waits_for_every_mode_c(grid):
    with pytest.raises(ProtocolError, match="eksik"):
        grid.attach_sources(grid.pending(["D"])[0])


def test_failure_is_recorded_and_retried_only_on_request(grid):
    task = {**grid.pending(["A"])[0], "csv_path": "/yok.csv"}
    record = execute_run(task)
    assert record["status"] == "failed" and record["error"]
    run_grid.atomic_write(grid.path("k1", 7, "A"), json.dumps(record))
    assert "k1" not in {t["spec"]["name"] for t in grid.pending(["A"])}
    retry = [t for t in grid.pending(["A"], retry_failed=True) if t["spec"]["name"] == "k1"]
    assert retry[0]["previous_failures"][0]["error"] == record["error"]


def _c_record(name, digest, seed=7, mode="C"):
    row = {"dataset_hash": digest, "experiment_mode": "C", "task_type": "regression", "profile_fingerprint": "{}",
           "strategy_json": "{}", "strategy_signature": name, "primary_metric": "rmse", "cv_primary_score": 1.0,
           "attempt_number": 1, "status": "success", "protocol_version": "v", "random_seed": seed,
           "created_at": "2026-01-01"}
    return {"dataset": name, "csv_sha256": digest, "seed": seed, "mode": mode, "memory_rows": [row]}


def test_pool_excludes_target_by_name_and_content():
    records = [_c_record("hedef", "h1"), _c_record("baska_ad", "h1"), _c_record("kaynak", "h2")]
    assert [r["dataset"] for r in select_sources(records, "hedef", "h1", 7)] == ["kaynak"]


@pytest.mark.parametrize("bad", [{"seed": 42}, {"mode": "D"}])
def test_pool_rejects_other_seed_or_mode(bad):
    with pytest.raises(ProtocolError):
        select_sources([_c_record("kaynak", "h2", **bad)], "hedef", "h1", 7)


def test_pool_build_detects_leaked_target(tmp_path):
    assert build_pool(str(tmp_path / "a.db"), [_c_record("kaynak", "h2")], "h1")["rows"] == 1
    with pytest.raises(ProtocolError, match="izolasyonu"):
        build_pool(str(tmp_path / "b.db"), [_c_record("kaynak", "h1")], "h1")


def test_verify_records_reports_violations(grid, monkeypatch):
    _run_inline(grid, monkeypatch)
    records = copy.deepcopy(grid.records())
    records[0]["split_sha256"] = "farklı"
    records[1]["test_evaluations"] = 2
    problems = "\n".join(verify_records(records))
    assert "farklı bölme" in problems and "2 kez" in problems


def test_resume_refuses_changed_source_code(tmp_path):
    config = {f: "x" for f in run_grid.FROZEN_FIELDS}
    ensure_config(tmp_path, config)
    assert ensure_config(tmp_path, dict(config)) == config
    with pytest.raises(ProtocolError, match="src_sha256"):
        ensure_config(tmp_path, {**config, "src_sha256": "y"})


@pytest.mark.parametrize("argv", [
    [],                                                  # istemci varsayılanı yok
    ["--client", "stub"],                                # stub sonuç üretemez
    ["--client", "gemini"],
    ["--client", "gemini", "--confirm-cost"],            # çağrı üst sınırı da zorunlu
    ["--client", "rule_based", "--seeds", "1"],          # protokol dışı tohum
    ["--client", "stub", "--smoke", "--seeds", "42"],
])
def test_unsafe_arguments_rejected(argv):
    with pytest.raises(SystemExit):
        parse_args(argv)


def test_gemini_needs_confirmation_even_when_called_directly(monkeypatch):
    monkeypatch.setenv("LLM_PROVIDER", "gemini")
    monkeypatch.setenv("LLM_API_KEY", "sahte")
    with pytest.raises(clients.ClientUnavailable, match="confirm-cost"):
        clients.create_client("gemini")


def test_gemini_fallback_disabled_and_tokens_tracked(monkeypatch):
    """Gerçek istemci sahte anahtarla kurulur; ağ çağrısı yerine sahte yanıt döner."""
    from google.genai.models import Models

    usage = SimpleNamespace(prompt_token_count=100, candidates_token_count=20, thoughts_token_count=5, total_token_count=125)
    text = json.dumps({"imputation_numeric": "mean", "imputation_categorical": "constant", "scaling_method": "none",
                       "encoding_method": "onehot", "outlier_handling": "none", "feature_selection": "none"})
    monkeypatch.setattr(Models, "generate_content", lambda self, **kw: SimpleNamespace(text=text, usage_metadata=usage))
    monkeypatch.setenv("LLM_PROVIDER", "gemini")
    monkeypatch.setenv("LLM_API_KEY", "sahte")
    monkeypatch.setenv("LLM_FALLBACK_ENABLED", "true")
    client, tokens = clients.create_client("gemini", confirm_cost=True)
    assert client._fallback is None
    client.begin_session(15)
    assert client.suggest_strategy({}, "regression", set(), 1)["scaling_method"] == "none"
    assert tokens.to_dict() == {"prompt_tokens": 100, "output_tokens": 25, "total_tokens": 125, "responses": 1}


def test_call_cap_stops_before_worst_case_overrun(grid, capsys):
    grid.execute(grid.pending(["A"]), workers=1, max_total_calls=14)
    assert "başlatılmadı" in capsys.readouterr().out
    assert grid.records() == []


def test_retrieval_reports_real_source_name(tmp_path):
    """
    Koşucunun 'hedef veri seti geri çağrıldı mı' denetimi kaynak adını karşılaştırır;
    ad gizlilik etiketiyle maskelenirse denetim sessizce etkisiz kalır.
    """
    from src.experience_memory.retrieval import PROTOCOL_VERSION, retrieve_similar_experiences
    from src.persistence.db import init_db

    record = _c_record("kaynak", "h2")
    record["memory_rows"][0]["protocol_version"] = PROTOCOL_VERSION
    db_path = str(tmp_path / "p.db")
    build_pool(db_path, [record], "h1")
    conn = init_db(db_path)
    try:
        result = retrieve_similar_experiences(
            conn, {}, "regression", exclude_dataset_id=None, exclude_dataset_hash="h1", threshold=0.0)
    finally:
        conn.close()
    assert [e.source_dataset_name for e in result.experiences] == ["kaynak"]
