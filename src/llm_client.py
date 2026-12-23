"""
FR-07 — LLM strateji öneri arayüzü.

OpenAI-uyumlu sağlayıcı adaptörü ve ortam değişkeni yapılandırması.
Araştırma ajanı için doğal dil niyet çıkarma (extract_research_intent) eklendi.

Varsayılan çalışma modu stub kalır (LLM_PROVIDER ayarlanmadıkça).

Kural tabanlı geri bildirim politikası (RuleBasedStrategyClient) hem LLM'siz
öz-düzeltme modu hem de sağlayıcı yanıt vermediğinde kullanılan fallback'tir.
"""

from __future__ import annotations

import hashlib
import json
import logging
import os
import random
import sqlite3
import threading
import time
from abc import ABC, abstractmethod
from contextlib import contextmanager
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

# Kararlı sıra — frozenset yinelemesi süreçler arasında değişebilir.
_STRATEGY_FIELD_ORDER = (
    "imputation_numeric", "imputation_categorical", "scaling_method",
    "encoding_method", "outlier_handling", "feature_selection",
)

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

    # -- Tekrarlanabilirlik ve maliyet izleme (varsayılan: sağlayıcı yok) ------

    def set_seed(self, seed: Optional[int]) -> None:
        """Çalıştırmanın rastgelelik tohumu; destekleyen sağlayıcıya iletilir."""

    @property
    def last_call_used_fallback(self) -> bool:
        """Son strateji önerisi gerçek LLM yerine fallback'ten mi geldi?"""
        return False

    @property
    def session_cache_hits(self) -> int:
        """Oturumda önbellekten karşılanan (sağlayıcıya gitmeyen) istek sayısı."""
        return 0

    @property
    def session_usage(self) -> list[dict]:
        """Sağlayıcı çağrısı başına token kullanımı (sağlayıcı bildirdiyse)."""
        return []

    @property
    def reproducibility_info(self) -> dict:
        """Deney kaydına yazılan istemci yapılandırması (gizli bilgi içermez)."""
        return {"client": type(self).__name__}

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
# Kural tabanlı geri bildirim politikası — gerçek LLM YOK
# ---------------------------------------------------------------------------

DECISION_SOURCE_RULE_BASED = "rule_based_feedback"

# Politika eşikleri. Hiçbir deney sonucu görülmeden, genel istatistik
# kabullerinden belirlendi; veri setine göre AYARLANMAZ.
_RB_HEAVY_MISSING    = 0.05   # toplam eksik oranı ≥ %5: tekli doldurma yanlılığı önemsenir
_RB_OUTLIER_RATIO    = 0.01   # ortalama IQR aykırı oranı ≥ %1 (normal dağılımda ~%0,7)
_RB_KBEST_DIMENSIONS = 20     # SelectKBest k=20; daha az özellikte etkisizdir
_RB_KNN_MIN_NUMERIC  = 2      # KNN komşuluğu için en az iki sayısal özellik gerekir


class RuleBasedStrategyClient(StubLLMClient):
    """
    Deterministik, geri bildirim kullanan kural tabanlı öz-düzeltme politikası.

    Açgözlü koordinat araması yapar: deneme geçmişindeki en iyi CV skorlu
    stratejiden başlar ve her adımda profille gerekçelendirilen TEK boyutu
    değiştirir. İyileştiren değişiklik yeni başlangıç noktası olur (korunur);
    iyileştirmeyen değişiklik en iyiye dönüldüğü için kendiliğinden geri alınır
    ve o boyut sıranın sonuna itilir. Denenmiş imza tekrarlanmaz; aday
    kalmayınca None döner. Yalnızca eğitim bölümü profili ve CV skorları
    kullanılır; test skoru bu arayüze hiç ulaşmaz.

    İlk öneri (profilden; Mod B'nin çoğunluk kuralı izlenir, böylece C−B farkı
    ağırlıkla geri bildirimin katkısını yansıtır. Tek fark: profil 0/1 kodlu
    sütunları sayısal saymadığından çoğunluk hesabına katmaz):
      - Sayısal sütunların yarısından fazlası çarpıksa (|skewness| ≥ 1) robust,
        aksi halde standard ölçekleme; en az yarısı çarpıksa median, aksi halde
        mean doldurma. Medyan/IQR uç değerlere dayanıklıdır; simetrik dağılımda
        ortalama daha verimli kestiricidir.

    Değişiklik kuralları (kanıt gücüne göre: güçlü > zayıf):
      - outlier_handling=clip: IQR aykırı oranı yüksekse. Doğrusal modellerde
        uç değerlerin kaldıraç etkisini satır kaybetmeden sınırlar; satır
        silen 'remove' bu yüzden sonra gelir.
      - imputation_numeric=knn: eksik oranı yüksekse ve KNN bu boyutta
        uygulanabilirse. Sabit değerle doldurma varyansı ve korelasyonları
        küçültür; KNN çok değişkenli yapıyı kullanır.
      - imputation_categorical=constant: eksik değer varsa; eksikliğin kendisi
        bilgi taşıyabilir, ayrı kategori olarak kodlanır.
      - feature_selection=selectkbest: özellik sayısı k'yi aşıyorsa varyansı azaltır.
      - feature_selection=variance_threshold: kategorik özellik varsa; çok
        seyrek one-hot sütunlarını eler.
      - scaling_method: robust/standard/minmax alternatifleri. minmax uç
        değerlere duyarlı olduğundan yalnızca aykırı oranı düşükse önerilir.
        'none' önerilmez: L2 düzenlileştirme ölçeklenmemiş özellikleri eşit
        cezalandırmaz.

    Etkisi olmayacak değişiklikler (ör. eksik değer yokken doldurma yöntemi)
    önerilmez; deneme bütçesini boşa harcarlar.
    """

    decision_source = DECISION_SOURCE_RULE_BASED

    def suggest_strategy(
        self,
        profile_summary: dict,
        task_type: str,
        tried_signatures: set[str],
        attempt_number: int,
        feedback: Optional[dict] = None,
    ) -> Optional[dict]:
        from src.core.hashing import compute_strategy_signature

        feedback = feedback or {}
        facts    = self._facts(profile_summary or {}, feedback)
        history  = feedback.get("history") or []
        avoid    = {compute_strategy_signature(s) for s in feedback.get("avoid") or []}
        blocked  = set(tried_signatures) | avoid

        initial, initial_reason = self._initial_strategy(facts)
        best, best_score, failures = self._read_history(history, task_type)

        if best is None and compute_strategy_signature(initial) not in blocked:
            self._last_rationale = f"Kural tabanlı ilk öneri (LLM kullanılmadı): {initial_reason}"
            return initial

        base  = best or initial
        moves = self._moves(facts, initial)
        # Başarısız olmuş boyutlar sona; sonra güçlü kanıt; sonra sabit sıra.
        order = sorted(
            range(len(moves)),
            key=lambda i: (failures.get(moves[i][0], 0), -moves[i][2], i),
        )
        for i in order:
            dimension, value, _, reason = moves[i]
            if base[dimension] == value:
                continue
            candidate = {**base, dimension: value}
            if compute_strategy_signature(candidate) in blocked:
                continue
            origin = (
                f"en iyi denemeden (CV={best_score:.4f})" if best_score is not None
                else "ilk öneriden"
            )
            self._last_rationale = (
                f"Kural tabanlı geri bildirim (LLM kullanılmadı): {origin} yalnızca "
                f"{dimension} {base[dimension]} → {value}; {reason}"
            )
            return candidate

        self._last_rationale = None
        return None

    @staticmethod
    def _facts(profile_summary: dict, feedback: dict) -> dict:
        """Karar için gereken profil olgularını tek biçime indirger."""
        profile     = feedback.get("profile") or {}
        constraints = " ".join(str(c) for c in feedback.get("constraints") or [])

        numeric     = profile.get("numeric_features")
        categorical = profile.get("categorical_features")
        if numeric is None:
            numeric = profile_summary.get("numeric_column_count", 0)
        if categorical is None:
            categorical = profile_summary.get("categorical_column_count", 0)
        missing = profile.get("missing_ratio")
        if missing is None:
            missing = (profile_summary.get("total_missing_pct") or 0.0) / 100.0

        # 0/1 kodlu sayısal sütunlar profilde boolean sayılır ama hatta sayısal
        # işlenir; kısıt metni hattın gerçekte gördüğü sütunları yansıtır.
        if feedback.get("constraints"):
            has_numeric     = "no numeric features" not in constraints
            has_categorical = "no categorical features" not in constraints
        else:
            has_numeric, has_categorical = numeric > 0, categorical > 0
        return {
            "numeric":         int(numeric or 0),
            "has_numeric":     has_numeric,
            "has_categorical": has_categorical,
            "features":        int(profile.get("feature_count") or (numeric or 0) + (categorical or 0)),
            "missing":         float(missing or 0.0),
            # Toplam eksik oranı sütun türünü ayırmaz; tür bilgisi kısıt metninden gelir.
            "numeric_missing":     bool(missing) and "no missing values in numeric" not in constraints,
            "categorical_missing": bool(missing) and "no missing values in categorical" not in constraints,
            "skewed":          int(profile.get("skewed_numeric_columns") or 0),
            "outlier_columns": int(profile.get("outlier_heavy_columns") or 0),
            "outlier_ratio":   float(profile.get("mean_outlier_ratio") or 0.0),
            "knn_allowed":     "'knn' is NOT allowed" not in constraints,
        }

    @staticmethod
    def _initial_strategy(facts: dict) -> tuple[dict, str]:
        skewed_majority = facts["has_numeric"] and facts["skewed"] > facts["numeric"] / 2
        strategy = {
            "imputation_numeric":     "median" if facts["skewed"] >= facts["numeric"] / 2 else "mean",
            "imputation_categorical": "most_frequent",
            "scaling_method":         "robust" if skewed_majority else "standard",
            "encoding_method":        "onehot",
            "outlier_handling":       "none",
            "feature_selection":      "none",
        }
        if not facts["has_numeric"]:
            return strategy, "sayısal özellik yok; standart referans strateji."
        return strategy, (
            f"{facts['skewed']}/{facts['numeric']} sayısal sütun çarpık (|skewness| ≥ 1) → "
            f"{strategy['imputation_numeric']} + {strategy['scaling_method']}."
        )

    @staticmethod
    def _read_history(history: list, task_type: str) -> tuple[Optional[dict], Optional[float], dict]:
        """Geçmişten en iyi stratejiyi ve boyut başına yararsız değişiklik sayısını çıkarır."""
        best: Optional[dict]        = None
        best_score: Optional[float] = None
        failures: dict[str, int]    = {}
        for entry in history:
            strategy = entry.get("strategy") or {}
            if any(strategy.get(f) is None for f in _REQUIRED_STRATEGY_FIELDS):
                continue
            score    = entry.get("cv_primary_score")
            success  = entry.get("status") == "success" and score is not None
            improved = success and (
                best_score is None
                or (score > best_score if task_type == "classification" else score < best_score)
            )
            if improved:
                best       = {f: strategy[f] for f in _STRATEGY_FIELD_ORDER}
                best_score = float(score)
            elif best is not None:
                changed = [f for f in _STRATEGY_FIELD_ORDER if strategy[f] != best[f]]
                # Birden çok boyut değiştiyse (ör. bellek stratejisi) suç tek boyuta yüklenemez.
                if len(changed) == 1:
                    failures[changed[0]] = failures.get(changed[0], 0) + 1
        return best, best_score, failures

    @staticmethod
    def _moves(facts: dict, initial: dict) -> list[tuple[str, str, int, str]]:
        """(boyut, değer, kanıt gücü, gerekçe) listesi — yalnızca etkili olabilecek değişiklikler."""
        moves: list[tuple[str, str, int, str]] = []
        numeric, categorical = facts["has_numeric"], facts["has_categorical"]
        has_outliers = facts["outlier_columns"] > 0 or facts["outlier_ratio"] >= _RB_OUTLIER_RATIO
        outlier_text = (
            f"ortalama IQR aykırı oranı %{100 * facts['outlier_ratio']:.1f}, "
            f"{facts['outlier_columns']} sütunda yoğun"
        )
        missing_text = f"eksik değer oranı %{100 * facts['missing']:.1f}"

        if numeric and has_outliers:
            moves.append(("outlier_handling", "clip", 2 if facts["outlier_columns"] else 1,
                          f"{outlier_text}; kırpma kaldıraç etkisini sınırlar."))
        if numeric and facts["numeric_missing"] and facts["knn_allowed"] and facts["numeric"] >= _RB_KNN_MIN_NUMERIC:
            moves.append(("imputation_numeric", "knn", 2 if facts["missing"] >= _RB_HEAVY_MISSING else 1,
                          f"{missing_text}; KNN değişkenler arası yapıyı kullanır."))
        if categorical and facts["categorical_missing"]:
            moves.append(("imputation_categorical", "constant",
                          2 if facts["missing"] >= _RB_HEAVY_MISSING else 1,
                          f"{missing_text}; eksiklik ayrı kategori olarak kodlanır."))
        if facts["features"] > _RB_KBEST_DIMENSIONS:
            moves.append(("feature_selection", "selectkbest", 2,
                          f"{facts['features']} özellik var; en bilgilendirici {_RB_KBEST_DIMENSIONS} tanesi varyansı azaltır."))
        if numeric:
            other = "standard" if initial["scaling_method"] == "robust" else "robust"
            moves.append(("scaling_method", other, 2 if facts["skewed"] or has_outliers else 1,
                          f"{facts['skewed']}/{facts['numeric']} sütun çarpık; diğer ölçekleyici sınanır."))
        if categorical:
            moves.append(("feature_selection", "variance_threshold", 1,
                          "one-hot sonrası çok seyrek kategoriler elenir."))
        if numeric and not has_outliers:
            moves.append(("scaling_method", "minmax", 1,
                          "aykırı değer oranı düşük; sınırlı aralık ölçekleme güvenlidir."))
        if numeric and facts["numeric_missing"]:
            other = "mean" if initial["imputation_numeric"] == "median" else "median"
            moves.append(("imputation_numeric", other, 1, f"{missing_text}; alternatif merkez ölçüsü."))
        if numeric and has_outliers:
            moves.append(("outlier_handling", "remove", 1,
                          f"{outlier_text}; aşırı satırlar yalnızca eğitim katından çıkarılır."))
        # Başlangıç bellekten geldiyse profil tabanlı değerler de aday olmalıdır.
        for dimension in _STRATEGY_FIELD_ORDER:
            if dimension == "imputation_numeric" and not (numeric and facts["numeric_missing"]):
                continue
            if dimension == "imputation_categorical" and not (categorical and facts["categorical_missing"]):
                continue
            if dimension in ("scaling_method", "outlier_handling") and not numeric:
                continue
            moves.append((dimension, initial[dimension], 1, "profil tabanlı ilk değere dönülür."))
        return moves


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
    fallback_enabled: bool  = True
    temperature:      float = 0.0            # NFR-02: varsayılan deterministik örnekleme
    seed:             Optional[int] = None   # çalıştırma tohumu verilmezse kullanılır
    cache_path:       str   = ""             # boş = kalıcı yanıt önbelleği kapalı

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

        raw_fallback     = os.environ.get("LLM_FALLBACK_ENABLED", "true").lower().strip()
        fallback_enabled = raw_fallback in ("1", "true", "yes")

        raw_temperature = os.environ.get("LLM_TEMPERATURE", "0")
        try:
            temperature = float(raw_temperature)
            if not 0.0 <= temperature <= 2.0:
                raise ValueError("out of range")
        except (ValueError, TypeError):
            raise LLMConfigurationError(
                f"LLM_TEMPERATURE geçersiz: {raw_temperature!r}. 0 ile 2 arasında sayı bekleniyor."
            )

        raw_seed = os.environ.get("LLM_SEED", "").strip()
        try:
            seed = int(raw_seed) if raw_seed else None
        except ValueError:
            raise LLMConfigurationError(f"LLM_SEED geçersiz: {raw_seed!r}. Tam sayı bekleniyor.")

        cache_path = os.environ.get("LLM_CACHE_PATH", "").strip()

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
            temperature=temperature,
            seed=seed,
            cache_path=cache_path,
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
        if not isinstance(val, str) or val not in valid_values:
            logger.warning(
                "LLM yanıtında geçersiz değer: %s=%r (geçerliler: %s)",
                field_name, val, valid_values,
            )
            return None
    return {k: parsed[k] for k in _STRATEGY_FIELD_ORDER}


def _get_retry_after(exc: Exception) -> Optional[float]:
    """Hata nesnesinden Retry-After süresini (saniye) çıkar."""
    candidates = [getattr(exc, attr, None) for attr in ("retry_after", "headers")]
    # google-genai başlıkları hata nesnesinde değil, response üzerinde taşır.
    candidates.append(getattr(getattr(exc, "response", None), "headers", None))
    for val in candidates:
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


def _backoff_seconds(exc: Exception, delay: float) -> float:
    """Yeniden denemeden önceki bekleme; yayılma eşzamanlı işlerin birlikte yinelemesini önler."""
    return min(_get_retry_after(exc) or delay * random.uniform(1.0, 1.25), 30.0)


# ---------------------------------------------------------------------------
# Kalıcı yanıt önbelleği (isteğe bağlı)
# ---------------------------------------------------------------------------

class _ResponseCache:
    """
    Sağlayıcı yanıtlarını SQLite dosyasında saklar (LLM_CACHE_PATH).

    Anahtar: sağlayıcı + model + temperature + seed + tam istemin SHA-256 özeti.
    API anahtarı ve istem metni SAKLANMAZ; yalnızca özet, yanıt ve token sayıları
    tutulur. Önbellek hatası analizi durdurmaz.
    """

    def __init__(self, path: str) -> None:
        self._path = path
        with self._connect() as conn:
            conn.execute(
                "CREATE TABLE IF NOT EXISTS llm_response_cache ("
                " cache_key TEXT PRIMARY KEY, provider TEXT NOT NULL, model TEXT NOT NULL,"
                " temperature REAL NOT NULL, seed INTEGER, response TEXT NOT NULL,"
                " prompt_tokens INTEGER, completion_tokens INTEGER,"
                " created_at TEXT NOT NULL DEFAULT (datetime('now')))"
            )

    @classmethod
    def from_config(cls, config: LLMConfig) -> Optional["_ResponseCache"]:
        if not config.cache_path:
            return None
        try:
            return cls(config.cache_path)
        except sqlite3.Error as exc:
            raise LLMConfigurationError(f"LLM_CACHE_PATH açılamadı: {exc}") from exc

    @contextmanager
    def _connect(self):
        conn = sqlite3.connect(self._path, timeout=30)
        try:
            yield conn
            conn.commit()
        finally:
            conn.close()

    @staticmethod
    def key(provider: str, model: str, temperature: float, seed: Optional[int],
            system_prompt: str, user_prompt: str) -> str:
        payload = json.dumps(
            [provider, model, float(temperature), seed, system_prompt, user_prompt],
            ensure_ascii=False,
        )
        return hashlib.sha256(payload.encode("utf-8")).hexdigest()

    def get(self, key: str) -> Optional[str]:
        try:
            with self._connect() as conn:
                row = conn.execute(
                    "SELECT response FROM llm_response_cache WHERE cache_key = ?", (key,)
                ).fetchone()
            return row[0] if row else None
        except sqlite3.Error as exc:
            logger.warning("LLM önbelleği okunamadı: %s", exc)
            return None

    def put(self, key: str, provider: str, model: str, temperature: float,
            seed: Optional[int], response: str, usage: dict) -> None:
        try:
            with self._connect() as conn:
                conn.execute(
                    "INSERT OR IGNORE INTO llm_response_cache (cache_key, provider, model,"
                    " temperature, seed, response, prompt_tokens, completion_tokens)"
                    " VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                    (key, provider, model, temperature, seed, response,
                     usage.get("prompt_tokens"), usage.get("completion_tokens")),
                )
        except sqlite3.Error as exc:
            logger.warning("LLM önbelleğine yazılamadı: %s", exc)


def _token_count(source, *names: str) -> Optional[int]:
    """Kullanım nesnesindeki alanları toplar; hiçbiri sayı değilse None."""
    values = [getattr(source, n, None) for n in names]
    numbers = [v for v in values if isinstance(v, int) and not isinstance(v, bool)]
    return sum(numbers) if numbers else None


# ---------------------------------------------------------------------------
# Sağlayıcı istemcilerinin ortak davranışı
# ---------------------------------------------------------------------------

_INVALID_REPLY_NOTE = (
    "\n\nYour previous reply was rejected because it did not match the required JSON schema. "
    "Reply with ONLY one valid JSON object that uses the allowed keys and values."
)


class _ProviderLLMClient(LLMClient):
    """
    Gerçek sağlayıcı istemcilerinin ortak bütçe, yeniden deneme, fallback,
    önbellek ve token izleme mantığı. Alt sınıflar yalnızca SDK çağrısını
    (_invoke) ve hata sınıflandırmasını (_error_kind) sağlar.

    Fallback kuralları (LLM_FALLBACK_ENABLED=true):
      - Geçici hatalar yeniden denemelerden sonra sürerse oturumun kalanında
        kural tabanlı istemci kullanılır.
      - Geçersiz çıktı bir kez yinelenir; yine geçersizse yalnızca o deneme
        kural tabanlı istemciden gelir (sağlayıcı erişilebilir durumdadır).
      - Kimlik doğrulama hatası ve bütçe tükenmesi fallback'i TETİKLEMEZ.
    """

    _cache: Optional[_ResponseCache] = None

    # -- Alt sınıf sözleşmesi --------------------------------------------

    def _invoke(self, system_prompt: str, user_prompt: str) -> tuple[str, dict]:
        """Tek SDK çağrısı; (yanıt metni, token kullanımı) döndürür."""
        raise NotImplementedError

    def _error_kind(self, exc: Exception) -> str:
        """'auth' | 'transient' | 'fatal'."""
        raise NotImplementedError

    @staticmethod
    def _error_reason(exc: Exception) -> str:
        return "timeout" if "timeout" in type(exc).__name__.lower() else "unexpected_error"

    @property
    def _model_name(self) -> str:
        return self._config.model

    # -- AI-03 oturum yönetimi -------------------------------------------

    def _tls_state(self):
        tls = self._tls
        if not hasattr(tls, "calls"):
            tls.seed = self._config.seed
            self._reset_session(tls, 15)
        return tls

    @staticmethod
    def _reset_session(tls, budget: int) -> None:
        tls.calls             = 0
        tls.budget            = budget
        tls.exhausted         = False
        tls.fallback_active   = False   # kalıcı: sağlayıcı yanıt vermiyor
        tls.fallback_used     = False   # oturumda en az bir kez kullanıldı
        tls.last_fallback     = False   # son öneri fallback'ten geldi
        tls.last_error_reason = "none"
        tls.cache_hits        = 0
        tls.usage             = []

    def begin_session(self, budget: int) -> None:
        """Her analiz çalıştırması başında çağrılır; tüm oturum durumunu sıfırlar."""
        self._reset_session(self._tls_state(), budget)

    def set_seed(self, seed: Optional[int]) -> None:
        # Sağlayıcılar 32 bit işaretli tam sayı bekler.
        self._tls_state().seed = None if seed is None else int(seed) % (2 ** 31)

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
        """True ise oturumda en az bir öneri kural tabanlı fallback'ten gelmiştir."""
        return self._tls_state().fallback_used

    @property
    def last_call_used_fallback(self) -> bool:
        return self._tls_state().last_fallback

    @property
    def session_cache_hits(self) -> int:
        return self._tls_state().cache_hits

    @property
    def session_usage(self) -> list[dict]:
        return [dict(u) for u in self._tls_state().usage]

    @property
    def is_real_provider(self) -> bool:
        return True

    @property
    def reproducibility_info(self) -> dict:
        return {
            "client":           type(self).__name__,
            "provider":         self._config.provider,
            "model":            self._model_name,
            "temperature":      self._config.temperature,
            "seed":             self._tls_state().seed,
            "fallback_enabled": self._fallback is not None,
            "cache_enabled":    self._cache is not None,
        }

    # -- Çağrı, önbellek ve fallback -------------------------------------

    def _reserve_call(self) -> bool:
        """Bütçeden bir çağrı ayırır; bütçe tükendiyse False (çağrı YAPILMAZ)."""
        s = self._tls_state()
        if s.calls >= s.budget:
            s.exhausted         = True
            s.last_error_reason = "budget_exhausted"
            logger.info("LLM çağrı bütçesi tükendi (%d/%d), çağrı engellendi.", s.calls, s.budget)
            return False
        # Sayaç SDK çağrısından hemen önce artar (AI-03 politikası)
        s.calls            += 1
        s.last_error_reason = "none"
        return True

    def _invoke_recorded(self, system_prompt: str, user_prompt: str, purpose: str) -> tuple[str, dict]:
        raw, usage = self._invoke(system_prompt, user_prompt)
        s = self._tls_state()
        s.usage.append({"call": s.calls, "purpose": purpose, **usage})
        return raw, usage

    def _cache_key(self, system_prompt: str, user_prompt: str) -> str:
        return _ResponseCache.key(
            self._config.provider, self._model_name, self._config.temperature,
            self._tls_state().seed, system_prompt, user_prompt,
        )

    def _cache_get(self, system_prompt: str, user_prompt: str) -> Optional[str]:
        if self._cache is None:
            return None
        return self._cache.get(self._cache_key(system_prompt, user_prompt))

    def _cache_put(self, system_prompt: str, user_prompt: str, raw: str, usage: dict) -> None:
        if self._cache is not None:
            self._cache.put(
                self._cache_key(system_prompt, user_prompt), self._config.provider,
                self._model_name, self._config.temperature, self._tls_state().seed, raw, usage,
            )

    def _suggest_from_fallback(
        self, reason: str, profile_summary: dict, task_type: str,
        tried_signatures: set[str], attempt_number: int, feedback: Optional[dict],
    ) -> Optional[dict]:
        s = self._tls_state()
        s.fallback_used = True
        s.last_fallback = True
        result = self._fallback.suggest_strategy(
            profile_summary, task_type, tried_signatures, attempt_number, feedback=feedback,
        )
        self._last_rationale = f"[FALLBACK: {reason}] " + (self._fallback.last_rationale or "")
        return result

    def suggest_strategy(
        self,
        profile_summary: dict,
        task_type: str,
        tried_signatures: set[str],
        attempt_number: int,
        feedback: Optional[dict] = None,
    ) -> Optional[dict]:
        s = self._tls_state()
        s.last_fallback      = False
        self._last_rationale = None
        args = (profile_summary, task_type, tried_signatures, attempt_number, feedback)
        if s.fallback_active and self._fallback is not None:
            return self._suggest_from_fallback("LLM yanıt vermiyor", *args)

        prompt = _build_prompt(*args)
        cached = self._cache_get(_SYSTEM_PROMPT, prompt)
        if cached is not None:
            result, rationale = parse_strategy_with_rationale(cached)
            if result is not None:
                s.cache_hits        += 1
                self._last_rationale = rationale
                return result

        last_exc: Optional[Exception] = None
        delay         = 1.0
        failures      = 0
        invalid_count = 0
        request       = prompt

        while True:
            if not self._reserve_call():
                return None  # bütçe nedeniyle — fallback KULLANILMAZ
            try:
                raw, usage = self._invoke_recorded(_SYSTEM_PROMPT, request, "strategy")
                result, rationale = parse_strategy_with_rationale(raw)
            except Exception as exc:
                last_exc = exc
                kind     = self._error_kind(exc)
                s.last_error_reason = self._error_reason(exc)
                if kind == "auth":
                    logger.error("LLM kimlik doğrulama hatası. API anahtarını kontrol edin.")
                    raise LLMConfigurationError("LLM API anahtarı geçersiz veya eksik.") from exc
                if kind == "fatal":
                    logger.error("LLM beklenmeyen hata: %s (%s)", type(exc).__name__, s.last_error_reason)
                    break
                failures   += 1
                sleep_secs  = _backoff_seconds(exc, delay)
                logger.warning(
                    "LLM geçici hata (deneme %d/%d): %s (%s).",
                    failures, self._config.max_retries + 1, type(exc).__name__, s.last_error_reason,
                )
                if failures > self._config.max_retries:
                    break
                # Bir sonraki retry bütçeyi tüketecekse bekleme
                if s.calls >= s.budget:
                    logger.info("Bütçe tükendi, retry backoff uygulanmıyor.")
                else:
                    time.sleep(sleep_secs)
                delay = min(delay * 2, 30.0)
                continue

            if result is not None:
                self._last_rationale = rationale
                # Yinelenen istemin yanıtı da asıl istemin sonucu olarak saklanır.
                self._cache_put(_SYSTEM_PROMPT, prompt, raw, usage)
                return result

            invalid_count      += 1
            s.last_error_reason = "invalid_output"
            logger.warning("LLM geçersiz strateji döndürdü (%d. kez).", invalid_count)
            if self._fallback is None:
                return None
            if invalid_count > 1:
                return self._suggest_from_fallback("geçersiz LLM çıktısı", *args)
            request = prompt + _INVALID_REPLY_NOTE

        logger.warning(
            "LLM %d denemeden sonra yanıt vermedi: %s",
            max(failures, 1), type(last_exc).__name__,
        )
        if self._fallback is None:
            return None
        logger.info("Kural tabanlı fallback istemciye geçiliyor.")
        s.fallback_active = True
        return self._suggest_from_fallback("LLM yanıt vermiyor", *args)


# ---------------------------------------------------------------------------
# OpenAI istemcisi
# ---------------------------------------------------------------------------

class OpenAILLMClient(_ProviderLLMClient):
    """
    OpenAI-uyumlu sağlayıcı adaptörü.

    - Üstel geri çekilmeli yeniden deneme (zaman aşımı, hız limiti, sunucu hatası)
    - Kimlik doğrulama hataları yeniden denenMEZ
    - Fallback: tükenince RuleBasedStrategyClient'e düşme (LLM_FALLBACK_ENABLED)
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
        self._fallback = RuleBasedStrategyClient() if config.fallback_enabled else None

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
        self._cache = _ResponseCache.from_config(config)

    def _invoke(self, system_prompt: str, user_prompt: str) -> tuple[str, dict]:
        kwargs: dict = {}
        seed = self._tls_state().seed
        if seed is not None:
            kwargs["seed"] = seed
        response = self._client.chat.completions.create(
            model=self._config.model,
            messages=[
                {"role": "system", "content": system_prompt},
                {"role": "user",   "content": user_prompt},
            ],
            response_format={"type": "json_object"},
            temperature=self._config.temperature,
            **kwargs,
        )
        usage = getattr(response, "usage", None)
        return response.choices[0].message.content or "", {
            "prompt_tokens":     _token_count(usage, "prompt_tokens"),
            "completion_tokens": _token_count(usage, "completion_tokens"),
        }

    def _error_kind(self, exc: Exception) -> str:
        if isinstance(exc, self._openai.AuthenticationError):
            return "auth"
        if isinstance(exc, (
            self._openai.APITimeoutError,
            self._openai.RateLimitError,
            self._openai.InternalServerError,
            self._openai.APIConnectionError,
        )):
            return "transient"
        return "fatal"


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


class GeminiLLMClient(_ProviderLLMClient):
    """
    Google Gemini sağlayıcı adaptörü (google-genai SDK).

    - HttpRetryOptions(attempts=1) ile SDK otomatik tekrar denemesi devre dışı.
    - HttpOptions.timeout milisaniye cinsinden (int(seconds * 1000)).
    - Üstel geri çekilmeli uygulama seviyesi yeniden deneme (zaman aşımı, hız limiti, sunucu hatası).
    - Kimlik doğrulama hataları yeniden denenMEZ (401 / 403).
    - Fallback: tükenince RuleBasedStrategyClient'e düşme (LLM_FALLBACK_ENABLED).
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
        self._fallback = RuleBasedStrategyClient() if config.fallback_enabled else None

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
        self._cache = _ResponseCache.from_config(config)

    @property
    def _model_name(self) -> str:
        return self._model

    def _invoke(self, system_prompt: str, user_prompt: str) -> tuple[str, dict]:
        kwargs: dict = {}
        seed = self._tls_state().seed
        if seed is not None:
            kwargs["seed"] = seed
        response = self._client.models.generate_content(
            model=self._model,
            contents=user_prompt,
            config=self._types.GenerateContentConfig(
                system_instruction=system_prompt,
                response_mime_type="application/json",
                temperature=self._config.temperature,
                **kwargs,
            ),
        )
        usage = getattr(response, "usage_metadata", None)
        return response.text or "", {
            "prompt_tokens":     _token_count(usage, "prompt_token_count"),
            # Düşünme token'ları çıktı olarak faturalandırılır.
            "completion_tokens": _token_count(usage, "candidates_token_count", "thoughts_token_count"),
        }

    @staticmethod
    def _error_code(exc: Exception):
        return getattr(exc, "code", None) or getattr(exc, "status_code", None)

    def _error_kind(self, exc: Exception) -> str:
        if isinstance(exc, self._errors.ClientError):
            code = self._error_code(exc)
            if code in (401, 403):
                return "auth"
            # 400/402/404 gibi istek hataları yinelenince düzelmez; çağrı boşa harcanmaz.
            return "transient" if code in (None, 408, 429) else "fatal"
        if isinstance(exc, self._errors.ServerError) or self._is_transport_error(exc):
            return "transient"
        return "fatal"

    @staticmethod
    def _is_transport_error(exc: Exception) -> bool:
        """SDK zaman aşımı ve bağlantı hatalarını sarmadan, httpx/httpx2 sınıfıyla iletir."""
        return any(
            cls.__name__ == "TransportError" and cls.__module__.split(".")[0] in ("httpx", "httpx2")
            for cls in type(exc).__mro__
        )

    def _error_reason(self, exc: Exception) -> str:
        if isinstance(exc, self._errors.ClientError):
            return f"client_error_{self._error_code(exc) or 429}"
        if isinstance(exc, self._errors.ServerError):
            return f"server_error_{self._error_code(exc) or 503}"
        if self._is_transport_error(exc) and "timeout" not in type(exc).__name__.lower():
            return "connection_error"
        return super()._error_reason(exc)

    def _call_api(self, system_prompt: str, user_prompt: str, purpose: str = "research") -> Optional[str]:
        """
        Bütçe kontrolü yaparak Gemini API çağrısı yapar.

        Geçici hatalar LLM_MAX_RETRIES kadar ve bütçe elverdiğince yinelenir;
        her girişim bütçeden düşülür.

        extract_research_intent() ve evaluate_candidates() tarafından kullanılır.
        Önbellek isabeti bütçe tüketmez. Bütçe tükenirse None döner ve exhausted
        bayrağını ayarlar. Auth hataları LLMConfigurationError fırlatır; diğer
        hatalarda None döner.
        """
        s = self._tls_state()
        cached = self._cache_get(system_prompt, user_prompt)
        if cached is not None:
            s.cache_hits       += 1
            s.last_error_reason = "none"
            return cached
        if not self._reserve_call():
            return None
        delay, failures = 1.0, 0
        while True:
            try:
                raw, usage = self._invoke_recorded(system_prompt, user_prompt, purpose)
                break
            except Exception as exc:
                kind = self._error_kind(exc)
                if kind == "auth":
                    raise LLMConfigurationError(
                        "Gemini API anahtarı geçersiz veya eksik."
                    ) from exc
                failures += 1
                s.last_error_reason = self._error_reason(exc)
                logger.warning("Gemini çağrı hatası (%s): %s", s.last_error_reason, type(exc).__name__)
                # Bütçe bittiyse rezervasyon denenmez; böylece gerçek hata nedeni korunur.
                if kind != "transient" or failures > self._config.max_retries or s.calls >= s.budget:
                    return None
                time.sleep(_backoff_seconds(exc, delay))
                delay = min(delay * 2, 30.0)
                if not self._reserve_call():
                    return None
        try:
            if isinstance(json.loads(raw), dict):
                self._cache_put(system_prompt, user_prompt, raw, usage)
        except (TypeError, json.JSONDecodeError):
            pass  # bozuk yanıt önbelleğe alınmaz
        return raw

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

    LLM_PROVIDER ayarlanmamışsa veya 'stub' ise StubLLMClient,
    'rule_based' ise RuleBasedStrategyClient döner.
    """
    if config is None:
        config = LLMConfig.from_env()

    if config.provider in ("stub", ""):
        return StubLLMClient()

    if config.provider == "rule_based":
        return RuleBasedStrategyClient()

    if config.provider == "openai":
        return OpenAILLMClient(config)

    if config.provider == "gemini":
        return GeminiLLMClient(config)

    raise LLMConfigurationError(
        f"Bilinmeyen LLM sağlayıcısı: {config.provider!r}. "
        "Desteklenen: 'stub', 'rule_based', 'openai', 'gemini'."
    )
