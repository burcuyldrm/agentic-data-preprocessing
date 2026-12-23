"""
Deneyim belleği okuma endpoint'leri.

GET /memory        — Deneyim belleği girişlerini listeler.
GET /memory/stats  — Toplam giriş, profil hash ve problem türü istatistikleri.
GET /memory/experiences          — Deneme düzeyinde yapılandırılmış deneyimler (filtreli).
GET /memory/experiences/stats    — Gerçek deneyim/geri çağırma sayıları.
GET /memory/experiences/{id}     — Tek deneyim + benzerlik tanımlayıcıları.
GET /memory/retrievals           — Bellek geri çağırma kayıtları (hit/miss, benzerlik).

Paylaşım politikası: Deneyim belleği, deneysel bilginin birikmesi amacıyla
kullanıcılar arasında PAYLAŞILAN bir bilgi tabanıdır. Yalnızca toplu profil
tanımlayıcıları, strateji parametreleri ve CV metrikleri saklanır; ham veri,
satır değerleri ve held-out test sonuçları saklanmaz. Başka kullanıcının
yüklediği veri setinin adı, içerik hash'i ve hata metni gösterilmez; `q`
araması da yalnızca kullanıcının görebildiği adlarda çalışır. Geri çağırma
kayıtları (memory_retrievals) yalnızca ilgili analizin sahibine gösterilir.
Silme işlevi yoktur.
"""

from __future__ import annotations

import sqlite3
from typing import Optional

import json

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel

from src.api.dependencies import get_current_user, get_db
from src.api.params import DbInt, Offset
from src.datasets.access import (
    ACCESS_JOIN_SQL,
    ACCESSIBLE_SQL,
    VISIBLE_NAME_SQL,
    redact_retrieval_names,
)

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


class TaskMemoryStats(BaseModel):
    entries:          int
    primary_metric:   str
    higher_is_better: bool
    avg_cv_score:     Optional[float] = None
    best_cv_score:    Optional[float] = None


class MemoryStats(BaseModel):
    total_entries:    int
    unique_profiles:  int
    classification:   int
    regression:       int
    # Yalnızca sınıflandırma (macro F1). RMSE farklı ölçekte ve ters yönlüdür;
    # regresyon değerleri by_task altındadır.
    avg_cv_score:     Optional[float] = None
    best_cv_score:    Optional[float] = None
    by_task:          dict[str, TaskMemoryStats]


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
            AVG(CASE WHEN problem_type = 'classification' THEN cv_score_avg END)
                                                    AS f1_avg,
            MAX(CASE WHEN problem_type = 'classification' THEN cv_score_best END)
                                                    AS f1_best,
            AVG(CASE WHEN problem_type = 'regression' THEN cv_score_avg END)
                                                    AS rmse_avg,
            MIN(CASE WHEN problem_type = 'regression' THEN cv_score_best END)
                                                    AS rmse_best
        FROM experience_memory
        """
    ).fetchone()

    return MemoryStats(
        total_entries=row["total_entries"] or 0,
        unique_profiles=row["unique_profiles"] or 0,
        classification=row["classification"] or 0,
        regression=row["regression"] or 0,
        avg_cv_score=row["f1_avg"],
        best_cv_score=row["f1_best"],
        by_task={
            "classification": TaskMemoryStats(
                entries=row["classification"] or 0, primary_metric="macro_f1", higher_is_better=True,
                avg_cv_score=row["f1_avg"], best_cv_score=row["f1_best"],
            ),
            "regression": TaskMemoryStats(
                entries=row["regression"] or 0, primary_metric="rmse", higher_is_better=False,
                avg_cv_score=row["rmse_avg"], best_cv_score=row["rmse_best"],
            ),
        },
    )


@router.get("", response_model=list[MemoryEntry])
def list_memory(
    limit:        int            = Query(20, ge=1, le=100),
    offset:       Offset         = 0,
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

    Skor sıralamasında en iyi kayıt öndedir (macro F1 azalan, RMSE artan). Filtre
    yoksa iki metrik karşılaştırılmaz: önce sınıflandırma, sonra regresyon gelir.
    """
    where_parts: list[str] = []
    params: list = []

    if problem_type:
        where_parts.append("em.problem_type = ?")
        params.append(problem_type)

    where_sql = ("WHERE " + " AND ".join(where_parts)) if where_parts else ""
    params += [limit, offset]

    _SAFE_SORT = {
        "cv_score_avg":   "em.problem_type, CASE WHEN em.problem_type = 'regression' "
                          "THEN em.cv_score_avg ELSE -em.cv_score_avg END, em.id",
        "cv_score_best":  "em.problem_type, CASE WHEN em.problem_type = 'regression' "
                          "THEN em.cv_score_best ELSE -em.cv_score_best END, em.id",
        "attempt_count":  "em.attempt_count DESC",
        "last_updated_at": "em.last_updated_at DESC",
    }
    order_sql = _SAFE_SORT[sort_by]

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


# ---------------------------------------------------------------------------
# Yapılandırılmış deneyimler (memory_experiences)
# ---------------------------------------------------------------------------

_EXPERIENCE_FROM = (
    f"FROM memory_experiences me LEFT JOIN datasets d ON d.id = me.dataset_id {ACCESS_JOIN_SQL}"
)
_EXPERIENCE_SELECT = (
    f"SELECT me.*, {VISIBLE_NAME_SQL} AS dataset_name, d.source AS dataset_source, "
    f"{ACCESSIBLE_SQL} AS dataset_accessible {_EXPERIENCE_FROM}"
)


def _exp_row(r, user_id: int) -> dict:
    item = dict(r)
    if not item.pop("dataset_accessible"):
        # Hash içerik doğrulamaya, hata metni satır değeri sızmasına yol açabilir.
        item["dataset_hash"] = None
        item["failure_reason"] = None
    if item["user_id"] != user_id:
        item["user_id"] = None
    for key in ("profile_fingerprint", "characteristics", "strategy_json"):
        try:
            item[key] = json.loads(item[key]) if item.get(key) else None
        except (TypeError, json.JSONDecodeError):
            item[key] = None
    item["strategy"] = item.pop("strategy_json")
    item["is_best_in_run"] = bool(item.get("is_best_in_run"))
    return item


@router.get("/experiences/stats")
def experience_stats(
    current_user: dict           = Depends(get_current_user),
    conn: sqlite3.Connection     = Depends(get_db),
):
    """Gerçek deneyim ve geri çağırma sayıları (hiçbir değer üretilmez)."""
    row = conn.execute(
        """
        SELECT COUNT(*) AS total,
               SUM(status = 'success') AS successful,
               SUM(status != 'success') AS failed,
               COUNT(DISTINCT dataset_id) AS datasets,
               COUNT(DISTINCT analysis_run_id) AS runs,
               SUM(task_type = 'classification') AS classification,
               SUM(task_type = 'regression') AS regression,
               SUM(is_best_in_run) AS best_strategies
        FROM memory_experiences
        """
    ).fetchone()
    ret = conn.execute(
        """
        SELECT COUNT(*) AS total, SUM(mr.hit) AS hits
        FROM memory_retrievals mr JOIN analysis_runs ar ON ar.id = mr.analysis_run_id
        WHERE ar.user_id = ?
        """,
        (current_user["id"],),
    ).fetchone()
    total_ret = ret["total"] or 0
    hits = ret["hits"] or 0
    return {
        "total": row["total"] or 0,
        "successful": row["successful"] or 0,
        "failed": row["failed"] or 0,
        "datasets": row["datasets"] or 0,
        "runs": row["runs"] or 0,
        "classification": row["classification"] or 0,
        "regression": row["regression"] or 0,
        "best_strategies": row["best_strategies"] or 0,
        "retrievals": total_ret,
        "hits": hits,
        "misses": total_ret - hits,
        "sharing_policy": "shared_across_users_aggregate_only",
    }


@router.get("/experiences")
def list_experiences(
    limit:     int           = Query(25, ge=1, le=100),
    offset:    Offset        = 0,
    task_type: Optional[str] = Query(None, pattern="^(classification|regression)$"),
    status:    Optional[str] = Query(None, pattern="^(success|failed|invalid|rejected|failure)$"),
    q:         Optional[str] = Query(None, max_length=100),
    best_only: bool          = False,
    current_user: dict           = Depends(get_current_user),
    conn: sqlite3.Connection     = Depends(get_db),
):
    where: list[str] = []
    params: list = []
    if task_type:
        where.append("me.task_type = ?")
        params.append(task_type)
    if status == "failure":
        where.append("me.status != 'success'")
    elif status:
        where.append("me.status = ?")
        params.append(status)
    if q:
        where.append(f"({VISIBLE_NAME_SQL} LIKE ? OR me.strategy_json LIKE ?)")
        params += [f"%{q}%", f"%{q}%"]
    if best_only:
        where.append("me.is_best_in_run = 1")
    where_sql = ("WHERE " + " AND ".join(where)) if where else ""
    total = conn.execute(
        f"SELECT COUNT(*) {_EXPERIENCE_FROM} {where_sql}",
        [current_user["id"], *params],
    ).fetchone()[0]
    rows = conn.execute(
        f"{_EXPERIENCE_SELECT} {where_sql} ORDER BY me.id DESC LIMIT ? OFFSET ?",
        [current_user["id"], *params, limit, offset],
    ).fetchall()
    return {"total": total, "items": [_exp_row(r, current_user["id"]) for r in rows]}


@router.get("/experiences/{experience_id}")
def get_experience(
    experience_id: DbInt,
    current_user: dict           = Depends(get_current_user),
    conn: sqlite3.Connection     = Depends(get_db),
):
    row = conn.execute(
        f"{_EXPERIENCE_SELECT} WHERE me.id = ?",
        (current_user["id"], experience_id),
    ).fetchone()
    if row is None:
        raise HTTPException(status_code=404, detail="Deneyim bulunamadı.")
    item = _exp_row(row, current_user["id"])
    # Bu deneyimi geri çağıran (kullanıcıya ait) analizler
    used_by = []
    for r in conn.execute(
        """
        SELECT mr.analysis_run_id, mr.result_json, mr.created_at
        FROM memory_retrievals mr JOIN analysis_runs ar ON ar.id = mr.analysis_run_id
        WHERE ar.user_id = ? AND mr.hit = 1
        ORDER BY mr.id DESC LIMIT 200
        """,
        (current_user["id"],),
    ).fetchall():
        payload = json.loads(r["result_json"])
        for e in payload.get("experiences", []):
            if e.get("experience_id") == experience_id:
                used_by.append({"run_id": r["analysis_run_id"], "similarity": e.get("similarity"),
                                "reason": e.get("reason"), "created_at": r["created_at"]})
    item["retrieved_by"] = used_by
    return item


@router.get("/retrievals")
def list_retrievals(
    run_id: Optional[DbInt] = None,
    limit: int = Query(20, ge=1, le=100),
    current_user: dict           = Depends(get_current_user),
    conn: sqlite3.Connection     = Depends(get_db),
):
    """Kullanıcının analizlerine ait bellek geri çağırma kayıtları."""
    params: list = [current_user["id"], current_user["id"]]
    where = "ar.user_id = ?"
    if run_id is not None:
        where += " AND mr.analysis_run_id = ?"
        params.append(run_id)
    rows = conn.execute(
        f"""
        SELECT mr.*, {VISIBLE_NAME_SQL} AS dataset_name
        FROM memory_retrievals mr
        JOIN analysis_runs ar ON ar.id = mr.analysis_run_id
        LEFT JOIN datasets d ON d.id = ar.dataset_id
        {ACCESS_JOIN_SQL}
        WHERE {where} ORDER BY mr.id DESC LIMIT ?
        """,
        params + [limit],
    ).fetchall()
    out = []
    for r in rows:
        item = dict(r)
        item["hit"] = bool(item["hit"])
        item["result"] = redact_retrieval_names(
            conn, current_user["id"], json.loads(item.pop("result_json"))
        )
        out.append(item)
    return out
