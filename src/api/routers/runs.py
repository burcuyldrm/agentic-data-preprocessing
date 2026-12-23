"""
BE-01 — Analiz geçmişi ve rapor okuma endpoint'leri.

GET /analysis/runs                    — Kullanıcının analiz çalıştırmalarını listeler.
GET /analysis/runs/{run_id}           — Tek çalıştırma detayı (denemeler + rapor).
GET /analysis/runs/{run_id}/attempts  — Yalnızca denemeler listesi.
GET /analysis/runs/{run_id}/report    — Yalnızca nihai rapor.
GET /analysis/runs/stats              — Kullanıcının tüm çalıştırmaları için toplu istatistik.
GET /analysis/runs/compare            — Aynı veri seti/tohum için A/B/C/D karşılaştırması.
GET /analysis/runs/{run_id}/export    — Tam rapor (JSON indirme).
GET /results/{job_id}                 — FR-09: İşin sonuç raporu (results_router).
"""

from __future__ import annotations

import json
import sqlite3
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel

from src.api.dependencies import get_current_user, get_db
from src.api.licensing import LICENSE_COLUMNS_SQL, LicenseInfo, license_fields
from src.api.params import DbInt, Offset
from src.datasets.access import VISIBLE_NAME_SQL, redact_retrieval_names

router = APIRouter(prefix="/analysis/runs", tags=["analysis-history"])
results_router = APIRouter(prefix="/results", tags=["results"])


# ---------------------------------------------------------------------------
# Pydantic modelleri
# ---------------------------------------------------------------------------

class RunSummary(BaseModel):
    id: int
    status: str
    experiment_mode: str
    dataset_id:    Optional[int] = None
    job_id:        Optional[str] = None
    target_column: Optional[str] = None
    llm_mode:      Optional[str] = None
    random_seed:   Optional[int] = None
    total_duration_seconds: Optional[float] = None
    total_provider_calls:   int = 0
    cv_secondary_score:     Optional[float] = None
    final_test_secondary_score: Optional[float] = None
    primary_metric: Optional[str] = None
    memory_hit:     Optional[bool] = None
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
    decision_source:        Optional[str] = None
    rationale:              Optional[str] = None
    feedback:               Optional[dict] = None
    metrics:                Optional[dict] = None
    cv_scores_detail:       Optional[dict] = None


class ReportDetail(LicenseInfo):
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


class RunDetail(LicenseInfo):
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
    dataset_id:       Optional[int] = None
    dataset_source:   Optional[str] = None
    source_dataset_id: Optional[str] = None
    job_id:           Optional[str] = None
    target_column:    Optional[str] = None
    llm_mode:         Optional[str] = None
    termination_reason: Optional[str] = None
    termination_label:  Optional[str] = None
    user_request:     Optional[str] = None
    extended_profile: Optional[dict] = None
    protocol:         Optional[dict] = None
    memory_retrieval: Optional[dict] = None
    research:         Optional[dict] = None
    events:           list[dict] = []


class RunResult(LicenseInfo):
    """Tek çalıştırmanın (mod) FR-09 rapor bölümü."""
    run_id:              int
    experiment_mode:     str
    status:              str
    dataset_id:          Optional[int]   = None
    dataset_name:        Optional[str]   = None
    target_column:       Optional[str]   = None
    task_type:           Optional[str]   = None
    random_seed:         Optional[int]   = None
    selected_strategy:   Optional[dict]  = None
    selection_rationale: Optional[str]   = None
    primary_metric:      Optional[str]   = None
    best_cv_score:       Optional[float] = None
    final_test_primary_score:   Optional[float] = None
    final_test_secondary_score: Optional[float] = None
    final_test_metrics:  Optional[dict]  = None
    attempt_count:       int = 0
    # Deneme durumlarına göre sayım: success / failed / invalid (reddedilen) ...
    attempt_status_counts: dict[str, int] = {}
    attempts:            list[AttemptSummary] = []
    llm_call_count:      int = 0
    provider_call_count: int = 0
    duration_seconds:    Optional[float] = None
    termination_reason:  Optional[str]   = None
    error_message:       Optional[str]   = None


class JobResult(BaseModel):
    job_id:             str
    status:             str
    ready:              bool           # iş sonlandıysa True; öncesinde rapor kısmidir
    job_type:           Optional[str]   = None
    experiment_mode:    Optional[str]   = None
    error:              Optional[str]   = None
    termination_reason: Optional[str]   = None
    created_at:         Optional[str]   = None
    completed_at:       Optional[str]   = None
    # Araştırma dahil tüm işin gerçek sağlayıcı çağrıları
    llm_provider_calls: int = 0
    total_attempts:     int = 0
    # Çalıştırmaların toplam süresi (araştırma ve kuyruk bekleme hariç)
    total_duration_seconds: Optional[float] = None
    results:            list[RunResult] = []


# ---------------------------------------------------------------------------
# Ortak SQL yardımcısı
# ---------------------------------------------------------------------------

_RUN_SELECT = f"""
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
        ar.dataset_id,
        ar.user_id,
        ar.job_id,
        ar.target_column,
        ar.llm_mode,
        ar.user_request,
        ar.extended_profile,
        ar.protocol_json,
        ar.termination_reason AS run_termination_reason,
        {VISIBLE_NAME_SQL} AS dataset_name,
        d.row_count    AS dataset_rows,
        d.column_count AS dataset_columns,
        d.source       AS dataset_source,
        d.source_dataset_id,
        {LICENSE_COLUMNS_SQL},
        COALESCE(ar.task_type, dp.problem_type) AS task_type,
        rpt.cv_primary_score,
        rpt.final_test_primary_score,
        rpt.final_test_secondary_score,
        rpt.total_llm_calls,
        rpt.total_provider_calls,
        rpt.total_duration_seconds,
        rpt.termination_reason,
        (SELECT ea.cv_secondary_score FROM evaluation_attempts ea
          WHERE ea.analysis_run_id = ar.id AND ea.cv_primary_score = rpt.cv_primary_score
          ORDER BY ea.attempt_number LIMIT 1) AS cv_secondary_score,
        (SELECT mr.hit FROM memory_retrievals mr WHERE mr.analysis_run_id = ar.id
          ORDER BY mr.id DESC LIMIT 1) AS memory_hit
    FROM analysis_runs ar
    LEFT JOIN datasets         d   ON ar.dataset_id = d.id
    LEFT JOIN dataset_access da ON da.dataset_id = d.id AND da.user_id = ar.user_id
    LEFT JOIN dataset_profiles dp  ON ar.dataset_id = dp.dataset_id
        -- Profil başka kullanıcının hedefine ait olabilir; yalnızca aynı hedefte kullanılır.
        AND (ar.target_column IS NULL OR ar.target_column = dp.target_column)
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
        ea.decision_source,
        ea.rationale,
        ea.feedback_json,
        ea.metrics_json,
        ea.cv_scores_detail,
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


def _loads(value) -> Optional[dict]:
    if not value:
        return None
    try:
        return json.loads(value)
    except (TypeError, json.JSONDecodeError):
        return None


def _row_to_summary(r: sqlite3.Row) -> RunSummary:
    task = r["task_type"]
    return RunSummary(
        id=r["id"],
        status=r["status"],
        experiment_mode=r["experiment_mode"],
        dataset_id=r["dataset_id"],
        job_id=r["job_id"],
        target_column=r["target_column"],
        llm_mode=r["llm_mode"],
        random_seed=r["random_seed"],
        total_duration_seconds=r["total_duration_seconds"],
        total_provider_calls=r["total_provider_calls"] or 0,
        cv_secondary_score=r["cv_secondary_score"],
        final_test_secondary_score=r["final_test_secondary_score"],
        primary_metric=("macro_f1" if task == "classification" else "rmse") if task else None,
        memory_hit=bool(r["memory_hit"]) if r["memory_hit"] is not None else None,
        dataset_name=r["dataset_name"],
        dataset_rows=r["dataset_rows"],
        task_type=r["task_type"],
        cv_primary_score=r["cv_primary_score"],
        final_test_primary_score=r["final_test_primary_score"],
        total_llm_calls=r["total_llm_calls"] or 0,
        termination_reason=r["termination_reason"] or r["run_termination_reason"],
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
            decision_source=r["decision_source"],
            rationale=r["rationale"],
            feedback=_loads(r["feedback_json"]),
            metrics=_loads(r["metrics_json"]),
            cv_scores_detail=_loads(r["cv_scores_detail"]),
        )
        for r in rows
    ]


def _fetch_report(conn: sqlite3.Connection, run_id: int) -> Optional[ReportDetail]:
    rpt = conn.execute(
        f"""
        SELECT
            {LICENSE_COLUMNS_SQL},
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
        JOIN analysis_runs ar ON ar.id = rpt.analysis_run_id
        LEFT JOIN datasets d ON d.id = ar.dataset_id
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
        **license_fields(rpt),
    )


def _run_extras(conn: sqlite3.Connection, row: sqlite3.Row) -> dict:
    from src.agents.evaluation_agent import TERMINATION_LABELS
    from src.workflow.events import fetch_events

    retrieval = conn.execute(
        "SELECT id, hit, threshold, considered_count, result_json, created_at "
        "FROM memory_retrievals WHERE analysis_run_id = ? ORDER BY id DESC LIMIT 1",
        (row["id"],),
    ).fetchone()
    memory = None
    if retrieval:
        memory = redact_retrieval_names(
            conn, row["user_id"], _loads(retrieval["result_json"]) or {}
        )
        memory.update({"retrieval_id": retrieval["id"], "created_at": retrieval["created_at"]})

    research = None
    events: list = []
    if row["job_id"]:
        job = conn.execute("SELECT research_json FROM async_jobs WHERE job_id = ?", (row["job_id"],)).fetchone()
        if job and job["research_json"]:
            research = _loads(job["research_json"])
            if research:
                research.pop("events", None)
                research.pop("file_path", None)
        events = fetch_events(conn, row["job_id"], 0, limit=1000)
    termination = row["termination_reason"] or row["run_termination_reason"]
    return {
        "dataset_id": row["dataset_id"],
        "dataset_source": row["dataset_source"],
        "source_dataset_id": row["source_dataset_id"],
        **license_fields(row),
        "job_id": row["job_id"],
        "target_column": row["target_column"],
        "llm_mode": row["llm_mode"],
        "termination_reason": termination,
        "termination_label": TERMINATION_LABELS.get(termination or "", termination),
        "user_request": row["user_request"],
        "extended_profile": _loads(row["extended_profile"]),
        "protocol": _loads(row["protocol_json"]),
        "memory_retrieval": memory,
        "research": research,
        "events": events,
    }


@router.get("/{run_id}/export")
def export_run(
    run_id: DbInt,
    current_user: dict       = Depends(get_current_user),
    conn: sqlite3.Connection = Depends(get_db),
):
    """Tam analiz raporunu JSON olarak indirir (gerçek, kalıcı verilerden)."""
    from fastapi.responses import JSONResponse
    detail = get_run(run_id, current_user, conn)
    payload = detail.model_dump()
    payload["export_note"] = (
        "CV metrikleri strateji seçiminde kullanıldı; held-out test metrikleri yalnızca "
        "nihai değerlendirmedir ve seçime/belleğe geri beslenmemiştir."
    )
    return JSONResponse(
        content=json.loads(json.dumps(payload, default=str)),
        headers={"Content-Disposition": f'attachment; filename="adi-analysis-{run_id}.json"'},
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

def _filters(user_id, run_status, dataset_id, experiment_mode, q) -> tuple[str, list]:
    where_parts = ["ar.user_id = ?"]
    params: list = [user_id]
    if run_status:
        where_parts.append("ar.status = ?")
        params.append(run_status)
    if dataset_id is not None:
        where_parts.append("ar.dataset_id = ?")
        params.append(dataset_id)
    if experiment_mode:
        where_parts.append("ar.experiment_mode = ?")
        params.append(experiment_mode)
    if q:
        where_parts.append(f"({VISIBLE_NAME_SQL} LIKE ? OR ar.user_request LIKE ?)")
        params += [f"%{q}%", f"%{q}%"]
    return " AND ".join(where_parts), params


@router.get("/stats")
def run_stats(
    run_status: Optional[str] = Query(None, alias="status"),
    dataset_id: Optional[DbInt] = Query(None),
    experiment_mode: Optional[str] = Query(None, pattern="^[ABCD]$"),
    q: Optional[str] = Query(None, max_length=100),
    current_user: dict       = Depends(get_current_user),
    conn: sqlite3.Connection = Depends(get_db),
):
    """Kullanıcının TÜM çalıştırmaları için toplu sayımlar (son 10 kayıt değil)."""
    where_sql, params = _filters(current_user["id"], run_status, dataset_id, experiment_mode, q)
    row = conn.execute(
        f"""
        SELECT COUNT(*) AS total,
               SUM(ar.status = 'completed') AS completed,
               SUM(ar.status = 'running')   AS running,
               SUM(ar.status = 'failed')    AS failed,
               COUNT(DISTINCT ar.dataset_id) AS datasets
        FROM analysis_runs ar LEFT JOIN datasets d ON d.id = ar.dataset_id
        LEFT JOIN dataset_access da ON da.dataset_id = d.id AND da.user_id = ar.user_id
        WHERE {where_sql}
        """,
        params,
    ).fetchone()
    by_mode = {
        r["experiment_mode"]: r["n"]
        for r in conn.execute(
            f"SELECT ar.experiment_mode, COUNT(*) AS n FROM analysis_runs ar "
            f"LEFT JOIN datasets d ON d.id = ar.dataset_id "
            f"LEFT JOIN dataset_access da ON da.dataset_id = d.id AND da.user_id = ar.user_id WHERE {where_sql} GROUP BY ar.experiment_mode",
            params,
        ).fetchall()
    }
    jobs = conn.execute(
        "SELECT SUM(status = 'running') AS running, SUM(status = 'completed') AS completed, "
        "SUM(status IN ('failed','interrupted')) AS failed, COUNT(*) AS total "
        "FROM async_jobs WHERE user_id = ?",
        (current_user["id"],),
    ).fetchone()
    return {
        "total": row["total"] or 0,
        "completed": row["completed"] or 0,
        "running": row["running"] or 0,
        "failed": row["failed"] or 0,
        "datasets_analyzed": row["datasets"] or 0,
        "by_mode": by_mode,
        "jobs": {k: jobs[k] or 0 for k in ("running", "completed", "failed", "total")},
    }


@router.get("/compare")
def compare_runs(
    dataset_id: Optional[DbInt] = Query(None),
    random_seed: Optional[DbInt] = Query(None),
    current_user: dict       = Depends(get_current_user),
    conn: sqlite3.Connection = Depends(get_db),
):
    """
    A/B/C/D karşılaştırması: her (veri seti, hedef, tohum) grubu için her
    modun en son TAMAMLANMIŞ çalıştırması. Eksik modlar açıkça `null` döner;
    hiçbir değer uydurulmaz.
    """
    where = ["ar.user_id = ?", "ar.status = 'completed'"]
    params: list = [current_user["id"]]
    if dataset_id is not None:
        where.append("ar.dataset_id = ?")
        params.append(dataset_id)
    if random_seed is not None:
        where.append("ar.random_seed = ?")
        params.append(random_seed)
    rows = conn.execute(
        f"{_RUN_SELECT} WHERE {' AND '.join(where)} ORDER BY ar.id DESC",
        params,
    ).fetchall()
    groups: dict = {}
    for r in rows:
        key = (r["dataset_id"], r["target_column"], r["random_seed"])
        g = groups.setdefault(key, {
            "dataset_id": r["dataset_id"], "dataset_name": r["dataset_name"],
            "target_column": r["target_column"], "random_seed": r["random_seed"],
            "task_type": r["task_type"],
            "primary_metric": "macro_f1" if r["task_type"] == "classification" else "rmse",
            "secondary_metric": "balanced_accuracy" if r["task_type"] == "classification" else "mae",
            "higher_is_better": r["task_type"] == "classification",
            "modes": {m: None for m in "ABCD"},
        })
        mode = r["experiment_mode"]
        if g["modes"].get(mode) is None:
            best = conn.execute(
                "SELECT ps.imputation_numeric, ps.imputation_categorical, ps.scaling_method, "
                "ps.encoding_method, ps.outlier_handling, ps.feature_selection "
                "FROM analysis_reports rpt JOIN preprocessing_strategies ps ON ps.id = rpt.best_strategy_id "
                "WHERE rpt.analysis_run_id = ?", (r["id"],)
            ).fetchone()
            g["modes"][mode] = {
                "run_id": r["id"],
                "cv_primary_score": r["cv_primary_score"],
                "cv_secondary_score": r["cv_secondary_score"],
                "final_test_primary_score": r["final_test_primary_score"],
                "final_test_secondary_score": r["final_test_secondary_score"],
                "attempts": r["attempt_count"],
                "llm_calls": r["total_llm_calls"] or 0,
                "provider_calls": r["total_provider_calls"] or 0,
                "duration_seconds": r["total_duration_seconds"],
                "termination_reason": r["termination_reason"],
                "memory_hit": bool(r["memory_hit"]) if r["memory_hit"] is not None else None,
                "llm_mode": r["llm_mode"],
                "best_strategy": dict(best) if best else None,
                "finished_at": r["finished_at"],
            }
    out = []
    for g in groups.values():
        g["completed_modes"] = [m for m, v in g["modes"].items() if v is not None]
        g["complete"] = len(g["completed_modes"]) == 4
        out.append(g)
    return out


@router.get("", response_model=list[RunSummary])
def list_runs(
    limit:  int           = Query(20, ge=1, le=100),
    offset: Offset        = 0,
    run_status: Optional[str] = Query(None, alias="status"),
    dataset_id: Optional[DbInt] = Query(None),
    experiment_mode: Optional[str] = Query(None, pattern="^[ABCD]$"),
    q: Optional[str] = Query(None, max_length=100),
    current_user: dict            = Depends(get_current_user),
    conn: sqlite3.Connection      = Depends(get_db),
):
    """
    Kullanıcının analiz çalıştırmalarını son başlatılan önce gelecek şekilde listeler.
    Filtreler: status, dataset_id, experiment_mode, q (veri seti adı / istek metni).
    Sayfalama: limit/offset. Toplam sayı için GET /analysis/runs/stats.
    """
    where_sql, params = _filters(current_user["id"], run_status, dataset_id, experiment_mode, q)
    params += [limit, offset]

    rows = conn.execute(
        f"{_RUN_SELECT} WHERE {where_sql} ORDER BY ar.started_at DESC, ar.id DESC LIMIT ? OFFSET ?",
        params,
    ).fetchall()

    return [_row_to_summary(r) for r in rows]


@router.get("/{run_id}", response_model=RunDetail)
def get_run(
    run_id: DbInt,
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
    extras       = _run_extras(conn, row)

    return RunDetail(
        **extras,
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
    run_id: DbInt,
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
    run_id: DbInt,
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


# ---------------------------------------------------------------------------
# FR-09 — İş sonuç raporu
# ---------------------------------------------------------------------------

def _run_result(conn: sqlite3.Connection, row: sqlite3.Row) -> RunResult:
    attempts = _attempt_rows_to_list(conn.execute(_ATTEMPT_SELECT, (row["id"],)).fetchall())
    report   = _fetch_report(conn, row["id"]) or ReportDetail()
    counts: dict[str, int] = {}
    for a in attempts:
        counts[a.status] = counts.get(a.status, 0) + 1
    task = row["task_type"]
    return RunResult(
        run_id=row["id"],
        experiment_mode=row["experiment_mode"],
        status=row["status"],
        dataset_id=row["dataset_id"],
        dataset_name=row["dataset_name"],
        target_column=row["target_column"],
        task_type=task,
        random_seed=row["random_seed"],
        selected_strategy=report.best_strategy,
        selection_rationale=report.selection_rationale,
        primary_metric=("macro_f1" if task == "classification" else "rmse") if task else None,
        best_cv_score=report.cv_primary_score,
        final_test_primary_score=report.final_test_primary_score,
        final_test_secondary_score=report.final_test_secondary_score,
        final_test_metrics=report.final_test_metrics_detail,
        attempt_count=len(attempts),
        attempt_status_counts=counts,
        attempts=attempts,
        llm_call_count=report.total_llm_calls,
        provider_call_count=report.total_provider_calls,
        duration_seconds=report.total_duration_seconds,
        termination_reason=row["termination_reason"] or row["run_termination_reason"],
        error_message=row["error_message"],
        **license_fields(row),
    )


@results_router.get("/{job_id}", response_model=JobResult)
def get_job_result(
    job_id: str,
    current_user: dict       = Depends(get_current_user),
    conn: sqlite3.Connection = Depends(get_db),
):
    """
    İşin yapılandırılmış sonuç raporu: seçilen strateji ve gerekçesi, tüm
    denemeler, nihai test skoru, LLM çağrısı, süre ve deneme sayısı.

    Toplu (A/B/C/D) işlerde `results` her mod için bir bölüm içerir. İş henüz
    bitmediyse `ready: false` döner ve bölümler kısmi olabilir.
    Bilinmeyen veya başka kullanıcıya ait `job_id` için HTTP 404 döner.
    """
    from src.workflow.events import TERMINAL_JOB_STATUSES

    job = conn.execute(
        "SELECT * FROM async_jobs WHERE job_id = ? AND user_id = ?", (job_id, current_user["id"])
    ).fetchone()
    if job is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"İş bulunamadı: job_id={job_id}",
        )
    rows = conn.execute(
        f"{_RUN_SELECT} WHERE ar.job_id = ? AND ar.user_id = ? ORDER BY ar.id",
        (job_id, current_user["id"]),
    ).fetchall()
    results   = [_run_result(conn, r) for r in rows]
    durations = [r.duration_seconds for r in results if r.duration_seconds is not None]
    return JobResult(
        job_id=job["job_id"],
        status=job["status"],
        ready=job["status"] in TERMINAL_JOB_STATUSES,
        job_type=job["job_type"],
        experiment_mode=job["experiment_mode"],
        error=job["error_message"],
        termination_reason=job["termination_reason"],
        created_at=job["created_at"],
        completed_at=job["completed_at"],
        llm_provider_calls=job["llm_calls_used"] or 0,
        total_attempts=sum(r.attempt_count for r in results),
        total_duration_seconds=round(sum(durations), 3) if durations else None,
        results=results,
    )
