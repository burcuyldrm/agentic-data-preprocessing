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
        feedback: Optional[dict] = None,
    ) -> Optional[dict]:
        """
        Veri profili ve daha önce denenen stratejiler baz alınarak
        yeni bir önişleme stratejisi önerir.

        feedback: Evaluation Agent'tan gelen yapılandırılmış geri bildirim
                  (genişletilmiş profil özeti, deneme geçmişi + CV skorları,
                  kaçınılacak stratejiler, uygulanabilirlik kısıtları).

        Returns:
            Strateji parametreleri dict'i veya None (öneri tükenirse).
        """

    # -- AI-03 oturum yönetimi (varsayılan no-op; stub uyumlu) ----------------

    def begin_session(self, budget: int) -> None:
        """Her analiz çalıştırması başında çağrılır; oturum sayacını sıfırlar."""

    @property
    def last_rationale(self) -> Optional[str]:
        """Son strateji önerisinin kısa gerekçesi (varsa)."""
        return getattr(self, "_last_rationale", None)

    @property
    def is_real_provider(self) -> bool:
        """Gerçek bir LLM sağlayıcısı mı (stub değil)?"""
        return False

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
            task_type, keywords, topic_keywords, domain vb. içeren dict veya None.
            Stub ve varsayılan uygulama None döndürür; GeminiLLMClient gerçek çağrı yapar.
        """
        return None

    def evaluate_candidates(self, candidates_json: str, intent_json: str) -> Optional[str]:
        """
        LLM ile en iyi 5 aday veri setini değerlendirir (ikinci aşama sıralama).

        Returns:
            Yapılandırılmış JSON string veya None (stub / başarısız çağrı).
        """
        return None


# ---------------------------------------------------------------------------
# Deterministik Türkçe → İngilizce terim sözlüğü (stub / deterministik mod)
# Gerçek LLM kullanılamadığında katalog aramasının (OpenML/UCI İngilizce)
# boş dönmemesi için sınırlı bir sözlük. LLM modunda kullanılmaz.
# ---------------------------------------------------------------------------

_TR_EN_GLOSSARY: dict[str, str] = {
    "kalp": "heart", "hastalığı": "disease", "hastalığın": "disease", "hastalık": "disease",
    "hastalıkları": "disease", "diyabet": "diabetes", "şeker": "diabetes", "kanser": "cancer",
    "meme": "breast", "böbrek": "kidney", "karaciğer": "liver", "inme": "stroke",
    "ev": "house", "evler": "house", "konut": "housing", "fiyat": "price", "fiyatları": "price",
    "fiyatlarını": "price", "fiyatı": "price", "şarap": "wine", "kalite": "quality",
    "kalitesi": "quality", "müşteri": "customer", "kredi": "credit", "banka": "bank",
    "öğrenci": "student", "araba": "car", "otomobil": "car", "hava": "weather",
    "enerji": "energy", "maaş": "salary", "gelir": "income", "çiçek": "iris",
    "mantar": "mushroom", "dolandırıcılık": "fraud", "sahtekarlık": "fraud",
    "hayatta": "survival", "kalma": "survival", "terk": "churn", "kayıp": "churn",
    "tahmini": "prediction", "tahmin": "prediction", "sınıflandırma": "classification",
    "sınıflandırılması": "classification", "regresyon": "regression",
    "riskini": "risk", "riski": "risk", "muz": "banana",
}


def _translate_tr_terms(text: str) -> str:
    words = text.replace(",", " ").replace(".", " ").split()
    return " ".join(_TR_EN_GLOSSARY.get(w, w) for w in words)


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
        feedback: Optional[dict] = None,
    ) -> Optional[dict]:
        from src.memory import compute_strategy_signature

        for index, candidate in enumerate(_CANDIDATES, start=1):
            if compute_strategy_signature(candidate) not in tried_signatures:
                self._last_rationale = (
                    f"Deterministik aday listesi #{index}/{len(_CANDIDATES)} "
                    "(LLM kullanılmadı)."
                )
                return dict(candidate)
        self._last_rationale = None
        return None

    def extract_research_intent(self, query: str) -> Optional[dict]:
        """Sorgudan görev türü ve anahtar kelimeleri çıkarır (API çağrısı yapmaz)."""
        q = _translate_tr_terms(query.lower())
        regression_signals = (
            "price", "regress", "cost", "value", "amount",
            "salary", "wage", "income", "house", "housing", "stock",
        )
        # Açık görev ifadesi her zaman önceliklidir; "predict" tek başına regresyon göstermez.
        if "classification" in q or "classify" in q:
            task_type = "classification"
        elif "regression" in q:
            task_type = "regression"
        else:
            task_type = "regression" if any(w in q for w in regression_signals) else "classification"

        _stopwords = frozenset({
            "find", "suitable", "tabular", "dataset", "data", "for",
            "the", "that", "with", "and", "based", "using", "from",
            "into", "about", "some", "this", "these", "good", "best",
            "real", "open", "source", "need", "want", "looking",
            "classification", "regression", "prediction", "predicting",
            "task", "machine", "learning", "model", "analysis",
            # Türkçe dolgu kelimeleri (deterministik modda arama terimi olmamalı)
            "için", "veri", "verisi", "verileri", "seti", "setini", "setleri",
            "bul", "bulun", "analiz", "analizi", "etmek", "edin", "yap", "yapmak",
            "uygun", "olan", "kullanarak", "ile", "riskini", "riski", "tahmin",
            "etmek", "istiyorum", "lütfen",
        })
        words = [
            w for w in q.replace(",", " ").replace(".", " ").split()
            if len(w) > 3 and w not in _stopwords
        ][:5]
        if not words:
            words = [w for w in q.split() if len(w) > 2][:3]

        kws = words or [query[:20]]
        return {
            "task_type":               task_type,
            "keywords":                kws,
            "topic_keywords":          kws,
            "synonyms":                None,
            "primary_entity":          None,
            "is_novel_entity":         False,
            "mandatory_domain_terms":  None,
            "incompatible_targets":    None,
            "expected_target_variable": None,
            "domain":                  None,
            "mandatory_constraints":   None,
            "row_count_min":           None,
            "row_count_max":           None,
            "feature_count_min":       None,
            "feature_count_max":       None,
            "target_description":      None,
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
    '  "feature_selection":      "none" | "variance_threshold" | "selectkbest",\n'
    '  "rationale":              "one short sentence (max 200 chars) explaining the choice"\n'
    "}\n"
    "Use the evaluation feedback: keep what improved the cross-validation score, change what did not.\n"
    "Respect every listed constraint. Never repeat a previously tried strategy.\n"
    "No markdown. No extra keys. JSON only."
)


def _build_prompt(
    profile_summary: dict,
    task_type: str,
    tried_signatures: set[str],
    attempt_number: int,
    feedback: Optional[dict] = None,
) -> str:
    """Profile stats sadece — ham veri yok."""
    tried_list = sorted(tried_signatures)
    tried_str  = "\n".join(f"  - {s}" for s in tried_list) if tried_list else "  (none)"
    base = (
        f"Dataset profile:\n"
        f"  numeric_column_count: {profile_summary.get('numeric_column_count', 0)}\n"
        f"  categorical_column_count: {profile_summary.get('categorical_column_count', 0)}\n"
        f"  total_missing_pct: {profile_summary.get('total_missing_pct', 0.0):.2f}\n"
        f"  problem_type: {task_type}\n\n"
        f"Attempt number: {attempt_number}\n\n"
        f"Previously tried strategy signatures (do NOT repeat):\n{tried_str}\n\n"
        f"Suggest a new preprocessing strategy different from all above."
    )
    if not feedback:
        return base
    extra: list[str] = []
    if feedback.get("profile"):
        extra.append("Extended profile summary (training split only):\n" + json.dumps(feedback["profile"], ensure_ascii=False))
    if feedback.get("history"):
        extra.append("Previous attempts with cross-validation results:\n" + json.dumps(feedback["history"], ensure_ascii=False))
    if feedback.get("evaluation_feedback"):
        extra.append("Evaluation agent feedback:\n" + str(feedback["evaluation_feedback"]))
    if feedback.get("avoid"):
        extra.append("Strategies that failed on similar datasets (avoid):\n" + json.dumps(feedback["avoid"], ensure_ascii=False))
    if feedback.get("constraints"):
        extra.append("Feasibility constraints:\n" + "\n".join(f"  - {c}" for c in feedback["constraints"]))
    return base + "\n\n" + "\n\n".join(extra)


def _parse_and_validate_strategy(raw: str) -> Optional[dict]:
    """JSON ayrıştır, alanları doğrula, bilinmeyen anahtarları çıkar."""
    strategy, _ = parse_strategy_with_rationale(raw)
    return strategy


def parse_strategy_with_rationale(raw: str) -> tuple[Optional[dict], Optional[str]]:
    """
    LLM yanıtını izin listesine göre doğrular.

    İsteğe bağlı 'rationale' alanı stratejiden ayrılır (en fazla 300 karakter);
    diğer tüm bilinmeyen anahtarlar yanıtı geçersiz kılar.
    """
    rationale: Optional[str] = None
    if raw and raw.strip():
        try:
            peek = json.loads(raw.strip())
        except json.JSONDecodeError:
            peek = None
        if isinstance(peek, dict) and "rationale" in peek:
            value = peek.pop("rationale")
            rationale = str(value)[:300] if value else None
            raw = json.dumps(peek)
    return _validate_strategy_json(raw), rationale


def _validate_strategy_json(raw: str) -> Optional[dict]:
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

    @property
    def is_real_provider(self) -> bool:
        return True

    def suggest_strategy(
        self,
        profile_summary: dict,
        task_type: str,
        tried_signatures: set[str],
        attempt_number: int,
        feedback: Optional[dict] = None,
    ) -> Optional[dict]:
        s = self._tls_state()
        self._last_rationale = None
        if s.stub_active and self._fallback is not None:
            result = self._fallback.suggest_strategy(
                profile_summary, task_type, tried_signatures, attempt_number
            )
            self._last_rationale = "[FALLBACK-STUB] " + (self._fallback.last_rationale or "")
            return result

        prompt    = _build_prompt(profile_summary, task_type, tried_signatures, attempt_number, feedback)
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
                result, rationale = parse_strategy_with_rationale(raw)
                if result is not None:
                    self._last_rationale = rationale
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
    "Given a natural language research request (in ANY language), extract structured search parameters.\n"
    "CRITICAL: All search terms (topic_keywords, keywords, synonyms, mandatory_domain_terms) MUST be in English.\n"
    "If the query is in Turkish or another language, translate domain terms to English.\n"
    "Reply with ONLY valid JSON matching this exact schema:\n"
    "{\n"
    '  "task_type": "classification" | "regression",\n'
    '  "primary_entity": "the core subject, verbatim if proper noun or acronym",\n'
    '  "is_novel_entity": false,\n'
    '  "topic_keywords": ["keyword1", "keyword2"],\n'
    '  "keywords": ["keyword1", "keyword2"],\n'
    '  "synonyms": ["synonym1"] | null,\n'
    '  "mandatory_domain_terms": ["term1"] | null,\n'
    '  "incompatible_targets": ["pattern1"] | null,\n'
    '  "expected_target_variable": "column_name" | null,\n'
    '  "domain": "medical" | "finance" | "environmental" | "social" | "engineering" | "other" | null,\n'
    '  "mandatory_constraints": "description" | null,\n'
    '  "row_count_min": integer | null,\n'
    '  "row_count_max": integer | null,\n'
    '  "feature_count_min": integer | null,\n'
    '  "feature_count_max": integer | null,\n'
    '  "target_description": string | null\n'
    "}\n"
    "primary_entity: The core named subject. Preserve proper nouns/acronyms verbatim (e.g. 'MNIST', 'Zorblax-927').\n"
    "is_novel_entity: Set true ONLY if the entity is fictional, invented, or not a known real-world domain.\n"
    "  Known domains (heart disease, diabetes, house prices) → false.\n"
    "  Fictional/unknown identifiers (Zorblax-927, made-up names) → true.\n"
    "topic_keywords: 2-5 DOMAIN-SPECIFIC English terms. NEVER include ML-task words:\n"
    "  classification, regression, dataset, data, prediction, predicting, machine,\n"
    "  learning, model, analysis, tabular, training, test, find, suitable.\n"
    "  Good for 'kalp hastalığı sınıflandırması' (Turkish): ['heart', 'disease', 'cardiovascular'].\n"
    "  Good for 'heart disease classification': ['heart', 'disease', 'cardiovascular'].\n"
    "  Bad: ['heart', 'disease', 'classification', 'dataset'].\n"
    "mandatory_domain_terms: 1-3 specific terms that MUST appear in a relevant dataset name or description.\n"
    "  Use specific terms ('cardiac' not 'medical'; 'glucose' not 'health'). Set null if none.\n"
    "incompatible_targets: target column patterns that signal the WRONG prediction objective.\n"
    "  For diabetes diagnosis: ['readmit', 'appointment', 'no_show', 'payment'].\n"
    "  Set null if no incompatible target patterns apply.\n"
    "keywords: identical to topic_keywords.\n"
    "synonyms: 1-3 domain terms that may appear in dataset names (e.g. ['cardiac', 'coronary']).\n"
    "expected_target_variable: the column to predict (e.g. 'diagnosis', 'num', 'price').\n"
    "task_type: categories/labels=classification; numbers/amounts=regression.\n"
    "No explanation. No markdown. JSON only."
)

_CANDIDATE_EVAL_SYSTEM_PROMPT = (
    "You are a dataset relevance expert.\n"
    "Given a user query intent and candidate datasets, evaluate each candidate's relevance.\n"
    "Reply with ONLY valid JSON:\n"
    '{\n'
    '  "evaluations": [\n'
    '    {\n'
    '      "candidate_id": "exact_id_from_input",\n'
    '      "relevance_score": 0.0,\n'
    '      "task_compatible": true,\n'
    '      "target_compatible": true,\n'
    '      "reasoning": "one line reason",\n'
    '      "recommended": false\n'
    '    }\n'
    '  ]\n'
    '}\n'
    "Rules:\n"
    "- Only score candidates from the provided list; NEVER invent new candidate IDs.\n"
    "- relevance_score: 0.0=completely irrelevant, 1.0=perfect topical match.\n"
    "- Exactly one candidate should have recommended=true (the best topical match).\n"
    "- No explanations outside the reasoning field. JSON only.\n"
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
            tls.calls             = 0
            tls.budget            = 15
            tls.exhausted         = False
            tls.stub_active       = False
            tls.last_error_reason = "none"
        return tls

    # -- AI-03 oturum yönetimi -------------------------------------------

    def begin_session(self, budget: int) -> None:
        s                   = self._tls_state()
        s.calls             = 0
        s.budget            = budget
        s.exhausted         = False
        s.stub_active       = False
        s.last_error_reason = "none"

    @property
    def session_provider_calls(self) -> int:
        return self._tls_state().calls

    @property
    def budget_exhausted(self) -> bool:
        return self._tls_state().exhausted

    @property
    def last_call_error_reason(self) -> str:
        """Son API çağrısının hata nedeni; başarılıysa 'none'."""
        return self._tls_state().last_error_reason

    @property
    def fallback_activated(self) -> bool:
        """True ise stub fallback'e geçilmiştir."""
        return self._tls_state().stub_active

    @property
    def is_real_provider(self) -> bool:
        return True

    def _call_api(self, system_prompt: str, user_prompt: str) -> Optional[str]:
        """
        Bütçe kontrolü yaparak tek bir Gemini API çağrısı yapar (yeniden deneme yok).

        extract_research_intent() tarafından kullanılır.
        Bütçe tükenirse None döner ve exhausted bayrağını ayarlar.
        429 veya 5xx hatalarında None döner; 4xx auth hataları LLMConfigurationError fırlatır.
        """
        s = self._tls_state()
        if s.calls >= s.budget:
            s.exhausted         = True
            s.last_error_reason = "budget_exhausted"
            logger.info(
                "Gemini çağrı bütçesi tükendi (%d/%d), çağrı engellendi.",
                s.calls, s.budget,
            )
            return None

        s.calls             += 1
        s.last_error_reason  = "none"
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
            s.last_error_reason = f"client_error_{code}" if code else "client_error_429"
            logger.warning("Gemini istemci hatası (kod=%s): %s", code, type(exc).__name__)
            return None

        except self._errors.ServerError as exc:
            s.last_error_reason = "server_error_503"
            logger.warning("Gemini sunucu hatası: %s", type(exc).__name__)
            return None

        except Exception as exc:
            name = type(exc).__name__.lower()
            s.last_error_reason = "timeout" if "timeout" in name else "unexpected_error"
            logger.warning("Gemini beklenmeyen hata: %s", type(exc).__name__)
            return None

    def suggest_strategy(
        self,
        profile_summary: dict,
        task_type: str,
        tried_signatures: set[str],
        attempt_number: int,
        feedback: Optional[dict] = None,
    ) -> Optional[dict]:
        s = self._tls_state()
        self._last_rationale = None
        if s.stub_active and self._fallback is not None:
            result = self._fallback.suggest_strategy(
                profile_summary, task_type, tried_signatures, attempt_number
            )
            self._last_rationale = "[FALLBACK-STUB] " + (self._fallback.last_rationale or "")
            return result

        prompt    = _build_prompt(profile_summary, task_type, tried_signatures, attempt_number, feedback)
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
                result, rationale = parse_strategy_with_rationale(raw)
                if result is not None:
                    self._last_rationale = rationale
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

    # ML terimleri: konu anahtar kelimelerinden çıkarılır.
    _ML_STOPWORDS = frozenset({
        "classification", "regression", "dataset", "data", "prediction",
        "predicting", "machine", "learning", "model", "analysis", "tabular",
        "task", "training", "test", "find", "suitable",
    })

    def extract_research_intent(self, query: str) -> Optional[dict]:
        """
        Doğal dil araştırma sorgusundan yapılandırılmış niyet çıkarır.

        Bütçe tükenirse None döndürür; arayan StubLLMClient'e düşmelidir.
        topic_keywords: ML terimleri temizlenmiş alan özgü kelimeler.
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

        # topic_keywords önce dene, yoksa keywords'e dön
        raw_kws = parsed.get("topic_keywords") or parsed.get("keywords")
        if not isinstance(raw_kws, list) or not raw_kws:
            logger.warning("Gemini geçersiz keywords döndürdü.")
            return None

        # ML terimlerini filtrele; hepsi filtrelenirse orijinal listeyi kullan
        clean = [str(k) for k in raw_kws if str(k).lower() not in self._ML_STOPWORDS]
        if not clean:
            clean = [str(k) for k in raw_kws]

        synonyms_raw = parsed.get("synonyms")
        synonyms = (
            [str(k) for k in synonyms_raw[:5]]
            if isinstance(synonyms_raw, list) and synonyms_raw
            else None
        )

        mdt_raw = parsed.get("mandatory_domain_terms")
        mdt = (
            [str(t) for t in mdt_raw[:5] if str(t).lower() not in self._ML_STOPWORDS]
            if isinstance(mdt_raw, list) and mdt_raw
            else None
        )

        incompat_raw = parsed.get("incompatible_targets")
        incompatible = (
            [str(t) for t in incompat_raw[:8]]
            if isinstance(incompat_raw, list) and incompat_raw
            else None
        )

        return {
            "task_type":               parsed["task_type"],
            "keywords":                clean[:8],
            "topic_keywords":          clean[:8],
            "synonyms":                synonyms,
            "primary_entity":          str(parsed["primary_entity"])
                                       if parsed.get("primary_entity") else None,
            "is_novel_entity":         bool(parsed.get("is_novel_entity", False)),
            "mandatory_domain_terms":  mdt,
            "incompatible_targets":    incompatible,
            "expected_target_variable": str(parsed["expected_target_variable"])
                                        if parsed.get("expected_target_variable") else None,
            "domain":                  parsed.get("domain"),
            "mandatory_constraints":   str(parsed["mandatory_constraints"])
                                       if parsed.get("mandatory_constraints") else None,
            "row_count_min":           parsed.get("row_count_min"),
            "row_count_max":           parsed.get("row_count_max"),
            "feature_count_min":       parsed.get("feature_count_min"),
            "feature_count_max":       parsed.get("feature_count_max"),
            "target_description":      parsed.get("target_description"),
        }

    def evaluate_candidates(self, candidates_json: str, intent_json: str) -> Optional[str]:
        """
        En iyi 5 aday veri setini LLM ile değerlendirir (ikinci aşama sıralama).

        Bütçe içindeki bir çağrı yuvasını kullanır. Tükenirse None döner.
        """
        user_prompt = f"Intent:\n{intent_json}\n\nCandidates:\n{candidates_json}"
        return self._call_api(_CANDIDATE_EVAL_SYSTEM_PROMPT, user_prompt)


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
