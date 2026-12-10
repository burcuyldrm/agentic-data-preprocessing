"""
Veri seti adayları deterministik puanlama / sıralama modülü.

Puanlama bileşenleri (toplam 1.0):
  - keyword_score  (0.50): anahtar kelime eşleşme yoğunluğu
  - size_score     (0.30): satır sayısı hedef aralıkta mı?
  - type_score     (0.20): bildirilen görev türü intent ile örtüşüyor mu?
"""

from __future__ import annotations

import math

from src.agents.schemas import DatasetCandidate, ResearchIntent

_TARGET_ROW_MIN = 500
_TARGET_ROW_MAX = 100_000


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
    kw_score   = _keyword_score(candidate, intent)
    sz_score   = _size_score(candidate, intent)
    type_score = _type_score(candidate, intent)

    total = round(0.50 * kw_score + 0.30 * sz_score + 0.20 * type_score, 4)
    return candidate.model_copy(update={"score": total})


def _keyword_score(candidate: DatasetCandidate, intent: ResearchIntent) -> float:
    """Anahtar kelimelerin kaç tanesinin veri seti adında geçtiğinin oranı."""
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
