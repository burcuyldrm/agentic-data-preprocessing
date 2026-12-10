"""
FR-07 — LLM strateji öneri arayüzü.

OpenAI-uyumlu sağlayıcı adaptörü ve ortam değişkeni yapılandırması.
Araştırma ajanı için doğal dil niyet çıkarma (extract_research_intent) eklendi.

Varsayılan çalışma modu stub kalır (LLM_PROVIDER ayarlanmadıkça).
"""

from __future__ import annotations

import json
import logging
import os
import threading
import time
from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Optional

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Geçerli strateji değerleri — src/evaluation/metrics.py ile senkron
# ---------------------------------------------------------------------------

VALID_IMPUTATION_NUMERIC     = {"mean", "median", "knn"}
VALID_IMPUTATION_CATEGORICAL = {"most_frequent", "constant"}
VALID_SCALING_METHOD         = {"standard", "robust", "minmax", "none"}
VALID_ENCODING_METHOD        = {"onehot"}
VALID_OUTLIER_HANDLING       = {"clip", "remove", "none"}
VALID_FEATURE_SELECTION      = {"none", "variance_threshold", "selectkbest"}

_REQUIRED_STRATEGY_FIELDS = frozenset({
    "imputation_numeric",
    "imputation_categorical",
    "scaling_method",
    "encoding_method",
    "outlier_handling",
    "feature_selection",
})

_FIELD_VALIDATORS: dict[str, set] = {
    "imputation_numeric":     VALID_IMPUTATION_NUMERIC,
    "imputation_categorical": VALID_IMPUTATION_CATEGORICAL,
    "scaling_method":         VALID_SCALING_METHOD,
    "encoding_method":        VALID_ENCODING_METHOD,
    "outlier_handling":       VALID_OUTLIER_HANDLING,
    "feature_selection":      VALID_FEATURE_SELECTION,
}


# ---------------------------------------------------------------------------
# İstisna
# ---------------------------------------------------------------------------

class LLMConfigurationError(Exception):
    """LLM istemcisi yapılandırma hatası."""


# ---------------------------------------------------------------------------
# Soyut arayüz
# ---------------------------------------------------------------------------

class LLMClient(ABC):
    """LLM arka ucundan bağımsız strateji öneri arayüzü."""

    @abstractmethod
    def suggest_strategy(
        self,
        profile_summary: dict,
        task_type: str,
        tried_signatures: set[str],
        attempt_number: int,
    ) -> Optional[dict]:
        """
        Veri profili ve daha önce denenen stratejiler baz alınarak
        yeni bir önişleme stratejisi önerir.

        Returns:
            Strateji parametreleri dict'i veya None (öneri tükenirse).
        """

    # -- AI-03 oturum yönetimi (varsayılan no-op; stub uyumlu) ----------------

    def begin_session(self, budget: int) -> None:
        """Her analiz çalıştırması başında çağrılır; oturum sayacını sıfırlar."""

    @property
    def session_provider_calls(self) -> int:
        """Mevcut oturumda yapılan gerçek sağlayıcı API çağrısı sayısı."""
        return 0

    @property
    def budget_exhausted(self) -> bool:
        """Çağrı bütçesi tükendiğinde True; stub için her zaman False."""
        return False

    def extract_research_intent(self, query: str) -> Optional[dict]:
        """
        Doğal dil araştırma sorgusundan yapılandırılmış niyet parametreleri çıkarır.

        Returns:
            task_type, keywords, domain, row/feature sınırları içeren dict veya None.
            Stub ve varsayılan uygulama None döndürür; GeminiLLMClient gerçek çağrı yapar.
        """
        return None


# ---------------------------------------------------------------------------
# Deterministik stub — gerçek LLM YOK
# ---------------------------------------------------------------------------

# 6 sabit aday; sırayla önerilir.
_CANDIDATES: list[dict] = [
    {
        "imputation_numeric":     "median",
        "imputation_categorical": "most_frequent",
        "scaling_method":         "standard",
        "encoding_method":        "onehot",
        "outlier_handling":       "none",
        "feature_selection":      "none",
    },
    {
        "imputation_numeric":     "median",
        "imputation_categorical": "most_frequent",
        "scaling_method":         "robust",
        "encoding_method":        "onehot",
        "outlier_handling":       "none",
        "feature_selection":      "none",
    },
    {
        "imputation_numeric":     "mean",
        "imputation_categorical": "most_frequent",
        "scaling_method":         "standard",
        "encoding_method":        "onehot",
        "outlier_handling":       "none",
        "feature_selection":      "none",
    },
    {
        "imputation_numeric":     "median",
        "imputation_categorical": "most_frequent",
        "scaling_method":         "minmax",
        "encoding_method":        "onehot",
        "outlier_handling":       "none",
        "feature_selection":      "none",
    },
    {
        "imputation_numeric":     "knn",
        "imputation_categorical": "most_frequent",
        "scaling_method":         "robust",
        "encoding_method":        "onehot",
        "outlier_handling":       "none",
        "feature_selection":      "none",
    },
    {
        "imputation_numeric":     "median",
        "imputation_categorical": "most_frequent",
        "scaling_method":         "none",
        "encoding_method":        "onehot",
        "outlier_handling":       "none",
        "feature_selection":      "none",
    },
]


class StubLLMClient(LLMClient):
    """
    Deterministik, sıralı strateji önericisi.
    Testler ve geliştirme ortamı için vardır.
    6 sabit adayı denenmemiş ilk sırayla önerir; hepsi denenince None döner.
    """

    def suggest_strategy(
        self,
        profile_summary: dict,
        task_type: str,
        tried_signatures: set[str],
        attempt_number: int,
    ) -> Optional[dict]:
        from src.memory import compute_strategy_signature

        for candidate in _CANDIDATES:
            if compute_strategy_signature(candidate) not in tried_signatures:
                return dict(candidate)
        return None

    def extract_research_intent(self, query: str) -> Optional[dict]:
        """Sorgudan görev türü ve anahtar kelimeleri çıkarır (API çağrısı yapmaz)."""
        q = query.lower()
        regression_signals = (
            "price", "predict", "regress", "cost", "value", "amount",
            "salary", "wage", "income", "house", "housing", "stock",
        )
        task_type = "regression" if any(w in q for w in regression_signals) else "classification"

        _stopwords = frozenset({
            "find", "suitable", "tabular", "dataset", "data", "for",
            "the", "that", "with", "and", "based", "using", "from",
            "into", "about", "some", "this", "these", "good", "best",
            "real", "open", "source", "need", "want", "looking",
            "classification", "regression", "prediction", "predicting",
            "task", "machine", "learning", "model", "analysis",
        })
        words = [
            w for w in q.replace(",", " ").replace(".", " ").split()
            if len(w) > 3 and w not in _stopwords
        ][:5]
        if not words:
            words = [w for w in q.split() if len(w) > 2][:3]

        return {
            "task_type":          task_type,
            "keywords":           words or [query[:20]],
            "domain":             None,
            "row_count_min":      None,
            "row_count_max":      None,
            "feature_count_min":  None,
            "feature_count_max":  None,
            "target_description": None,
        }


# ---------------------------------------------------------------------------
# Yapılandırma
# ---------------------------------------------------------------------------

@dataclass
class LLMConfig:
    """LLM sağlayıcı yapılandırması."""
    provider:         str   = "stub"
    model:            str   = "gpt-4o-mini"
    api_key:          str   = ""
    base_url:         str   = ""
    timeout_seconds:  float = 30.0
    max_retries:      int   = 2
    fallback_enabled: bool  = False

    @classmethod
    def from_env(cls) -> "LLMConfig":
        provider = os.environ.get("LLM_PROVIDER", "stub").lower().strip()
        model    = os.environ.get("LLM_MODEL", "gpt-4o-mini").strip()
        api_key  = os.environ.get("LLM_API_KEY", "").strip()
        base_url = os.environ.get("LLM_BASE_URL", "").strip()

        raw_timeout = os.environ.get("LLM_TIMEOUT_SECONDS", "30.0")
        try:
            timeout_seconds = float(raw_timeout)
            if timeout_seconds <= 0:
                raise ValueError("non-positive")
        except (ValueError, TypeError):
            raise LLMConfigurationError(
                f"LLM_TIMEOUT_SECONDS geçersiz: {raw_timeout!r}. Pozitif sayı bekleniyor."
            )

        raw_retries = os.environ.get("LLM_MAX_RETRIES", "2")
        try:
            max_retries = int(raw_retries)
            if max_retries < 0:
                raise ValueError("negative")
        except (ValueError, TypeError):
            raise LLMConfigurationError(
                f"LLM_MAX_RETRIES geçersiz: {raw_retries!r}. Negatif olmayan tam sayı bekleniyor."
            )

        raw_fallback     = os.environ.get("LLM_FALLBACK_ENABLED", "false").lower().strip()
        fallback_enabled = raw_fallback in ("1", "true", "yes")

        if provider in ("openai", "gemini") and not api_key:
            raise LLMConfigurationError(
                f"LLM_PROVIDER={provider} seçildi ancak LLM_API_KEY ayarlanmadı."
            )

        return cls(
            provider=provider,
            model=model,
            api_key=api_key,
            base_url=base_url,
            timeout_seconds=timeout_seconds,
            max_retries=max_retries,
            fallback_enabled=fallback_enabled,
        )


# ---------------------------------------------------------------------------
# Prompt yardımcıları
# ---------------------------------------------------------------------------

_SYSTEM_PROMPT = (
    "You are a machine learning preprocessing expert.\n"
    "Given a dataset profile summary and previously tried strategies, "
    "suggest a new preprocessing strategy.\n"
    "Reply with ONLY valid JSON matching this exact schema:\n"
    "{\n"
    '  "imputation_numeric":     "mean" | "median" | "knn",\n'
    '  "imputation_categorical": "most_frequent" | "constant",\n'
    '  "scaling_method":         "standard" | "robust" | "minmax" | "none",\n'
    '  "encoding_method":        "onehot",\n'
    '  "outlier_handling":       "clip" | "remove" | "none",\n'
    '  "feature_selection":      "none" | "variance_threshold" | "selectkbest"\n'
    "}\n"
    "No explanation. No markdown. No extra keys. JSON only."
)


def _build_prompt(
    profile_summary: dict,
    task_type: str,
    tried_signatures: set[str],
    attempt_number: int,
) -> str:
    """Profile stats sadece — ham veri yok."""
    tried_list = sorted(tried_signatures)
    tried_str  = "\n".join(f"  - {s}" for s in tried_list) if tried_list else "  (none)"
    return (
        f"Dataset profile:\n"
        f"  numeric_column_count: {profile_summary.get('numeric_column_count', 0)}\n"
        f"  categorical_column_count: {profile_summary.get('categorical_column_count', 0)}\n"
        f"  total_missing_pct: {profile_summary.get('total_missing_pct', 0.0):.2f}\n"
        f"  problem_type: {task_type}\n\n"
        f"Attempt number: {attempt_number}\n\n"
        f"Previously tried strategy signatures (do NOT repeat):\n{tried_str}\n\n"
        f"Suggest a new preprocessing strategy different from all above."
    )


def _parse_and_validate_strategy(raw: str) -> Optional[dict]:
    """JSON ayrıştır, alanları doğrula, bilinmeyen anahtarları çıkar."""
    if not raw or not raw.strip():
        logger.warning("LLM boş yanıt döndürdü.")
        return None
    try:
        parsed = json.loads(raw.strip())
    except json.JSONDecodeError as exc:
        logger.warning("LLM yanıtı JSON ayrıştırılamadı: %s", exc)
        return None
    if not isinstance(parsed, dict):
        logger.warning("LLM yanıtı dict değil: %s", type(parsed).__name__)
        return None
    missing = _REQUIRED_STRATEGY_FIELDS - parsed.keys()
    if missing:
        logger.warning("LLM yanıtında eksik alanlar: %s", sorted(missing))
        return None
    unknown = parsed.keys() - _REQUIRED_STRATEGY_FIELDS
    if unknown:
        logger.warning("LLM yanıtında bilinmeyen anahtarlar: %s", sorted(unknown))
        return None
    for field_name, valid_values in _FIELD_VALIDATORS.items():
        val = parsed.get(field_name)
        if val not in valid_values:
            logger.warning(
                "LLM yanıtında geçersiz değer: %s=%r (geçerliler: %s)",
                field_name, val, valid_values,
            )
            return None
    return {k: parsed[k] for k in _REQUIRED_STRATEGY_FIELDS}


def _get_retry_after(exc: Exception) -> Optional[float]:
    """Hata nesnesinden Retry-After süresini (saniye) çıkar."""
    for attr in ("retry_after", "headers"):
        val = getattr(exc, attr, None)
        if val is None:
            continue
        if isinstance(val, (int, float)):
            return float(val)
        if hasattr(val, "get"):
            header = val.get("Retry-After") or val.get("retry-after")
            if header:
                try:
                    return float(header)
                except (ValueError, TypeError):
                    pass
    return None


# ---------------------------------------------------------------------------
# OpenAI istemcisi
# ---------------------------------------------------------------------------

class OpenAILLMClient(LLMClient):
    """
    OpenAI-uyumlu sağlayıcı adaptörü.

    - Üstel geri çekilmeli yeniden deneme (zaman aşımı, hız limiti, sunucu hatası)
    - Kimlik doğrulama hataları yeniden denenMEZ
    - Fallback: tükenince StubLLMClient'e düşme (isteğe bağlı)
    - API anahtarı günlüklere yazılmaz
    """

    def __init__(self, config: LLMConfig) -> None:
        try:
            import openai as _openai
        except ImportError as exc:
            raise LLMConfigurationError(
                "openai paketi bulunamadı. `pip install openai` çalıştırın."
            ) from exc

        self._config   = config
        self._openai   = _openai
        self._fallback = StubLLMClient() if config.fallback_enabled else None

        client_kwargs: dict = {
            "api_key":     config.api_key,
            "timeout":     config.timeout_seconds,
            "max_retries": 0,  # AI-03: her girişim bütçeden sayılır; SDK retry devre dışı
        }
        if config.base_url:
            client_kwargs["base_url"] = config.base_url

        self._client = _openai.OpenAI(**client_kwargs)

        # AI-03: thread-local session state (eş zamanlı çalıştırma güvenliği)
        self._tls = threading.local()

    def _tls_state(self):
        tls = self._tls
        if not hasattr(tls, "calls"):
            tls.calls       = 0
            tls.budget      = 15
            tls.exhausted   = False
            tls.stub_active = False
        return tls

    # -- AI-03 oturum yönetimi -------------------------------------------

    def begin_session(self, budget: int) -> None:
        """Her analiz çalıştırması başında çağrılır; tüm oturum durumunu sıfırlar."""
        s             = self._tls_state()
        s.calls       = 0
        s.budget      = budget
        s.exhausted   = False
        s.stub_active = False

    @property
    def session_provider_calls(self) -> int:
        return self._tls_state().calls

    @property
    def budget_exhausted(self) -> bool:
        return self._tls_state().exhausted

    # -- AI-02 fallback bilgisi ------------------------------------------

    @property
    def fallback_activated(self) -> bool:
        """True ise stub fallback'e geçilmiştir."""
        return self._tls_state().stub_active

    def suggest_strategy(
        self,
        profile_summary: dict,
        task_type: str,
        tried_signatures: set[str],
        attempt_number: int,
    ) -> Optional[dict]:
        s = self._tls_state()
        if s.stub_active and self._fallback is not None:
            return self._fallback.suggest_strategy(
                profile_summary, task_type, tried_signatures, attempt_number
            )

        prompt    = _build_prompt(profile_summary, task_type, tried_signatures, attempt_number)
        last_exc: Optional[Exception] = None
        delay     = 1.0

        for attempt in range(self._config.max_retries + 1):
            # AI-03: bütçe kontrolü — çağrıdan ÖNCE
            s = self._tls_state()
            if s.calls >= s.budget:
                s.exhausted = True
                logger.info(
                    "LLM çağrı bütçesi tükendi (%d/%d), çağrı engellendi.",
                    s.calls, s.budget,
                )
                break  # sleep yok — hemen çık

            # Sayacı SDK çağrısından hemen önce artır (AI-03 politikası)
            s.calls += 1

            try:
                response = self._client.chat.completions.create(
                    model=self._config.model,
                    messages=[
                        {"role": "system", "content": _SYSTEM_PROMPT},
                        {"role": "user",   "content": prompt},
                    ],
                    response_format={"type": "json_object"},
                    temperature=0.7,
                )
                raw    = response.choices[0].message.content or ""
                result = _parse_and_validate_strategy(raw)
                if result is not None:
                    return result
                logger.warning("LLM geçersiz strateji döndürdü (deneme %d).", attempt + 1)
                return None  # geçersiz yanıt yeniden denemeyi hak etmez

            except self._openai.AuthenticationError as exc:
                logger.error("LLM kimlik doğrulama hatası. API anahtarını kontrol edin.")
                raise LLMConfigurationError(
                    "LLM API anahtarı geçersiz veya eksik."
                ) from exc

            except (
                self._openai.APITimeoutError,
                self._openai.RateLimitError,
                self._openai.InternalServerError,
                self._openai.APIConnectionError,
            ) as exc:
                last_exc    = exc
                retry_after = _get_retry_after(exc)
                sleep_secs  = min(retry_after if retry_after else delay, 10.0)
                logger.warning(
                    "LLM geçici hata (deneme %d/%d): %s. %.1fs beklenecek.",
                    attempt + 1,
                    self._config.max_retries + 1,
                    type(exc).__name__,
                    sleep_secs,
                )
                if attempt < self._config.max_retries:
                    # Bir sonraki retry bütçeyi tüketecekse bekleme
                    if self._tls_state().calls >= self._tls_state().budget:
                        logger.info("Bütçe tükendi, retry backoff uygulanmıyor.")
                    else:
                        time.sleep(sleep_secs)
                    delay = min(delay * 2, 10.0)

            except Exception as exc:
                logger.error("LLM beklenmeyen hata: %s", type(exc).__name__)
                last_exc = exc
                break

        # Döngü sona erdi: bütçe mi tükendi yoksa retry bütçesi mi?
        if self._tls_state().exhausted:
            return None  # bütçe nedeniyle — fallback KULLANILMAZ

        logger.warning(
            "LLM %d denemeden sonra yanıt vermedi: %s",
            self._config.max_retries + 1,
            type(last_exc).__name__ if last_exc else "bilinmeyen hata",
        )
        if self._fallback is not None:
            logger.info("Fallback stub istemciye geçiliyor.")
            self._tls_state().stub_active = True
            return self._fallback.suggest_strategy(
                profile_summary, task_type, tried_signatures, attempt_number
            )
        return None


# ---------------------------------------------------------------------------
# Google Gemini istemcisi
# ---------------------------------------------------------------------------

_GEMINI_DEFAULT_MODEL = "models/gemini-3.5-flash"

_RESEARCH_INTENT_SYSTEM_PROMPT = (
    "You are a dataset discovery expert.\n"
    "Given a natural language research request, extract structured search parameters.\n"
    "Reply with ONLY valid JSON matching this exact schema:\n"
    "{\n"
    '  "task_type": "classification" | "regression",\n'
    '  "keywords": ["keyword1", "keyword2"],\n'
    '  "domain": "medical" | "finance" | "environmental" | "social" | "engineering" | "other" | null,\n'
    '  "row_count_min": integer | null,\n'
    '  "row_count_max": integer | null,\n'
    '  "feature_count_min": integer | null,\n'
    '  "feature_count_max": integer | null,\n'
    '  "target_description": string | null\n'
    "}\n"
    "keywords: 2-5 most relevant search terms (single words or compound).\n"
    "task_type: predict categories/labels=classification; predict numbers/amounts=regression.\n"
    "No explanation. No markdown. JSON only."
)


class GeminiLLMClient(LLMClient):
    """
    Google Gemini sağlayıcı adaptörü (google-genai SDK).

    - HttpRetryOptions(attempts=1) ile SDK otomatik tekrar denemesi devre dışı.
    - HttpOptions.timeout milisaniye cinsinden (int(seconds * 1000)).
    - Üstel geri çekilmeli uygulama seviyesi yeniden deneme (zaman aşımı, hız limiti, sunucu hatası).
    - Kimlik doğrulama hataları yeniden denenMEZ (401 / 403).
    - Fallback: tükenince StubLLMClient'e düşme (isteğe bağlı).
    - AI-03: thread-local oturum bütçesi; begin_session(budget) ile başlatılır.
    - extract_research_intent(): doğal dil sorgusundan yapılandırılmış niyet çıkarır.
    """

    def __init__(self, config: LLMConfig) -> None:
        try:
            import google.genai as _genai
            import google.genai.errors as _genai_errors
            import google.genai.types as _genai_types
        except ImportError as exc:
            raise LLMConfigurationError(
                "google-genai paketi bulunamadı. `pip install google-genai` çalıştırın."
            ) from exc

        self._config   = config
        self._genai    = _genai
        self._errors   = _genai_errors
        self._types    = _genai_types
        self._fallback = StubLLMClient() if config.fallback_enabled else None

        # LLM_MODEL ayarlanmamışsa OpenAI varsayılanı gelir; Gemini için kendi varsayılanını kullan
        self._model = (
            config.model
            if config.model and config.model != "gpt-4o-mini"
            else _GEMINI_DEFAULT_MODEL
        )

        # HttpOptions.timeout is in milliseconds.
        # HttpRetryOptions(attempts=1) explicitly disables SDK-level automatic
        # retries — without this, an HttpRetryOptions() with no arguments would
        # trigger up to _RETRY_ATTEMPTS=5 silent retries on 408/429/5xx, each
        # consuming a real network request that bypasses the AI-03 budget counter.
        self._client = _genai.Client(
            api_key=config.api_key,
            http_options=_genai_types.HttpOptions(
                timeout=int(config.timeout_seconds * 1000),
                retry_options=_genai_types.HttpRetryOptions(attempts=1),
            ),
        )

        # AI-03: thread-local session state (eş zamanlı çalıştırma güvenliği)
        self._tls = threading.local()

    def _tls_state(self):
        tls = self._tls
        if not hasattr(tls, "calls"):
            tls.calls       = 0
            tls.budget      = 15
            tls.exhausted   = False
            tls.stub_active = False
        return tls

    # -- AI-03 oturum yönetimi -------------------------------------------

    def begin_session(self, budget: int) -> None:
        s             = self._tls_state()
        s.calls       = 0
        s.budget      = budget
        s.exhausted   = False
        s.stub_active = False

    @property
    def session_provider_calls(self) -> int:
        return self._tls_state().calls

    @property
    def budget_exhausted(self) -> bool:
        return self._tls_state().exhausted

    @property
    def fallback_activated(self) -> bool:
        """True ise stub fallback'e geçilmiştir."""
        return self._tls_state().stub_active

    def _call_api(self, system_prompt: str, user_prompt: str) -> Optional[str]:
        """
        Bütçe kontrolü yaparak tek bir Gemini API çağrısı yapar (yeniden deneme yok).

        extract_research_intent() tarafından kullanılır.
        Bütçe tükenirse None döner ve exhausted bayrağını ayarlar.
        429 veya 5xx hatalarında None döner; 4xx auth hataları LLMConfigurationError fırlatır.
        """
        s = self._tls_state()
        if s.calls >= s.budget:
            s.exhausted = True
            logger.info(
                "Gemini çağrı bütçesi tükendi (%d/%d), çağrı engellendi.",
                s.calls, s.budget,
            )
            return None

        s.calls += 1
        try:
            response = self._client.models.generate_content(
                model=self._model,
                contents=user_prompt,
                config=self._types.GenerateContentConfig(
                    system_instruction=system_prompt,
                    response_mime_type="application/json",
                    temperature=0.7,
                ),
            )
            return response.text

        except self._errors.ClientError as exc:
            code = getattr(exc, "code", None) or getattr(exc, "status_code", None)
            if code in (401, 403):
                raise LLMConfigurationError(
                    "Gemini API anahtarı geçersiz veya eksik."
                ) from exc
            logger.warning("Gemini istemci hatası (kod=%s): %s", code, type(exc).__name__)
            return None

        except self._errors.ServerError as exc:
            logger.warning("Gemini sunucu hatası: %s", type(exc).__name__)
            return None

        except Exception as exc:
            logger.warning("Gemini beklenmeyen hata: %s", type(exc).__name__)
            return None

    def suggest_strategy(
        self,
        profile_summary: dict,
        task_type: str,
        tried_signatures: set[str],
        attempt_number: int,
    ) -> Optional[dict]:
        s = self._tls_state()
        if s.stub_active and self._fallback is not None:
            return self._fallback.suggest_strategy(
                profile_summary, task_type, tried_signatures, attempt_number
            )

        prompt    = _build_prompt(profile_summary, task_type, tried_signatures, attempt_number)
        last_exc: Optional[Exception] = None
        delay     = 1.0

        for attempt in range(self._config.max_retries + 1):
            # AI-03: bütçe kontrolü — çağrıdan ÖNCE
            s = self._tls_state()
            if s.calls >= s.budget:
                s.exhausted = True
                logger.info(
                    "LLM çağrı bütçesi tükendi (%d/%d), çağrı engellendi.",
                    s.calls, s.budget,
                )
                break

            # Sayacı SDK çağrısından hemen önce artır (AI-03 politikası)
            s.calls += 1

            try:
                response = self._client.models.generate_content(
                    model=self._model,
                    contents=prompt,
                    config=self._genai.types.GenerateContentConfig(
                        system_instruction=_SYSTEM_PROMPT,
                        response_mime_type="application/json",
                        temperature=0.7,
                    ),
                )
                raw    = response.text or ""
                result = _parse_and_validate_strategy(raw)
                if result is not None:
                    return result
                logger.warning("LLM geçersiz strateji döndürdü (deneme %d).", attempt + 1)
                return None  # geçersiz yanıt yeniden denemeyi hak etmez

            except self._errors.ClientError as exc:
                code = getattr(exc, "code", 0) or 0
                if code in (401, 403):
                    logger.error("LLM kimlik doğrulama hatası. API anahtarını kontrol edin.")
                    raise LLMConfigurationError(
                        "LLM API anahtarı geçersiz veya eksik."
                    ) from exc
                last_exc    = exc
                retry_after = _get_retry_after(exc)
                sleep_secs  = min(retry_after if retry_after else delay, 10.0)
                logger.warning(
                    "LLM geçici hata (deneme %d/%d): %s. %.1fs beklenecek.",
                    attempt + 1,
                    self._config.max_retries + 1,
                    type(exc).__name__,
                    sleep_secs,
                )
                if attempt < self._config.max_retries:
                    if self._tls_state().calls >= self._tls_state().budget:
                        logger.info("Bütçe tükendi, retry backoff uygulanmıyor.")
                    else:
                        time.sleep(sleep_secs)
                    delay = min(delay * 2, 10.0)

            except self._errors.ServerError as exc:
                last_exc    = exc
                retry_after = _get_retry_after(exc)
                sleep_secs  = min(retry_after if retry_after else delay, 10.0)
                logger.warning(
                    "LLM geçici hata (deneme %d/%d): %s. %.1fs beklenecek.",
                    attempt + 1,
                    self._config.max_retries + 1,
                    type(exc).__name__,
                    sleep_secs,
                )
                if attempt < self._config.max_retries:
                    if self._tls_state().calls >= self._tls_state().budget:
                        logger.info("Bütçe tükendi, retry backoff uygulanmıyor.")
                    else:
                        time.sleep(sleep_secs)
                    delay = min(delay * 2, 10.0)

            except Exception as exc:
                logger.error("LLM beklenmeyen hata: %s", type(exc).__name__)
                last_exc = exc
                break

        # Döngü sona erdi: bütçe mi tükendi yoksa retry bütçesi mi?
        if self._tls_state().exhausted:
            return None  # bütçe nedeniyle — fallback KULLANILMAZ

        logger.warning(
            "LLM %d denemeden sonra yanıt vermedi: %s",
            self._config.max_retries + 1,
            type(last_exc).__name__ if last_exc else "bilinmeyen hata",
        )
        if self._fallback is not None:
            logger.info("Fallback stub istemciye geçiliyor.")
            self._tls_state().stub_active = True
            return self._fallback.suggest_strategy(
                profile_summary, task_type, tried_signatures, attempt_number
            )
        return None

    def extract_research_intent(self, query: str) -> Optional[dict]:
        """
        Doğal dil araştırma sorgusundan yapılandırılmış niyet çıkarır.

        Bütçe tükenirse None döndürür; arayan StubLLMClient'e düşmelidir.
        """
        raw = self._call_api(_RESEARCH_INTENT_SYSTEM_PROMPT, query)
        if raw is None:
            return None
        try:
            parsed = json.loads(raw.strip())
        except json.JSONDecodeError:
            logger.warning("Gemini araştırma niyeti JSON ayrıştırılamadı.")
            return None
        if not isinstance(parsed, dict):
            return None
        if parsed.get("task_type") not in ("classification", "regression"):
            logger.warning("Gemini geçersiz task_type döndürdü: %r", parsed.get("task_type"))
            return None
        if not isinstance(parsed.get("keywords"), list) or not parsed["keywords"]:
            logger.warning("Gemini geçersiz keywords döndürdü.")
            return None
        return {
            "task_type":          parsed["task_type"],
            "keywords":           [str(k) for k in parsed["keywords"][:8]],
            "domain":             parsed.get("domain"),
            "row_count_min":      parsed.get("row_count_min"),
            "row_count_max":      parsed.get("row_count_max"),
            "feature_count_min":  parsed.get("feature_count_min"),
            "feature_count_max":  parsed.get("feature_count_max"),
            "target_description": parsed.get("target_description"),
        }


# ---------------------------------------------------------------------------
# Fabrika
# ---------------------------------------------------------------------------

def create_llm_client(config: Optional[LLMConfig] = None) -> LLMClient:
    """
    Ortam değişkenlerine göre uygun LLM istemcisini oluşturur.

    LLM_PROVIDER ayarlanmamışsa veya 'stub' ise StubLLMClient döner.
    """
    if config is None:
        config = LLMConfig.from_env()

    if config.provider in ("stub", ""):
        return StubLLMClient()

    if config.provider == "openai":
        return OpenAILLMClient(config)

    if config.provider == "gemini":
        return GeminiLLMClient(config)

    raise LLMConfigurationError(
        f"Bilinmeyen LLM sağlayıcısı: {config.provider!r}. "
        "Desteklenen: 'stub', 'openai', 'gemini'."
    )
