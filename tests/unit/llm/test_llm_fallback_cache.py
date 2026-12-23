"""
Fallback, tekrarlanabilirlik (temperature/seed), önbellek ve token izleme testleri.
Gerçek API çağrısı YOK — SDK nesneleri sahtedir; iki sağlayıcı da aynı sözleşmeyle sınanır.
"""

import json
import sqlite3
import threading
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import pytest

from src.llm_client import (
    GeminiLLMClient,
    LLMConfig,
    LLMConfigurationError,
    OpenAILLMClient,
    RuleBasedStrategyClient,
    _ResponseCache,
)

_STRATEGY = {
    "imputation_numeric": "knn", "imputation_categorical": "constant",
    "scaling_method": "minmax", "encoding_method": "onehot",
    "outlier_handling": "clip", "feature_selection": "none",
}
_VALID   = json.dumps({**_STRATEGY, "rationale": "because"})
_PROFILE = {"numeric_column_count": 4, "categorical_column_count": 1, "total_missing_pct": 2.0}
_SECRET  = "sk-cok-gizli-anahtar"


class _Transient(Exception):
    pass


class _Auth(Exception):
    code = 401


class _Unused(Exception):
    pass


def _client(provider, replies, tmp_path=None, **cfg):
    """Sahte SDK'lı istemci; replies öğeleri metin veya istisnadır."""
    config = LLMConfig(
        provider=provider, model="m-1", api_key=_SECRET, max_retries=cfg.pop("max_retries", 0),
        cache_path=str(tmp_path / "cache.db") if tmp_path else "", **cfg,
    )
    def _wrap(reply):
        if isinstance(reply, Exception):
            return reply
        return SimpleNamespace(
            text=reply,
            usage_metadata=SimpleNamespace(prompt_token_count=100, candidates_token_count=20,
                                           thoughts_token_count=5),
            choices=[SimpleNamespace(message=SimpleNamespace(content=reply))],
            usage=SimpleNamespace(prompt_tokens=100, completion_tokens=25),
        )

    if provider == "openai":
        client = object.__new__(OpenAILLMClient)
        client._openai = SimpleNamespace(
            AuthenticationError=_Auth, APITimeoutError=_Transient, RateLimitError=_Unused,
            InternalServerError=_Unused, APIConnectionError=_Unused,
        )
        client._client = MagicMock()
        client.api = client._client.chat.completions.create
        client.sent = lambda i=-1: client.api.call_args_list[i].kwargs
        client.prompt = lambda i=-1: client.sent(i)["messages"][1]["content"]
    else:
        client = object.__new__(GeminiLLMClient)
        client._errors = SimpleNamespace(ClientError=_Auth, ServerError=_Transient)
        client._types  = SimpleNamespace(GenerateContentConfig=lambda **kw: kw)
        client._client = MagicMock()
        client._model  = "m-1"
        client.api = client._client.models.generate_content
        client.sent = lambda i=-1: client.api.call_args_list[i].kwargs["config"]
        client.prompt = lambda i=-1: client.api.call_args_list[i].kwargs["contents"]
    client.api.side_effect = [_wrap(r) for r in replies]
    client._config   = config
    client._fallback = RuleBasedStrategyClient() if config.fallback_enabled else None
    client._tls      = threading.local()
    client._cache    = _ResponseCache.from_config(config)
    client.begin_session(15)
    return client


def _ask(client, attempt=1, tried=(), feedback=None):
    with patch("time.sleep"):
        return client.suggest_strategy(_PROFILE, "classification", set(tried), attempt, feedback=feedback)


@pytest.fixture(params=["openai", "gemini"])
def provider(request):
    return request.param


# ---------------------------------------------------------------------------
# Fallback (#12)
# ---------------------------------------------------------------------------

class TestFallback:
    def test_unresponsive_provider_falls_back_and_receives_feedback(self, provider):
        client   = _client(provider, [_Transient(), _Transient()], max_retries=1)
        feedback = {"profile": {"numeric_features": 4, "skewed_numeric_columns": 4}, "history": []}
        result   = _ask(client, feedback=feedback)
        # Çarpık profil → robust: fallback'in geri bildirimi gördüğünü kanıtlar.
        assert result["scaling_method"] == "robust"
        assert client.last_call_used_fallback is True
        assert client.last_rationale.startswith("[FALLBACK")
        assert client.session_provider_calls == 2

        _ask(client, attempt=2, feedback=feedback)
        assert client.api.call_count == 2  # sağlayıcı oturum boyunca yeniden denenmez

    def test_invalid_output_retried_once_with_correction_note(self, provider):
        client = _client(provider, ["bozuk", _VALID])
        assert _ask(client) == _STRATEGY
        assert client.last_call_used_fallback is False
        assert client.fallback_activated is False
        assert client.session_provider_calls == 2
        assert "rejected" not in client.prompt(0) and "rejected" in client.prompt(1)

    def test_invalid_twice_uses_fallback_only_for_that_attempt(self, provider):
        client = _client(provider, ["bozuk", "{}", _VALID])
        assert _ask(client) is not None
        assert client.last_call_used_fallback is True
        assert client.session_provider_calls == 2

        assert _ask(client, attempt=2) == _STRATEGY  # sağlayıcı yeniden kullanılır
        assert client.last_call_used_fallback is False
        assert client.fallback_activated is True     # oturum düzeyi bilgi korunur

    def test_disabled_keeps_previous_behaviour(self, provider):
        client = _client(provider, ["bozuk", _VALID], fallback_enabled=False)
        assert _ask(client) is None
        assert client.session_provider_calls == 1  # geçersiz çıktı yinelenmez

        client = _client(provider, [_Transient()], fallback_enabled=False)
        assert _ask(client) is None
        assert client.fallback_activated is False

    def test_auth_error_never_falls_back(self, provider):
        client = _client(provider, [_Auth()])
        with pytest.raises(LLMConfigurationError):
            _ask(client)
        assert client.fallback_activated is False

    def test_missing_key_stays_configuration_error(self, provider, monkeypatch):
        monkeypatch.setenv("LLM_PROVIDER", provider)
        monkeypatch.delenv("LLM_API_KEY", raising=False)
        with pytest.raises(LLMConfigurationError, match="LLM_API_KEY"):
            LLMConfig.from_env()

    def test_budget_blocks_invalid_retry_without_fallback(self, provider):
        client = _client(provider, ["bozuk", _VALID])
        client.begin_session(1)
        assert _ask(client) is None
        assert client.budget_exhausted is True
        assert client.fallback_activated is False

    def test_unhashable_field_value_is_invalid_not_crash(self, provider):
        client = _client(provider, [json.dumps({**_STRATEGY, "scaling_method": ["robust"]}), _VALID])
        assert _ask(client) == _STRATEGY


# ---------------------------------------------------------------------------
# Temperature / seed (#13)
# ---------------------------------------------------------------------------

class TestSampling:
    def test_env_defaults_and_validation(self, monkeypatch):
        for name in ("LLM_TEMPERATURE", "LLM_SEED", "LLM_CACHE_PATH"):
            monkeypatch.delenv(name, raising=False)
        cfg = LLMConfig.from_env()
        assert (cfg.temperature, cfg.seed, cfg.cache_path) == (0.0, None, "")
        monkeypatch.setenv("LLM_TEMPERATURE", "0.4")
        monkeypatch.setenv("LLM_SEED", "7")
        cfg = LLMConfig.from_env()
        assert (cfg.temperature, cfg.seed) == (0.4, 7)
        for bad in ("abc", "-1", "3", "nan"):
            monkeypatch.setenv("LLM_TEMPERATURE", bad)
            with pytest.raises(LLMConfigurationError, match="LLM_TEMPERATURE"):
                LLMConfig.from_env()

    def test_temperature_and_seed_are_sent(self, provider):
        client = _client(provider, [_VALID, _VALID])
        _ask(client)
        assert client.sent()["temperature"] == 0.0
        assert "seed" not in client.sent()
        client.set_seed(123)
        client.begin_session(15)  # oturum sıfırlaması tohumu silmez
        _ask(client, attempt=2)
        assert client.sent()["seed"] == 123
        assert client.reproducibility_info["seed"] == 123
        assert _SECRET not in json.dumps(client.reproducibility_info)

    def test_research_call_uses_configured_temperature(self):
        intent = json.dumps({"task_type": "classification", "keywords": ["heart"]})
        client = _client("gemini", [intent])
        assert client.extract_research_intent("heart")["task_type"] == "classification"
        assert client.sent()["temperature"] == 0.0


# ---------------------------------------------------------------------------
# Önbellek ve token kullanımı
# ---------------------------------------------------------------------------

class TestCacheAndUsage:
    def test_hit_skips_provider_and_budget(self, provider, tmp_path):
        assert _ask(_client(provider, [_VALID], tmp_path)) == _STRATEGY
        second = _client(provider, [], tmp_path)  # yeni istemci: kalıcılık
        second.begin_session(0)
        assert _ask(second) == _STRATEGY
        assert second.api.call_count == 0
        assert (second.session_provider_calls, second.session_cache_hits) == (0, 1)
        assert second.session_usage == []
        assert second.last_rationale == "because"
        assert second.budget_exhausted is False

    @pytest.mark.parametrize("change", ["temperature", "seed", "model", "prompt"])
    def test_key_covers_every_input(self, provider, tmp_path, change):
        _ask(_client(provider, [_VALID], tmp_path))
        other = _client(provider, [_VALID], tmp_path, **({"temperature": 0.5} if change == "temperature" else {}))
        if change == "seed":
            other.set_seed(9)
        if change == "model":
            other._config.model = other._model = "m-2"
        _ask(other, attempt=2 if change == "prompt" else 1)
        assert (other.session_provider_calls, other.session_cache_hits) == (1, 0)

    def test_no_secret_or_prompt_in_cache_file(self, provider, tmp_path):
        _ask(_client(provider, [_VALID], tmp_path))
        raw = (tmp_path / "cache.db").read_bytes()
        assert _SECRET.encode() not in raw
        assert b"Dataset profile" not in raw

    def test_invalid_and_fallback_results_are_not_cached(self, provider, tmp_path):
        _ask(_client(provider, ["bozuk", "bozuk"], tmp_path))
        with sqlite3.connect(tmp_path / "cache.db") as conn:
            assert conn.execute("SELECT COUNT(*) FROM llm_response_cache").fetchone()[0] == 0

    def test_research_cache(self, tmp_path):
        intent = json.dumps({"task_type": "classification", "keywords": ["heart"]})
        _client("gemini", [intent], tmp_path).extract_research_intent("heart")
        second = _client("gemini", [], tmp_path)
        assert second.extract_research_intent("heart")["keywords"] == ["heart"]
        assert (second.session_provider_calls, second.session_cache_hits) == (0, 1)

    def test_token_usage_recorded_per_call(self, provider):
        client = _client(provider, ["bozuk", _VALID])
        _ask(client)
        # Geçersiz yanıt da faturalandırılır; ikisi de kaydedilir.
        assert client.session_usage == [
            {"call": n, "purpose": "strategy", "prompt_tokens": 100, "completion_tokens": 25}
            for n in (1, 2)
        ]
        client.begin_session(15)
        assert client.session_usage == []

    def test_unwritable_cache_is_configuration_error(self, tmp_path):
        with pytest.raises(LLMConfigurationError, match="LLM_CACHE_PATH"):
            _ResponseCache.from_config(LLMConfig(cache_path=str(tmp_path / "yok" / "c.db")))
