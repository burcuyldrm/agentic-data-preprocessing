"""
Veri seti adayları çok kriterli puanlama / sıralama modülü.

Puanlama bileşenleri (toplam 1.0):
  - topic_score   (0.45): alan özgü konu benzerliği (ML terimleri hariç)
  - type_score    (0.20): bildirilen görev türü intent ile örtüşüyor mu?
  - target_score  (0.15): hedef değişken uygunluğu
  - size_score    (0.10): satır sayısı hedef aralıkta mı?
  - quality_score (0.10): metadata tamlığı (satır, sütun, açıklama)

Zorunlu konu eşiği:
  topic_score < _TOPIC_MIN_THRESHOLD olan adaylar _TOPIC_PENALTY faktörüyle cezalandırılır.
  Konu dışı bir veri seti, diğer kriterlerden yüksek puan alarak seçilememez.

Geriye dönük uyumluluk:
  _keyword_score, _size_score, _type_score fonksiyonları mevcut testler için korunur.
"""

from __future__ import annotations

import math

from src.agents.schemas import DatasetCandidate, ResearchIntent

_TARGET_ROW_MIN     = 500
_TARGET_ROW_MAX     = 100_000
_TOPIC_MIN_THRESHOLD = 0.10   # Bu değerin altı konuyla alakasız kabul edilir
_TOPIC_PENALTY       = 0.30   # Alakasız adayın toplam puanına uygulanır


def rank_candidates(
    candidates: list[DatasetCandidate],
    intent: ResearchIntent,
) -> list[DatasetCandidate]:
    """
    Adayları puanlayıp azalan skor sırasına göre döndürür.
    Orijinal listeyi değiştirmez.
    """
    scored = [_score(c, intent) for c in candidates]
    scored.sort(key=lambda c: c.score, reverse=True)
    return scored


def _score(candidate: DatasetCandidate, intent: ResearchIntent) -> DatasetCandidate:
    topic  = _topic_score(candidate, intent)
    sz     = _size_score(candidate, intent)
    typ    = _type_score(candidate, intent)
    target = _target_score(candidate, intent)
    qual   = _quality_score(candidate)

    total = round(
        0.45 * topic +
        0.20 * typ   +
        0.15 * target +
        0.10 * sz    +
        0.10 * qual,
        4,
    )

    # Konu eşiği: alakasız adaylar diğer kriterlerle öne geçemez.
    if topic < _TOPIC_MIN_THRESHOLD:
        total = round(total * _TOPIC_PENALTY, 4)

    return candidate.model_copy(update={"score": total})


def _topic_score(candidate: DatasetCandidate, intent: ResearchIntent) -> float:
    """
    Konu benzerliği: topic_keywords mevcutsa kullanır, yoksa keywords'e döner.
    Veri seti adı VE açıklamasında arar.
    """
    keywords = intent.topic_keywords or intent.keywords
    if not keywords:
        return 0.0
    name  = candidate.name.lower()
    desc  = (candidate.description or "").lower()
    full  = name + " " + desc
    hits  = sum(1 for kw in keywords if kw.lower() in full)
    return hits / len(keywords)


def _keyword_score(candidate: DatasetCandidate, intent: ResearchIntent) -> float:
    """
    Geriye dönük uyumluluk: keywords listesinin veri seti adı+açıklamasında bulunma oranı.
    Mevcut testler bu fonksiyonu doğrudan çağırır.
    """
    if not intent.keywords:
        return 0.0
    name  = candidate.name.lower()
    desc  = (candidate.description or "").lower()
    hits  = sum(1 for kw in intent.keywords if kw.lower() in name or kw.lower() in desc)
    return hits / len(intent.keywords)


def _size_score(candidate: DatasetCandidate, intent: ResearchIntent) -> float:
    """Satır sayısı bilinmiyorsa 0.5 (tarafsız); aralıktaysa 1.0."""
    rows = candidate.row_count
    if rows is None:
        return 0.5

    lo = intent.row_count_min or _TARGET_ROW_MIN
    hi = intent.row_count_max or _TARGET_ROW_MAX

    if lo <= rows <= hi:
        return 1.0

    if rows < lo:
        ratio = rows / lo
        return max(0.0, ratio)

    # rows > hi: logaritmik düşüş
    excess = rows / hi
    return max(0.0, 1.0 - math.log10(excess) * 0.5)


def _type_score(candidate: DatasetCandidate, intent: ResearchIntent) -> float:
    """Bildirilen görev türü ile niyet örtüşüyorsa 1.0, bilinmiyorsa 0.5, farklıysa 0.0."""
    reported = (candidate.reported_task_type or "").lower()
    if not reported:
        return 0.5
    return 1.0 if reported == intent.task_type else 0.0


def _target_score(candidate: DatasetCandidate, intent: ResearchIntent) -> float:
    """Beklenen hedef değişkeni ile adayın varsayılan hedefini karşılaştırır."""
    expected = (intent.expected_target_variable or "").lower().strip()
    actual   = (candidate.default_target or "").lower().strip()

    if not expected:
        # Kaynağın hedef bildirmediği kesinleşmişse aday geriye düşer; aksi halde tarafsız.
        return 0.1 if not actual and candidate.metadata_status == "fetched" else 0.5

    if not actual:
        return 0.4   # Hedef bilinmiyor: hafif olumsuz

    if expected in actual or actual in expected:
        return 1.0   # Tam veya kısmi eşleşme

    return 0.2       # Açık uyumsuzluk


def _quality_score(candidate: DatasetCandidate) -> float:
    """Metadata tamlığına göre veri kalitesi tahmini."""
    score = 0.0
    if candidate.row_count is not None:
        score += 0.3
    if candidate.feature_count is not None:
        score += 0.3
    if candidate.description:
        score += 0.2
    if candidate.reported_task_type:
        score += 0.2
    return score
