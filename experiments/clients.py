"""
Deney kolları için strateji istemcileri.

  stub        Sabit aday listesi; yalnızca duman testi.
  rule_based  Geri bildirimi kullanan deterministik politika (LLM değil).
  gemini      Gerçek ve ücretli LLM; yalnızca --confirm-cost ile.
"""

from __future__ import annotations

from dataclasses import replace

CLIENT_NAMES = ("stub", "rule_based", "gemini")


class ClientUnavailable(RuntimeError):
    """İstenen istemci bu ortamda kullanılamıyor."""


class TokenUsage:
    """Gemini yanıtlarındaki usage_metadata değerlerini toplar."""

    def __init__(self) -> None:
        self.prompt_tokens = 0
        self.output_tokens = 0
        self.total_tokens = 0
        self.responses = 0

    def add(self, response) -> None:
        usage = getattr(response, "usage_metadata", None)
        self.responses += 1
        if usage is None:
            return
        self.prompt_tokens += int(getattr(usage, "prompt_token_count", 0) or 0)
        # Düşünme token'ları da çıktı olarak ücretlendirilir.
        self.output_tokens += int(getattr(usage, "candidates_token_count", 0) or 0)
        self.output_tokens += int(getattr(usage, "thoughts_token_count", 0) or 0)
        self.total_tokens += int(getattr(usage, "total_token_count", 0) or 0)

    def to_dict(self) -> dict:
        return dict(vars(self))


def track_tokens(client) -> TokenUsage:
    """İstemcinin SDK çağrısını, davranışını değiştirmeden sayaçla sarar."""
    usage = TokenUsage()
    models = client._client.models
    original = models.generate_content

    def _wrapped(*args, **kwargs):
        response = original(*args, **kwargs)
        usage.add(response)
        return response

    models.generate_content = _wrapped
    return usage


def create_client(name: str, *, confirm_cost: bool = False):
    """(istemci, TokenUsage | None) döndürür."""
    from src import llm_client

    if name == "stub":
        return llm_client.StubLLMClient(), None
    if name == "rule_based":
        cls = getattr(llm_client, "RuleBasedStrategyClient", None)
        if cls is None:
            raise ClientUnavailable("src/llm_client.py içinde RuleBasedStrategyClient yok; önce birleştirilmeli.")
        return cls(), None
    if name == "gemini":
        if not confirm_cost:
            raise ClientUnavailable("Gemini ücretlidir; --confirm-cost olmadan başlatılmaz.")
        config = llm_client.LLMConfig.from_env()
        if config.provider != "gemini" or not config.api_key:
            raise ClientUnavailable("Ortamda LLM_PROVIDER=gemini ve LLM_API_KEY tanımlı olmalı.")
        # Yedek istemci kapalı: LLM ve sabit liste sonuçları karışmamalı.
        client = llm_client.GeminiLLMClient(replace(config, fallback_enabled=False))
        return client, track_tokens(client)
    raise ClientUnavailable(f"Bilinmeyen istemci: {name!r}. Seçenekler: {', '.join(CLIENT_NAMES)}")
