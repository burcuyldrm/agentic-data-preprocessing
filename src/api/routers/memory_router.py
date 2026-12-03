"""
Deneyim belleği okuma endpoint'leri.

GET /memory        — Deneyim belleği girişlerini listeler.
GET /memory/stats  — Toplam giriş, profil hash ve problem türü istatistikleri.
"""

from __future__ import annotations

import sqlite3
from typing import Optional

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel

from src.api.dependencies import get_current_user, get_db

router = APIRouter(prefix="/memory", tags=["experience-memory"])


# ---------------------------------------------------------------------------
# Pydantic modelleri
# ---------------------------------------------------------------------------

class MemoryEntry(BaseModel):
    id:                   int
    profile_hash:         str
    strategy_id:          int
    problem_type:         str
    cv_score_avg:         float
    cv_score_best:        float
    attempt_count:        int
    success_count:        int
    success_rate:         float
    avg_duration_seconds: Optional[float] = None
    last_updated_at:      str
    imputation_numeric:     Optional[str] = None
    imputation_categorical: Optional[str] = None
    scaling_method:         Optional[str] = None
    encoding_method:        Optional[str] = None
    outlier_handling:       Optional[str] = None
    feature_selection:      Optional[str] = None


class MemoryStats(BaseModel):
    total_entries:    int
    unique_profiles:  int
    classification:   int
    regression:       int
    avg_cv_score:     Optional[float] = None
    best_cv_score:    Optional[float] = None


# ---------------------------------------------------------------------------
# Endpoint'ler
# ---------------------------------------------------------------------------

@router.get("/stats", response_model=MemoryStats)
def get_memory_stats(
    current_user: dict           = Depends(get_current_user),
    conn: sqlite3.Connection     = Depends(get_db),
):
    """
    Deneyim belleğinin özet istatistiklerini döndürür.
    """
    row = conn.execute(
        """
        SELECT
            COUNT(*)                                AS total_entries,
            COUNT(DISTINCT profile_hash)            AS unique_profiles,
            SUM(CASE WHEN problem_type = 'classification' THEN 1 ELSE 0 END)
                                                    AS classification,
            SUM(CASE WHEN problem_type = 'regression'     THEN 1 ELSE 0 END)
                                                    AS regression,
            AVG(cv_score_avg)                       AS avg_cv_score,
            MAX(cv_score_best)                      AS best_cv_score
        FROM experience_memory
        """
    ).fetchone()

    return MemoryStats(
        total_entries=row["total_entries"] or 0,
        unique_profiles=row["unique_profiles"] or 0,
        classification=row["classification"] or 0,
        regression=row["regression"] or 0,
        avg_cv_score=row["avg_cv_score"],
        best_cv_score=row["best_cv_score"],
    )


@router.get("", response_model=list[MemoryEntry])
def list_memory(
    limit:        int            = Query(20, ge=1, le=100),
    offset:       int            = Query(0,  ge=0),
    problem_type: Optional[str]  = Query(None, pattern="^(classification|regression)$"),
    sort_by:      str            = Query("cv_score_avg", pattern="^(cv_score_avg|cv_score_best|attempt_count|last_updated_at)$"),
    current_user: dict           = Depends(get_current_user),
    conn: sqlite3.Connection     = Depends(get_db),
):
    """
    Deneyim belleği girişlerini listeler. Strateji detayları dahil.

    Filtreler:
      - `problem_type`: classification veya regression
      - `sort_by`: cv_score_avg | cv_score_best | attempt_count | last_updated_at
    """
    where_parts: list[str] = []
    params: list = []

    if problem_type:
        where_parts.append("em.problem_type = ?")
        params.append(problem_type)

    where_sql = ("WHERE " + " AND ".join(where_parts)) if where_parts else ""
    params += [limit, offset]

    _SAFE_SORT = {
        "cv_score_avg":   "em.cv_score_avg DESC",
        "cv_score_best":  "em.cv_score_best DESC",
        "attempt_count":  "em.attempt_count DESC",
        "last_updated_at": "em.last_updated_at DESC",
    }
    order_sql = _SAFE_SORT.get(sort_by, "em.cv_score_avg DESC")

    rows = conn.execute(
        f"""
        SELECT
            em.id,
            em.profile_hash,
            em.strategy_id,
            em.problem_type,
            em.cv_score_avg,
            em.cv_score_best,
            em.attempt_count,
            em.success_count,
            CASE
                WHEN em.attempt_count > 0
                THEN ROUND(CAST(em.success_count AS REAL) / em.attempt_count, 4)
                ELSE 0.0
            END                      AS success_rate,
            em.avg_duration_seconds,
            em.last_updated_at,
            ps.imputation_numeric,
            ps.imputation_categorical,
            ps.scaling_method,
            ps.encoding_method,
            ps.outlier_handling,
            ps.feature_selection
        FROM experience_memory em
        JOIN preprocessing_strategies ps ON em.strategy_id = ps.id
        {where_sql}
        ORDER BY {order_sql}
        LIMIT ? OFFSET ?
        """,
        params,
    ).fetchall()

    return [
        MemoryEntry(
            id=r["id"],
            profile_hash=r["profile_hash"],
            strategy_id=r["strategy_id"],
            problem_type=r["problem_type"],
            cv_score_avg=r["cv_score_avg"],
            cv_score_best=r["cv_score_best"],
            attempt_count=r["attempt_count"],
            success_count=r["success_count"],
            success_rate=r["success_rate"],
            avg_duration_seconds=r["avg_duration_seconds"],
            last_updated_at=r["last_updated_at"],
            imputation_numeric=r["imputation_numeric"],
            imputation_categorical=r["imputation_categorical"],
            scaling_method=r["scaling_method"],
            encoding_method=r["encoding_method"],
            outlier_handling=r["outlier_handling"],
            feature_selection=r["feature_selection"],
        )
        for r in rows
    ]
