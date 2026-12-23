"""Gemini kolu: etiketler, bütçe, blok sırası ve durma kuralları. Ağ çağrısı yapılmaz, istemci sahtedir."""

import json
from types import SimpleNamespace

import pytest

from experiments import clients, gemini, run_grid
from experiments.analyze import TOO_FEW_BLOCKS, analyze
from experiments.memory_pool import select_sources
from experiments.protocol import ProtocolError
from experiments.run_grid import Grid, execute_run, parse_args
from tests.unit.experiments.helpers import make_specs, write_results

SCALERS = ("standard", "robust", "minmax", "none")


class ProviderDown(Exception):
    def __init__(self, code):
        super().__init__(f"hata {code}")
        self.code = code


def _reply(scaler):
    text = json.dumps({"imputation_numeric": "mean", "imputation_categorical": "most_frequent", "scaling_method": scaler,
                       "encoding_method": "onehot", "outlier_handling": "none", "feature_selection": "none"})
    usage = SimpleNamespace(prompt_token_count=1000, candidates_token_count=100, thoughts_token_count=100, total_token_count=1200)
    return SimpleNamespace(text=text, usage_metadata=usage)


@pytest.fixture
def provider(monkeypatch):
    """Gerçek GeminiLLMClient, sahte SDK çağrısıyla. script(n) yanıt döndürür veya hata yükseltir."""
    from google.genai import errors
    from google.genai.models import Models

    state = SimpleNamespace(calls=0, script=lambda n: _reply(SCALERS[n % 4]))

    def generate(self, **kwargs):
        state.calls += 1
        try:
            return state.script(state.calls - 1)
        except ProviderDown as exc:
            kind = errors.ServerError if exc.code >= 500 else errors.ClientError
            raise kind(exc.code, {"error": {"message": "sahte", "status": "X"}}) from exc

    monkeypatch.setattr(Models, "generate_content", generate)
    monkeypatch.setattr("src.llm_client.time.sleep", lambda s: None)
    monkeypatch.setenv("LLM_PROVIDER", "gemini")
    monkeypatch.setenv("LLM_API_KEY", "sahte")
    for name, value in gemini.ENVIRONMENT.items():
        monkeypatch.setenv(name, value)
    return state


def _grid(tmp_path, monkeypatch, seeds=(7,), max_calls=500, **budget):
    data = tmp_path / "data"
    data.mkdir(exist_ok=True)
    grid = Grid(tmp_path / "out", make_specs(data), list(seeds), ["A", "B", "C", "D"], "gemini", data_dir=data,
                options={"confirm_cost": True}, budget=gemini.Budget(max_calls, **budget))
    order = []

    def execute(self, tasks, workers, max_total_calls=None):
        for task in tasks:
            order.append((task["seed"], task["mode"], task["spec"]["name"]))
            record = execute_run(task)
            run_grid.atomic_write(self.path(record["dataset"], record["seed"], record["mode"]), json.dumps(record, default=str))

    monkeypatch.setattr(Grid, "execute", execute)
    return grid, order


def _fail(code):
    def script(n):
        raise ProviderDown(code)
    return script


def _task(tmp_path, monkeypatch, mode="C"):
    return _grid(tmp_path, monkeypatch)[0].pending([mode])[0]


def test_successful_run_records_settings_tokens_and_cost(provider, tmp_path, monkeypatch):
    record = execute_run(_task(tmp_path, monkeypatch))
    assert record["status"] == "success" and record["llm_outcome"] == gemini.VALID
    assert record["llm_settings"] == {"model": "gemini-3.5-flash-lite", "temperature": 0.0, "fallback_enabled": False, "cache_enabled": False}
    assert record["provider_calls"] == provider.calls and record["failed_calls"] == 0 and record["fallback_used"] is False
    assert record["cost_usd"] == pytest.approx(provider.calls * (1000 * 0.30 + 200 * 2.50) / 1e6)


def test_transient_errors_are_counted_but_do_not_spoil_a_finished_run(provider, tmp_path, monkeypatch):
    def script(n):
        if n in (0, 1, 3):
            raise ProviderDown(503)
        return _reply(SCALERS[n % 4])
    provider.script = script
    record = execute_run(_task(tmp_path, monkeypatch))
    assert record["llm_outcome"] == gemini.VALID and record["failed_calls"] == 3
    assert record["provider_calls"] == provider.calls


def test_run_cut_short_by_provider_is_not_an_llm_success(provider, tmp_path, monkeypatch):
    def script(n):
        if n == 0:
            return _reply("standard")
        raise ProviderDown(503)
    provider.script = script
    record = execute_run(_task(tmp_path, monkeypatch))
    assert record["test_primary"] is not None          # skor kayıtta kalır
    assert record["status"] == "failed" and record["llm_outcome"] == gemini.PROVIDER_ERROR
    assert record["failed_calls"] == gemini.MAX_RETRIES + 1 and record["last_error_code"] == 503


def test_invalid_reply_is_the_llms_own_failure(provider, tmp_path, monkeypatch):
    provider.script = lambda n: _reply("standard") if n == 0 else SimpleNamespace(text="bozuk", usage_metadata=None)
    record = execute_run(_task(tmp_path, monkeypatch))
    assert record["status"] == "success" and record["llm_outcome"] == gemini.VALID and record["llm_stop_reason"] == "invalid_output"
    provider.calls, provider.script = 0, lambda n: SimpleNamespace(text="bozuk", usage_metadata=None)
    assert execute_run(_task(tmp_path, monkeypatch))["llm_outcome"] == gemini.INVALID_OUTPUT


def test_fallback_run_is_never_a_success():
    record = {"status": "success", "failed_calls": 0}
    assert gemini.label_outcome(record, stop_reason=None, fallback_used=True) == gemini.FALLBACK


@pytest.mark.parametrize("name, value", [
    ("LLM_MODEL", "gemini-3.5-flash"), ("LLM_TEMPERATURE", "0.7"), ("LLM_MAX_RETRIES", "2"), ("LLM_CACHE_PATH", "onbellek.db"),
])
def test_wrong_settings_make_no_call(provider, tmp_path, monkeypatch, name, value):
    monkeypatch.setenv(name, str(tmp_path / value) if name == "LLM_CACHE_PATH" else value)
    record = execute_run(_task(tmp_path, monkeypatch))
    assert record["status"] == "failed" and "protokol ayarlarında değil" in record["error"]
    assert provider.calls == 0


def test_blocks_run_seed_by_seed_and_d_waits_for_c(provider, tmp_path, monkeypatch):
    grid, order = _grid(tmp_path, monkeypatch, seeds=(42, 123))
    assert grid.run_blocks() is None
    assert [s for s, _, _ in order] == [42] * 16 + [123] * 16
    for seed in (42, 123):
        modes = [m for s, m, _ in order if s == seed]
        assert modes[-4:] == ["D"] * 4 and "D" not in modes[:-4]
    assert grid.budget.calls(grid.records()) == provider.calls
    order.clear()
    assert grid.run_blocks() is None and order == []


def test_provider_failure_is_retried_once_before_d_and_archived(provider, tmp_path, monkeypatch):
    """İlk C koşusu düşer, yinelemede başarılı olur; ilk kaydın çağrıları bütçede kalır."""
    def script(n):
        if n < gemini.MAX_RETRIES + 1:
            raise ProviderDown(503)
        return _reply(SCALERS[n % 4])
    provider.script = script
    grid, order = _grid(tmp_path, monkeypatch)
    assert grid.run_blocks() is None
    c_runs = [name for _, m, name in order if m == "C"]
    assert c_runs == ["k1", "k2", "r1", "r2", "k1"] and [m for _, m, _ in order][-4:] == ["D"] * 4
    record = grid.load("k1", 7, "C")
    assert record["llm_outcome"] == gemini.VALID and record["previous_failures"][0]["failed_calls"] == 5
    assert (grid.out_dir / "hatali_kosular" / "k1__s7__C.json").is_file()
    assert grid.budget.calls(grid.records()) == provider.calls


@pytest.mark.parametrize("code", [401, 429, 404])
def test_auth_quota_and_request_errors_stop_the_grid(provider, tmp_path, monkeypatch, code):
    provider.script = _fail(code)
    grid, order = _grid(tmp_path, monkeypatch)
    assert str(code) in grid.run_blocks()
    assert [m for _, m, _ in order].count("C") == 1


def test_consecutive_outage_stops_the_grid(provider, tmp_path, monkeypatch):
    provider.script = _fail(503)
    grid, order = _grid(tmp_path, monkeypatch)
    assert "art arda 3" in grid.run_blocks()
    assert provider.calls == 3 * (gemini.MAX_RETRIES + 1)


def test_call_cap_includes_prior_calls_and_is_never_exceeded(provider, tmp_path, monkeypatch):
    grid, order = _grid(tmp_path, monkeypatch, seeds=(42, 123, 456), max_calls=140, prior_calls=11)
    assert "çağrı" in grid.run_blocks()
    assert grid.budget.calls(grid.records()) == provider.calls + 11 <= 140


def test_new_block_needs_its_full_error_free_cost(provider, tmp_path, monkeypatch):
    grid, order = _grid(tmp_path, monkeypatch, max_calls=110, prior_calls=11)
    assert "yeni blok" in grid.run_blocks()
    assert order == [] and provider.calls == 0


def test_addendum_states_the_settings_used_by_the_runner():
    text = gemini.ADDENDUM_PATH.read_text(encoding="utf-8")
    for expected in (gemini.MODEL, "LLM_MAX_RETRIES=4", "En çok 500", "En çok 1 USD", "0,30 USD", "2,50 USD", "en çok 30 çağrı",
                     "42 → 123 → 456 → 789 → 2024"):
        assert expected in text


def test_budget_reserves_cost_of_the_most_expensive_run():
    budget = gemini.Budget(500, max_usd=1.0, prior_usd=0.5)
    assert budget.blocks_run([{"provider_calls": 1, "cost_usd": 0.2}], 15) is None
    assert "maliyet" in budget.blocks_run([{"provider_calls": 1, "cost_usd": 0.3}], 15)
    retried = {"provider_calls": 1, "cost_usd": 0.1, "previous_failures": [{"provider_calls": 5, "cost_usd": 0.2}]}
    assert budget.calls([retried]) == 6 and budget.usd([retried]) == pytest.approx(0.8)


def test_provider_failed_source_is_kept_out_of_memory():
    record = {"dataset": "kaynak", "csv_sha256": "h2", "seed": 7, "mode": "C", "llm_outcome": gemini.PROVIDER_ERROR}
    assert select_sources([record], "hedef", "h1", 7) == []


OK = ["--client", "gemini", "--confirm-cost", "--max-total-calls", "500", "--prior-calls", "11", "--workers", "1"]


@pytest.mark.parametrize("change", [
    ["--max-total-calls", "501"], ["--max-total-usd", "2"], ["--workers", "3"], ["--retry-failed"],
    ["--datasets", "colic"], ["--modes", "C"], ["--smoke"], ["--prior-calls", "-1"],
])
def test_gemini_arguments_outside_the_addendum_are_rejected(change):
    assert parse_args(OK).prior_calls == 11
    with pytest.raises(SystemExit):
        parse_args(OK + change)


def test_addendum_must_be_locked_and_name_the_source_code(tmp_path, monkeypatch):
    from experiments.protocol import lock_protocol

    text, lock = tmp_path / "ek.md", tmp_path / "kilit.json"
    text.write_text("src: abc", encoding="utf-8")
    monkeypatch.setattr(gemini, "ADDENDUM_PATH", text)
    monkeypatch.setattr(gemini, "ADDENDUM_LOCK", lock)
    with pytest.raises(ProtocolError, match="kilitli değil"):
        gemini.verify_addendum("abc")
    entry = lock_protocol("test", text, lock)
    assert gemini.verify_addendum("abc") == entry["sha256"]
    with pytest.raises(ProtocolError, match="özeti"):
        gemini.verify_addendum("başka")


def test_token_tracker_counts_failures():
    usage = clients.TokenUsage()
    usage.add_failure(ProviderDown(503))
    usage.add_failure(TimeoutError())
    assert usage.failures == [503, "TimeoutError"] and usage.last_call_failed


def _gemini_results(path, **kwargs):
    import pandas as pd

    write_results(path, **kwargs)
    results = pd.read_csv(path / "results.csv")
    results["client"] = "gemini"
    loop = results["mode"].isin(["C", "D"])
    results["llm_outcome"] = pd.Series(gemini.VALID, index=results.index).where(loop)
    failed = loop & (results["status"] == "failed")
    results.loc[failed, "llm_outcome"] = gemini.PROVIDER_ERROR
    results.to_csv(path / "results.csv", index=False)
    config = json.loads((path / "config.json").read_text())
    config.update(client="gemini", gemini=gemini.settings())
    (path / "config.json").write_text(json.dumps(config))
    return path


def test_analysis_uses_only_complete_blocks(tmp_path):
    path = _gemini_results(tmp_path / "in", drop=[("r4", 5, "D")], fail=[("k0", 1, "C")])
    result = analyze(path, tmp_path / "docs")
    assert result["llm"]["complete_blocks"] == [1, 2, 3, 4] and result["llm"]["incomplete_blocks"] == [5]
    assert result["planned_runs"] == 160 and result["h1"]["decision"] == "desteklendi"
    k0 = next(e for e in result["h1"]["comparisons"][0]["effects"] if e["dataset"] == "k0")
    assert k0["seeds"] == 3                         # sağlayıcı hatalı tohum eşleştirilmez
    assert result["llm"]["provider_errors_by_dataset"] == {"k0": 1}
    assert (tmp_path / "docs" / "sonuclar_gemini.md").is_file() and not (tmp_path / "docs" / "sonuclar.md").exists()


def test_fewer_than_three_blocks_give_no_decision(tmp_path):
    path = _gemini_results(tmp_path / "in", drop=[("k0", s, "D") for s in (3, 4, 5)])
    result = analyze(path, tmp_path / "docs")
    assert result["h1"]["decision"] == result["h2"]["decision"] == TOO_FEW_BLOCKS


def test_second_version_does_not_overwrite_the_first_report(tmp_path):
    analyze(write_results(tmp_path / "rule_based_v2"), tmp_path / "docs")
    assert (tmp_path / "docs" / "sonuclar_rule_based_v2.md").is_file() and not (tmp_path / "docs" / "sonuclar.md").exists()
