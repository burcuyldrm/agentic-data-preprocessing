"""
BE-01 — Analiz geçmişi ve rapor okuma endpoint'leri.

GET /analysis/runs                    — Kullanıcının analiz çalıştırmalarını listeler.
GET /analysis/runs/{run_id}           — Tek çalıştırma detayı (denemeler + rapor).
GET /analysis/runs/{run_id}/attempts  — Yalnızca denemeler listesi.
GET /analysis/runs/{run_id}/report    — Yalnızca nihai rapor.
"""

from __future__ import annotations

import json
import sqlite3
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel

from src.api.dependencies import get_current_user, get_db

router = APIRouter(prefix="/analysis/runs", tags=["analysis-history"])


# ---------------------------------------------------------------------------
# Pydantic modelleri
# ---------------------------------------------------------------------------

class RunSummary(BaseModel):
    id: int
    status: str
    experiment_mode: str
    dataset_name: Optional[str] = None
    dataset_rows:  Optional[int] = None
    task_type:     Optional[str] = None
    cv_primary_score:         Optional[float] = None
    final_test_primary_score: Optional[float] = None
    total_llm_calls:   int = 0
    termination_reason: Optional[str] = None
    attempt_count: int
    max_attempts:  int
    started_at:    str
    finished_at:   Optional[str] = None
    error_message: Optional[str] = None


class AttemptSummary(BaseModel):
    attempt_number:      int
    strategy_id:         int
    model_type:          str
    primary_metric_name: str
    cv_primary_score:    Optional[float] = None
    cv_secondary_score:  Optional[float] = None
    duration_seconds:    Optional[float] = None
    llm_call_count:      int = 0
    status:              str
    error_message:       Optional[str] = None
    imputation_numeric:     Optional[str] = None
    imputation_categorical: Optional[str] = None
    scaling_method:         Optional[str] = None
    encoding_method:        Optional[str] = None
    outlier_handling:       Optional[str] = None
    feature_selection:      Optional[str] = None


class ReportDetail(BaseModel):
    best_strategy_id:           Optional[int]   = None
    final_test_primary_score:   Optional[float] = None
    final_test_secondary_score: Optional[float] = None
    final_test_metrics_detail:  Optional[dict]  = None
    cv_primary_score:           Optional[float] = None
    total_attempts:             int = 0
    total_duration_seconds:     Optional[float] = None
    total_llm_calls:            int = 0
    total_provider_calls:       int = 0
    termination_reason:         Optional[str]   = None
    selection_rationale:        Optional[str]   = None
    report_created_at:          str = ""
    best_strategy:              Optional[dict]  = None


class RunDetail(BaseModel):
    id:               int
    status:           str
    experiment_mode:  str
    dataset_name:     Optional[str] = None
    dataset_rows:     Optional[int] = None
    dataset_columns:  Optional[int] = None
    task_type:        Optional[str] = None
    attempt_count:    int
    max_attempts:     int
    max_llm_calls:    int
    random_seed:      int
    started_at:       str
    finished_at:      Optional[str] = None
    error_message:    Optional[str] = None
    attempts:         list[AttemptSummary] = []
    report:           Optional[ReportDetail] = None


# ---------------------------------------------------------------------------
# Ortak SQL yardımcısı
# ---------------------------------------------------------------------------

_RUN_SELECT = """
    SELECT
        ar.id,
        ar.status,
        ar.experiment_mode,
        ar.attempt_count,
        ar.max_attempts,
        ar.max_llm_calls,
        ar.random_seed,
        ar.started_at,
        ar.finished_at,
        ar.error_message,
        d.name         AS dataset_name,
        d.row_count    AS dataset_rows,
        d.column_count AS dataset_columns,
        dp.problem_type AS task_type,
        rpt.cv_primary_score,
        rpt.final_test_primary_score,
        rpt.total_llm_calls,
        rpt.termination_reason
    FROM analysis_runs ar
    LEFT JOIN datasets         d   ON ar.dataset_id = d.id
    LEFT JOIN dataset_profiles dp  ON ar.dataset_id = dp.dataset_id
    LEFT JOIN analysis_reports rpt ON ar.id = rpt.analysis_run_id
"""

_ATTEMPT_SELECT = """
    SELECT
        ea.attempt_number,
        ea.strategy_id,
        ea.model_type,
        ea.primary_metric_name,
        ea.cv_primary_score,
        ea.cv_secondary_score,
        ea.duration_seconds,
        ea.llm_call_count,
        ea.status,
        ea.error_message,
        ps.imputation_numeric,
        ps.imputation_categorical,
        ps.scaling_method,
        ps.encoding_method,
        ps.outlier_handling,
        ps.feature_selection
    FROM evaluation_attempts ea
    JOIN preprocessing_strategies ps ON ea.strategy_id = ps.id
    WHERE ea.analysis_run_id = ?
    ORDER BY ea.attempt_number
"""


def _row_to_summary(r: sqlite3.Row) -> RunSummary:
    return RunSummary(
        id=r["id"],
        status=r["status"],
        experiment_mode=r["experiment_mode"],
        dataset_name=r["dataset_name"],
        dataset_rows=r["dataset_rows"],
        task_type=r["task_type"],
        cv_primary_score=r["cv_primary_score"],
        final_test_primary_score=r["final_test_primary_score"],
        total_llm_calls=r["total_llm_calls"] or 0,
        termination_reason=r["termination_reason"],
        attempt_count=r["attempt_count"],
        max_attempts=r["max_attempts"],
        started_at=r["started_at"],
        finished_at=r["finished_at"],
        error_message=r["error_message"],
    )


def _attempt_rows_to_list(rows) -> list[AttemptSummary]:
    return [
        AttemptSummary(
            attempt_number=r["attempt_number"],
            strategy_id=r["strategy_id"],
            model_type=r["model_type"],
            primary_metric_name=r["primary_metric_name"],
            cv_primary_score=r["cv_primary_score"],
            cv_secondary_score=r["cv_secondary_score"],
            duration_seconds=r["duration_seconds"],
            llm_call_count=r["llm_call_count"] or 0,
            status=r["status"],
            error_message=r["error_message"],
            imputation_numeric=r["imputation_numeric"],
            imputation_categorical=r["imputation_categorical"],
            scaling_method=r["scaling_method"],
            encoding_method=r["encoding_method"],
            outlier_handling=r["outlier_handling"],
            feature_selection=r["feature_selection"],
        )
        for r in rows
    ]


def _fetch_report(conn: sqlite3.Connection, run_id: int) -> Optional[ReportDetail]:
    rpt = conn.execute(
        """
        SELECT
            rpt.best_strategy_id,
            rpt.final_test_primary_score,
            rpt.final_test_secondary_score,
            rpt.final_test_metrics_detail,
            rpt.cv_primary_score,
            rpt.total_attempts,
            rpt.total_duration_seconds,
            rpt.total_llm_calls,
            rpt.total_provider_calls,
            rpt.termination_reason,
            rpt.selection_rationale,
            rpt.report_created_at,
            ps.imputation_numeric,
            ps.imputation_categorical,
            ps.scaling_method,
            ps.encoding_method,
            ps.outlier_handling,
            ps.feature_selection
        FROM analysis_reports rpt
        LEFT JOIN preprocessing_strategies ps ON rpt.best_strategy_id = ps.id
        WHERE rpt.analysis_run_id = ?
        """,
        (run_id,),
    ).fetchone()

    if rpt is None:
        return None

    best_strategy: Optional[dict] = None
    if rpt["best_strategy_id"] is not None and rpt["imputation_numeric"] is not None:
        best_strategy = {
            "imputation_numeric":     rpt["imputation_numeric"],
            "imputation_categorical": rpt["imputation_categorical"],
            "scaling_method":         rpt["scaling_method"],
            "encoding_method":        rpt["encoding_method"],
            "outlier_handling":       rpt["outlier_handling"],
            "feature_selection":      rpt["feature_selection"],
        }

    metrics_detail: Optional[dict] = None
    if rpt["final_test_metrics_detail"]:
        try:
            metrics_detail = json.loads(rpt["final_test_metrics_detail"])
        except (json.JSONDecodeError, TypeError):
            pass

    return ReportDetail(
        best_strategy_id=rpt["best_strategy_id"],
        final_test_primary_score=rpt["final_test_primary_score"],
        final_test_secondary_score=rpt["final_test_secondary_score"],
        final_test_metrics_detail=metrics_detail,
        cv_primary_score=rpt["cv_primary_score"],
        total_attempts=rpt["total_attempts"] or 0,
        total_duration_seconds=rpt["total_duration_seconds"],
        total_llm_calls=rpt["total_llm_calls"] or 0,
        total_provider_calls=rpt["total_provider_calls"] or 0,
        termination_reason=rpt["termination_reason"],
        selection_rationale=rpt["selection_rationale"],
        report_created_at=rpt["report_created_at"] or "",
        best_strategy=best_strategy,
    )


def _assert_run_owner(
    conn: sqlite3.Connection, run_id: int, user_id: int
) -> sqlite3.Row:
    row = conn.execute(
        "SELECT id FROM analysis_runs WHERE id = ? AND user_id = ?",
        (run_id, user_id),
    ).fetchone()
    if row is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Analiz çalıştırması bulunamadı: id={run_id}",
        )
    return row


# ---------------------------------------------------------------------------
# Endpoint'ler
# ---------------------------------------------------------------------------

@router.get("", response_model=list[RunSummary])
def list_runs(
    limit:  int           = Query(20, ge=1, le=100),
    offset: int           = Query(0,  ge=0),
    run_status: Optional[str] = Query(None, alias="status"),
    current_user: dict            = Depends(get_current_user),
    conn: sqlite3.Connection      = Depends(get_db),
):
    """
    Kullanıcının analiz çalıştırmalarını son başlatılan önce gelecek şekilde listeler.
    İsteğe bağlı `status` filtresi: pending | running | completed | failed | cancelled.
    Sayfalama: limit/offset.
    """
    where_parts = ["ar.user_id = ?"]
    params: list = [current_user["id"]]

    if run_status:
        where_parts.append("ar.status = ?")
        params.append(run_status)

    where_sql = " AND ".join(where_parts)
    params += [limit, offset]

    rows = conn.execute(
        f"{_RUN_SELECT} WHERE {where_sql} ORDER BY ar.started_at DESC LIMIT ? OFFSET ?",
        params,
    ).fetchall()

    return [_row_to_summary(r) for r in rows]


@router.get("/{run_id}", response_model=RunDetail)
def get_run(
    run_id: int,
    current_user: dict           = Depends(get_current_user),
    conn: sqlite3.Connection     = Depends(get_db),
):
    """
    Tek çalıştırma detayı: temel bilgiler, tüm denemeler ve nihai rapor.
    Çalıştırma mevcut değilse veya kullanıcıya ait değilse HTTP 404 döner.
    """
    _assert_run_owner(conn, run_id, current_user["id"])

    row = conn.execute(
        f"{_RUN_SELECT} WHERE ar.id = ?",
        (run_id,),
    ).fetchone()

    attempt_rows = conn.execute(_ATTEMPT_SELECT, (run_id,)).fetchall()
    report       = _fetch_report(conn, run_id)

    return RunDetail(
        id=row["id"],
        status=row["status"],
        experiment_mode=row["experiment_mode"],
        dataset_name=row["dataset_name"],
        dataset_rows=row["dataset_rows"],
        dataset_columns=row["dataset_columns"],
        task_type=row["task_type"],
        attempt_count=row["attempt_count"],
        max_attempts=row["max_attempts"],
        max_llm_calls=row["max_llm_calls"],
        random_seed=row["random_seed"],
        started_at=row["started_at"],
        finished_at=row["finished_at"],
        error_message=row["error_message"],
        attempts=_attempt_rows_to_list(attempt_rows),
        report=report,
    )


@router.get("/{run_id}/attempts", response_model=list[AttemptSummary])
def get_attempts(
    run_id: int,
    current_user: dict       = Depends(get_current_user),
    conn: sqlite3.Connection = Depends(get_db),
):
    """
    Çalıştırmaya ait değerlendirme denemelerini döndürür.
    Deneme yoksa boş liste döner.
    """
    _assert_run_owner(conn, run_id, current_user["id"])
    rows = conn.execute(_ATTEMPT_SELECT, (run_id,)).fetchall()
    return _attempt_rows_to_list(rows)


@router.get("/{run_id}/report", response_model=ReportDetail)
def get_report(
    run_id: int,
    current_user: dict       = Depends(get_current_user),
    conn: sqlite3.Connection = Depends(get_db),
):
    """
    Çalıştırmanın nihai analiz raporunu döndürür.
    Rapor henüz oluşturulmamışsa HTTP 404 döner.
    """
    _assert_run_owner(conn, run_id, current_user["id"])
    report = _fetch_report(conn, run_id)
    if report is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Rapor henüz oluşturulmadı: run_id={run_id}",
        )
    return report
