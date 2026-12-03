"""
FR-07 — Analiz çalıştırma endpoint'leri.

POST /analysis/run            — Senkron: CSV dosyasını alır, orkestrasyonu bloklar
                                ve en iyi stratejiyi döndürür.
POST /analysis/run-async      — BE-02: Arka planda başlatır; hemen job_id döner.
GET  /analysis/status/{job_id} — BE-02: Arka plan işinin durumunu sorgular.
                                 Yalnızca işin sahibi kullanıcı sorgulayabilir.
"""

from __future__ import annotations

import logging
import os
import sqlite3
import tempfile
import threading
import uuid
from typing import Optional

from fastapi import APIRouter, BackgroundTasks, Depends, File, Form, HTTPException, UploadFile, status
from pydantic import BaseModel

import src.config as config
from src.api.dependencies import get_current_user, get_db
from src.core.utils import utc_now as _utc_now
from src.orchestrator import Orchestrator, OrchestratorConfig

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/analysis", tags=["analysis"])

_VALID_MODES = {"A", "B", "C", "D"}


# ---------------------------------------------------------------------------
# Pydantic modelleri
# ---------------------------------------------------------------------------

class RunResponse(BaseModel):
    status:              str
    run_id:              Optional[int]
    task_type:           str
    best_strategy:       Optional[dict]
    best_cv_score:       Optional[float]
    primary_metric:      Optional[str]
    final_test_scores:   Optional[dict]
    total_attempts:      int
    total_duration_secs: float
    total_llm_calls:     int           = 0
    provider_calls:      int           = 0
    termination_reason:  str           = ""
    llm_fallback_used:   bool          = False
    error_message:       Optional[str] = None


class AsyncRunResponse(BaseModel):
    job_id: str
    status: str           # "running"


class JobStatusResponse(BaseModel):
    job_id:  str
    status:  str           # "running" | "completed" | "failed" | "interrupted"
    run_id:  Optional[int] = None
    error:   Optional[str] = None


# ---------------------------------------------------------------------------
# SQLite iş kaydı yardımcıları (BE-02)
# ---------------------------------------------------------------------------

def _create_job(conn: sqlite3.Connection, job_id: str, user_id: int) -> None:
    conn.execute(
        """
        INSERT INTO async_jobs (job_id, user_id, status, current_stage, started_at)
        VALUES (?, ?, 'running', 'queued', ?)
        """,
        (job_id, user_id, _utc_now()),
    )
    conn.commit()


def _complete_job(
    conn: sqlite3.Connection,
    job_id: str,
    run_id: Optional[int],
    final_status: str,
    error: Optional[str] = None,
    termination_reason: Optional[str] = None,
) -> None:
    conn.execute(
        """
        UPDATE async_jobs
        SET status = ?,
            run_id = ?,
            error_message = ?,
            termination_reason = ?,
            current_stage = 'done',
            completed_at = ?
        WHERE job_id = ?
        """,
        (final_status, run_id, error, termination_reason, _utc_now(), job_id),
    )
    conn.commit()


def _get_job_for_user(
    conn: sqlite3.Connection, job_id: str, user_id: int
) -> Optional[sqlite3.Row]:
    return conn.execute(
        "SELECT job_id, user_id, run_id, status, error_message "
        "FROM async_jobs WHERE job_id = ?",
        (job_id,),
    ).fetchone()


# ---------------------------------------------------------------------------
# Senkron analiz
# ---------------------------------------------------------------------------

@router.post("/run", response_model=RunResponse, status_code=status.HTTP_200_OK)
def run_analysis(
    file:            UploadFile = File(...),
    target:          str        = Form(...),
    experiment_mode: str        = Form("C"),
    max_attempts:    int        = Form(5),
    random_seed:     int        = Form(42),
    current_user: dict = Depends(get_current_user),
):
    """
    CSV dosyasını alır, önişleme orkestrasyonunu çalıştırır
    ve en iyi stratejiyi döndürür.

    - `file`            : CSV dosyası (multipart/form-data)
    - `target`          : Hedef sütun adı
    - `experiment_mode` : A/B/C/D (varsayılan C)
    - `max_attempts`    : Maksimum deneme sayısı (1–10)
    - `random_seed`     : Rastgelelik tohumu
    """
    if experiment_mode not in _VALID_MODES:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=f"Geçersiz experiment_mode. Geçerli değerler: {sorted(_VALID_MODES)}",
        )
    if not (1 <= max_attempts <= 10):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="max_attempts 1 ile 10 arasında olmalıdır.",
        )

    suffix = os.path.splitext(file.filename or "upload.csv")[1] or ".csv"
    with tempfile.NamedTemporaryFile(delete=False, suffix=suffix) as tmp:
        tmp.write(file.file.read())
        tmp_path = tmp.name

    try:
        cfg    = OrchestratorConfig(
            max_attempts    = max_attempts,
            experiment_mode = experiment_mode,
            random_seed     = random_seed,
        )
        orch   = Orchestrator(config=cfg)
        result = orch.run(
            csv_path     = tmp_path,
            target       = target,
            db_path      = config.DB_PATH,
            user_id      = current_user["id"],
        )
    finally:
        os.unlink(tmp_path)

    return RunResponse(
        status              = result.status,
        run_id              = result.run_id,
        task_type           = result.task_type,
        best_strategy       = result.best_strategy,
        best_cv_score       = result.best_cv_score,
        primary_metric      = result.primary_metric,
        final_test_scores   = result.final_test_scores,
        total_attempts      = len(result.attempts),
        total_duration_secs = result.total_duration_secs,
        total_llm_calls     = result.total_llm_calls,
        provider_calls      = result.provider_calls,
        termination_reason  = result.termination_reason,
        llm_fallback_used   = result.llm_fallback_used,
        error_message       = result.error_message,
    )


# ---------------------------------------------------------------------------
# BE-02 — Asenkron analiz (arka plan iş kaydı SQLite'ta)
# ---------------------------------------------------------------------------

def _run_analysis_in_background(
    job_id:          str,
    tmp_path:        str,
    target:          str,
    experiment_mode: str,
    max_attempts:    int,
    random_seed:     int,
    user_id:         int,
) -> None:
    """
    Arka planda orkestrasyonu çalıştırır.
    İş sonucu SQLite async_jobs tablosuna yazılır (kalıcı).
    """
    from src.persistence.db import init_db as _init_db  # döngüsel importu önlemek için

    conn: Optional[sqlite3.Connection] = None
    try:
        conn = _init_db(config.DB_PATH)
        cfg  = OrchestratorConfig(
            max_attempts    = max_attempts,
            experiment_mode = experiment_mode,
            random_seed     = random_seed,
        )
        result = Orchestrator(config=cfg).run(
            csv_path = tmp_path,
            target   = target,
            db_path  = config.DB_PATH,
            user_id  = user_id,
        )
        _complete_job(
            conn, job_id, result.run_id,
            final_status       = result.status,
            error              = result.error_message,
            termination_reason = result.termination_reason,
        )
    except Exception as exc:
        logger.error("Arka plan analiz hatası (job_id=%s): %s", job_id, exc, exc_info=True)
        if conn is not None:
            try:
                _complete_job(conn, job_id, None, "failed", error=str(exc))
            except Exception:
                pass
    finally:
        try:
            os.unlink(tmp_path)
        except OSError:
            pass
        if conn is not None:
            try:
                conn.close()
            except Exception:
                pass


@router.post(
    "/run-async",
    response_model=AsyncRunResponse,
    status_code=status.HTTP_202_ACCEPTED,
)
def run_analysis_async(
    file:             UploadFile     = File(...),
    target:           str            = Form(...),
    experiment_mode:  str            = Form("C"),
    max_attempts:     int            = Form(5),
    random_seed:      int            = Form(42),
    background_tasks: BackgroundTasks = BackgroundTasks(),
    current_user:     dict           = Depends(get_current_user),
    conn:             sqlite3.Connection = Depends(get_db),
):
    """
    Analizi arka planda başlatır ve hemen `job_id` döndürür (HTTP 202).

    İş kaydı SQLite'ta tutulur; sunucu yeniden başlatılsa da durum korunur.
    İstemci `GET /analysis/status/{job_id}` ile ilerlemeyi takip edebilir.
    """
    if experiment_mode not in _VALID_MODES:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=f"Geçersiz experiment_mode. Geçerli değerler: {sorted(_VALID_MODES)}",
        )
    if not (1 <= max_attempts <= 10):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="max_attempts 1 ile 10 arasında olmalıdır.",
        )

    suffix  = os.path.splitext(file.filename or "upload.csv")[1] or ".csv"
    with tempfile.NamedTemporaryFile(delete=False, suffix=suffix) as tmp:
        tmp.write(file.file.read())
        tmp_path = tmp.name

    job_id = str(uuid.uuid4())
    _create_job(conn, job_id, current_user["id"])

    background_tasks.add_task(
        _run_analysis_in_background,
        job_id          = job_id,
        tmp_path        = tmp_path,
        target          = target,
        experiment_mode = experiment_mode,
        max_attempts    = max_attempts,
        random_seed     = random_seed,
        user_id         = current_user["id"],
    )

    return AsyncRunResponse(job_id=job_id, status="running")


@router.get("/status/{job_id}", response_model=JobStatusResponse)
def get_job_status(
    job_id:       str,
    current_user: dict               = Depends(get_current_user),
    conn:         sqlite3.Connection = Depends(get_db),
):
    """
    Arka plan analiz işinin anlık durumunu döndürür.

    - `status: "running"`     — İş devam ediyor.
    - `status: "completed"`   — İş tamamlandı; `run_id` ile rapor sorgulanabilir.
    - `status: "failed"`      — İş başarısız oldu; `error` alanında açıklama bulunur.
    - `status: "interrupted"` — Sunucu yeniden başlatıldıktan sonra tamamlanamayan iş.

    Bilinmeyen veya başka kullanıcıya ait `job_id` için HTTP 404 döner.
    """
    row = _get_job_for_user(conn, job_id, current_user["id"])

    if row is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"İş bulunamadı: job_id={job_id}",
        )

    # NFR-04: Sahiplik kontrolü — başka kullanıcı erişemez
    if row["user_id"] != current_user["id"]:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"İş bulunamadı: job_id={job_id}",
        )

    return JobStatusResponse(
        job_id = job_id,
        status = row["status"],
        run_id = row["run_id"],
        error  = row["error_message"],
    )


# ---------------------------------------------------------------------------
# Sunucu başlangıcında yarıda kalan işleri "interrupted" olarak işaretle
# ---------------------------------------------------------------------------

def mark_interrupted_jobs(db_path: str) -> int:
    """
    Uygulama başlatılırken hâlâ 'running' kalan eski işleri
    'interrupted' olarak işaretler.

    Bu işler tamamlanamadı; yanlışlıkla 'completed' gösterilmemeli.
    Returns: güncellenen kayıt sayısı
    """
    from src.persistence.db import init_db as _init_db

    conn = _init_db(db_path)
    try:
        cur = conn.execute(
            "UPDATE async_jobs SET status = 'interrupted', "
            "completed_at = ? WHERE status = 'running'",
            (_utc_now(),),
        )
        conn.commit()
        return cur.rowcount
    finally:
        conn.close()
