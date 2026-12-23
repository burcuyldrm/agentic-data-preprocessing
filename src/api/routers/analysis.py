"""
FR-07 — Analiz çalıştırma endpoint'leri.

POST /analysis/run            — Senkron: CSV dosyasını alır, orkestrasyonu bloklar
                                ve en iyi stratejiyi döndürür.
POST /analysis/run-async      — BE-02: Arka planda başlatır; hemen job_id döner.
GET  /analysis/status/{job_id} — BE-02: Arka plan işinin durumunu sorgular.
                                 Yalnızca işin sahibi kullanıcı sorgulayabilir.
POST /analysis/jobs            — Birleşik çok ajanlı iş akışı (araştırma sorgusu veya
                                 kayıtlı veri seti; tek mod veya A/B/C/D toplu).
GET  /analysis/jobs            — Kullanıcının işlerini listeler.
GET  /analysis/jobs/{job_id}/events — Kalıcı iş akışı olayları (after=seq ile artımlı).
"""

from __future__ import annotations

import logging
import os
import sqlite3
import threading
import hashlib
import json
import uuid
from datetime import datetime, timedelta, timezone
from typing import Literal, Optional

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile, status
from pydantic import BaseModel, Field

import src.config as config
from src.api.dependencies import get_current_user, get_db
from src.api.params import MAX_RANDOM_SEED, DbInt, Offset, ResearchConstraints
from src.core.utils import utc_now as _utc_now
from src.datasets.access import can_access_dataset
from src.orchestrator import Orchestrator, OrchestratorConfig
from src.workflow.events import TERMINAL_JOB_STATUSES, derive_agent_states, fetch_events
from src.workflow.executor import job_executor
from src.workflow.runner import UNEXPECTED_JOB_ERROR, WORKFLOW_LLM_BUDGET, run_workflow_job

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
    # Birleşik iş akışı alanları
    job_type:           Optional[str] = None
    phase:              Optional[str] = None   # queued | running | done (+ son olay türü)
    current_stage:      Optional[str] = None
    current_agent:      Optional[str] = None
    experiment_mode:    Optional[str] = None
    dataset_id:         Optional[int] = None
    attempt_count:      int = 0
    llm_calls_used:     int = 0
    llm_budget:         int = WORKFLOW_LLM_BUDGET
    termination_reason: Optional[str] = None
    created_at:         Optional[str] = None
    started_at:         Optional[str] = None
    updated_at:         Optional[str] = None
    completed_at:       Optional[str] = None
    elapsed_seconds:    Optional[float] = None
    agents:             dict = Field(default_factory=dict)
    last_seq:           int = 0
    request:            Optional[dict] = None
    research:           Optional[dict] = None
    result:             Optional[dict] = None
    events:             list[dict] = Field(default_factory=list)


class WorkflowRequest(BaseModel):
    """
    Birleşik iş akışı isteği. `query` (Research Agent) veya `dataset_id`
    (kayıtlı veri seti) alanlarından tam olarak biri verilmelidir.
    """
    query:           Optional[str] = Field(default=None, max_length=500)
    dataset_id:      Optional[DbInt] = None
    target:          Optional[str] = Field(default=None, max_length=200)
    task_type:       Optional[Literal["classification", "regression"]] = None
    experiment_mode: Literal["A", "B", "C", "D", "ALL"] = "D"
    max_attempts:    int = Field(default=5, ge=1, le=5)
    random_seed:     int = Field(default=42, ge=0, le=MAX_RANDOM_SEED)
    llm_mode:        Literal["auto", "deterministic"] = "auto"
    constraints:     Optional[ResearchConstraints] = None
    sources:         Optional[list[Literal["openml", "uci"]]] = None


class WorkflowStartResponse(BaseModel):
    job_id: str
    status: str
    duplicate: bool = False


# ---------------------------------------------------------------------------
# SQLite iş kaydı yardımcıları (BE-02)
# ---------------------------------------------------------------------------

def _create_job(
    conn: sqlite3.Connection,
    job_id: str,
    user_id: int,
    job_type: str = "analysis",
    request: Optional[dict] = None,
    experiment_mode: Optional[str] = None,
    dataset_id: Optional[int] = None,
) -> None:
    now = _utc_now()
    conn.execute(
        """
        INSERT INTO async_jobs (job_id, user_id, status, current_stage, started_at,
                                job_type, request_json, experiment_mode, dataset_id,
                                updated_at, created_at)
        VALUES (?, ?, 'running', 'queued', ?, ?, ?, ?, ?, ?, ?)
        """,
        (job_id, user_id, now, job_type,
         json.dumps(request, ensure_ascii=False) if request is not None else None,
         experiment_mode, dataset_id, now, now),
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


def _execute_job(job_id: str, request: dict, user_id: int, db_path: str) -> None:
    """İş akışını çalıştırır; yürütücüden kaçan hata işi 'running' durumunda bırakmaz."""
    from src.persistence.db import init_db as _init_db

    try:
        run_workflow_job(job_id, request, user_id, db_path)
    except Exception:
        logger.exception("İş yürütülemedi (job_id=%s)", job_id)
        conn = _init_db(db_path)
        try:
            _complete_job(conn, job_id, None, "failed", UNEXPECTED_JOB_ERROR, "workflow_error")
        finally:
            conn.close()


def _validate_upload(path: str) -> None:
    """Yüklenen dosya CSV değilse, bozuksa veya sınırları aşıyorsa HTTP 422 döndürür."""
    from src.agents.validator import ValidationError, validate_csv

    try:
        validate_csv(path)
    except ValidationError as exc:
        raise HTTPException(status_code=422, detail=f"CSV doğrulama hatası: {exc}")


def _job_phase(row: sqlite3.Row) -> str:
    if row["status"] in TERMINAL_JOB_STATUSES:
        return "done"
    return "queued" if row["current_stage"] == "queued" else "running"


def _get_job_for_user(
    conn: sqlite3.Connection, job_id: str, user_id: int
) -> Optional[sqlite3.Row]:
    return conn.execute(
        "SELECT * FROM async_jobs WHERE job_id = ?",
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
    random_seed:     int        = Form(42, ge=0, le=MAX_RANDOM_SEED),
    current_user: dict = Depends(get_current_user),
):
    """
    CSV dosyasını alır, önişleme orkestrasyonunu çalıştırır
    ve en iyi stratejiyi döndürür.

    - `file`            : CSV dosyası (multipart/form-data)
    - `target`          : Hedef sütun adı
    - `experiment_mode` : A/B/C/D (varsayılan C)
    - `max_attempts`    : Maksimum deneme sayısı (1–5)
    - `random_seed`     : Rastgelelik tohumu
    """
    if experiment_mode not in _VALID_MODES:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=f"Geçersiz experiment_mode. Geçerli değerler: {sorted(_VALID_MODES)}",
        )
    if not (1 <= max_attempts <= 5):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="max_attempts 1 ile 5 arasında olmalıdır.",
        )

    # Kayıt dosya yolunu tuttuğu için dosya kalıcı saklanır; geçici dosya kaydı bozardı.
    path, _digest, original = persist_upload(file)
    _validate_upload(path)
    cfg    = OrchestratorConfig(
        max_attempts    = max_attempts,
        experiment_mode = experiment_mode,
        random_seed     = random_seed,
    )
    orch   = Orchestrator(config=cfg)
    result = orch.run(
        csv_path     = path,
        target       = target,
        db_path      = config.DB_PATH,
        user_id      = current_user["id"],
        dataset_name = original,
    )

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

def upload_dir() -> str:
    """Yüklenen CSV'lerin kalıcı dizini (UPLOAD_DIR, varsayılan data/uploads)."""
    path = os.getenv("UPLOAD_DIR", "data/uploads")
    os.makedirs(path, exist_ok=True)
    return path


def persist_upload(file: UploadFile) -> tuple[str, str, str]:
    """
    Yüklenen dosyayı içerik hash'iyle adlandırarak kalıcı olarak saklar.

    Returns: (persistent_path, sha256, original_name)
    """
    original = os.path.basename(file.filename or "upload.csv")
    suffix = os.path.splitext(original)[1].lower() or ".csv"
    if suffix not in (".csv", ".txt"):
        raise HTTPException(status_code=422, detail="Yalnızca CSV dosyaları desteklenir.")
    limit = 50 * 1024 * 1024
    data = file.file.read(limit + 1)
    if len(data) > limit:
        raise HTTPException(status_code=413, detail="Dosya 50 MB sınırını aşıyor.")
    if not data.strip():
        raise HTTPException(status_code=422, detail="Dosya boş.")
    digest = hashlib.sha256(data).hexdigest()
    path = os.path.join(upload_dir(), f"upload_{digest[:24]}.csv")
    if not os.path.exists(path):
        with open(path, "wb") as fh:
            fh.write(data)
    return path, digest, original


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
    random_seed:      int            = Form(42, ge=0, le=MAX_RANDOM_SEED),
    task_type:        Optional[str]  = Form(None),
    llm_mode:         str            = Form("auto"),
    current_user:     dict           = Depends(get_current_user),
    conn:             sqlite3.Connection = Depends(get_db),
):
    """
    Yüklenen CSV için birleşik iş akışını arka planda başlatır ve hemen
    `job_id` döndürür (HTTP 202). Eşzamanlı iş sınırı (MAX_CONCURRENT_JOBS)
    doluysa iş sırada bekler; durum yanıtında `phase: "queued"` görünür.

    Dosya kalıcı olarak saklanır (içerik hash'iyle adlandırılır); iş kaydı
    ve olaylar SQLite'ta tutulur, sunucu yeniden başlatılsa da durum korunur.
    İstemci `GET /analysis/status/{job_id}` ile ilerlemeyi takip edebilir.
    """
    if experiment_mode not in _VALID_MODES:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=f"Geçersiz experiment_mode. Geçerli değerler: {sorted(_VALID_MODES)}",
        )
    if not (1 <= max_attempts <= 5):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="max_attempts 1 ile 5 arasında olmalıdır.",
        )
    if task_type not in (None, "", "classification", "regression"):
        raise HTTPException(status_code=422, detail="task_type classification veya regression olmalıdır.")
    if llm_mode not in ("auto", "deterministic"):
        raise HTTPException(status_code=422, detail="llm_mode auto veya deterministic olmalıdır.")

    path, _digest, original = persist_upload(file)
    _validate_upload(path)

    job_id = str(uuid.uuid4())
    request = {
        "upload_path": path, "upload_name": original, "target": target,
        "task_type": task_type or None, "experiment_mode": experiment_mode,
        "max_attempts": max_attempts, "random_seed": random_seed, "llm_mode": llm_mode,
    }
    _create_job(conn, job_id, current_user["id"], job_type="upload_analysis",
                request={k: v for k, v in request.items() if k != "upload_path"},
                experiment_mode=experiment_mode)

    job_executor.submit(_execute_job, job_id, request, current_user["id"], config.DB_PATH)
    return AsyncRunResponse(job_id=job_id, status="running")


@router.post("/jobs", response_model=WorkflowStartResponse, status_code=status.HTTP_202_ACCEPTED)
def start_workflow(
    body:             WorkflowRequest,
    current_user:     dict               = Depends(get_current_user),
    conn:             sqlite3.Connection = Depends(get_db),
):
    """
    Birleşik çok ajanlı iş akışını başlatır (HTTP 202, hemen döner).

    - `query` verilirse Research Agent veri setini keşfeder, doğrular ve kaydeder.
    - `dataset_id` verilirse kayıtlı veri seti (internet araması gerekmeden) kullanılır.
    - `experiment_mode="ALL"` aynı veri seti/hedef/tohum ile A, B, C, D'yi sırayla çalıştırır.
    - `llm_mode="deterministic"` gerçek LLM yerine açıkça etiketlenmiş kural tabanlı
      geri bildirim politikasını kullanır (sağlayıcı erişilemezse demo dayanıklılığı için).

    Aynı kullanıcı aynı isteği 15 sn içinde tekrar gönderirse yeni iş açılmaz;
    çalışan işin kimliği döner (çift gönderim koruması).
    """
    query = (body.query or "").strip()
    if bool(query) == (body.dataset_id is not None):
        raise HTTPException(status_code=422, detail="query veya dataset_id alanlarından tam olarak biri gerekli.")
    if query and len(query) < 5:
        raise HTTPException(status_code=422, detail="Araştırma sorgusu çok kısa.")
    if body.dataset_id is not None:
        row = conn.execute(
            "SELECT id, download_status, default_target FROM datasets WHERE id = ?", (body.dataset_id,)
        ).fetchone()
        # Erişim yoksa, var olmayan kayıtla aynı yanıt döner.
        if row is None or not can_access_dataset(conn, current_user["id"], body.dataset_id):
            raise HTTPException(status_code=404, detail=f"Veri seti bulunamadı: id={body.dataset_id}")
        if row["download_status"] != "ready":
            raise HTTPException(status_code=422, detail="Veri seti analiz için hazır değil.")
        if not (body.target or row["default_target"]):
            raise HTTPException(status_code=422, detail="Bu veri seti için hedef sütun seçilmelidir.")

    request = body.model_dump()
    request["query"] = query or None
    request["constraints"] = body.constraints.to_dict() if body.constraints else None
    if body.experiment_mode == "ALL":
        request["modes"] = ["A", "B", "C", "D"]
    canonical = json.dumps(request, sort_keys=True, ensure_ascii=False)

    recent_cutoff = (datetime.now(timezone.utc) - timedelta(seconds=15)).strftime("%Y-%m-%d %H:%M:%S")
    dup = conn.execute(
        """
        SELECT job_id FROM async_jobs
        WHERE user_id = ? AND status = 'running' AND request_json = ? AND created_at >= ?
        ORDER BY created_at DESC LIMIT 1
        """,
        (current_user["id"], canonical, recent_cutoff),
    ).fetchone()
    if dup:
        return WorkflowStartResponse(job_id=dup["job_id"], status="running", duplicate=True)

    job_id = str(uuid.uuid4())
    job_type = ("research_" if query else "dataset_") + ("batch" if body.experiment_mode == "ALL" else "analysis")
    _create_job(conn, job_id, current_user["id"], job_type=job_type, request=None,
                experiment_mode=body.experiment_mode, dataset_id=body.dataset_id)
    conn.execute("UPDATE async_jobs SET request_json = ? WHERE job_id = ?", (canonical, job_id))
    conn.commit()
    job_executor.submit(_execute_job, job_id, request, current_user["id"], config.DB_PATH)
    return WorkflowStartResponse(job_id=job_id, status="running")


def _job_status_payload(
    conn: sqlite3.Connection, row: sqlite3.Row, include_events: bool, after_seq: int = 0,
) -> JobStatusResponse:
    all_events = fetch_events(conn, row["job_id"], 0, limit=2000)
    states = derive_agent_states(all_events, row["status"], row["job_type"] or "analysis",
                                 row["current_agent"])

    def _load(value):
        if not value:
            return None
        try:
            return json.loads(value)
        except (TypeError, json.JSONDecodeError):
            return None

    elapsed = None
    try:
        start = datetime.fromisoformat((row["started_at"] or row["created_at"]).replace("Z", "+00:00"))
        end_raw = row["completed_at"] if row["status"] in TERMINAL_JOB_STATUSES and row["completed_at"] else None
        end = datetime.fromisoformat(end_raw.replace("Z", "+00:00")) if end_raw else datetime.now(timezone.utc)
        if start.tzinfo is None:
            start = start.replace(tzinfo=timezone.utc)
        if end.tzinfo is None:
            end = end.replace(tzinfo=timezone.utc)
        elapsed = round((end - start).total_seconds(), 1)
    except Exception:
        elapsed = None

    research = _load(row["research_json"])
    if research:
        research.pop("events", None)
        research.pop("file_path", None)  # sunucu dosya yolu
    phase = _job_phase(row)
    if phase == "queued":
        states = {agent: "waiting" for agent in states}
    return JobStatusResponse(
        job_id=row["job_id"],
        status=row["status"],
        run_id=row["run_id"],
        error=row["error_message"],
        job_type=row["job_type"],
        phase=phase,
        current_stage=row["current_stage"],
        current_agent=row["current_agent"],
        experiment_mode=row["experiment_mode"],
        dataset_id=row["dataset_id"],
        attempt_count=row["attempt_count"] or 0,
        llm_calls_used=row["llm_calls_used"] or 0,
        termination_reason=row["termination_reason"],
        created_at=row["created_at"],
        started_at=row["started_at"],
        updated_at=row["updated_at"],
        completed_at=row["completed_at"],
        elapsed_seconds=elapsed,
        agents=states,
        last_seq=all_events[-1]["seq"] if all_events else 0,
        request=_load(row["request_json"]),
        research=research,
        result=_load(row["result_json"]),
        events=[e for e in all_events if e["seq"] > after_seq] if include_events else [],
    )


@router.get("/status/{job_id}", response_model=JobStatusResponse)
def get_job_status(
    job_id:       str,
    include_events: bool             = False,
    after:        Offset             = 0,
    current_user: dict               = Depends(get_current_user),
    conn:         sqlite3.Connection = Depends(get_db),
):
    """
    Arka plan iş akışının anlık durumunu döndürür.

    - `status: "running"`     — İş sırada (`phase: "queued"`) veya çalışıyor (`phase: "running"`).
    - `status: "completed"`   — İş tamamlandı; `run_id` ile rapor sorgulanabilir.
    - `status: "failed"`      — İş başarısız oldu; `error` ve `termination_reason` bulunur.
    - `status: "interrupted"` — Sunucu yeniden başlatıldıktan sonra tamamlanamayan iş.

    `include_events=true&after=<seq>` ile yalnızca yeni olaylar döner (artımlı yoklama).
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

    return _job_status_payload(conn, row, include_events, after)


@router.get("/jobs/{job_id}/events")
def get_job_events(
    job_id:       str,
    after:        Offset             = 0,
    current_user: dict               = Depends(get_current_user),
    conn:         sqlite3.Connection = Depends(get_db),
):
    """Kalıcı iş akışı olayları (zaman damgası, ajan, tür, mesaj, yük)."""
    row = _get_job_for_user(conn, job_id, current_user["id"])
    if row is None or row["user_id"] != current_user["id"]:
        raise HTTPException(status_code=404, detail=f"İş bulunamadı: job_id={job_id}")
    return {"job_id": job_id, "status": row["status"], "events": fetch_events(conn, job_id, after)}


@router.get("/jobs")
def list_jobs(
    limit:        int                = 20,
    offset:       Offset             = 0,
    current_user: dict               = Depends(get_current_user),
    conn:         sqlite3.Connection = Depends(get_db),
):
    """Kullanıcının iş akışı işleri (en yeni önce)."""
    limit = max(1, min(limit, 100))
    rows = conn.execute(
        """
        SELECT job_id, job_type, status, current_stage, current_agent, experiment_mode,
               dataset_id, run_id, attempt_count, llm_calls_used, termination_reason,
               error_message, created_at, started_at, completed_at, request_json
        FROM async_jobs WHERE user_id = ?
        ORDER BY COALESCE(created_at, started_at) DESC LIMIT ? OFFSET ?
        """,
        (current_user["id"], limit, max(0, offset)),
    ).fetchall()
    out = []
    for r in rows:
        item = dict(r)
        item["phase"] = _job_phase(r)
        try:
            item["request"] = json.loads(item.pop("request_json") or "null")
        except json.JSONDecodeError:
            item["request"] = None
        out.append(item)
    return out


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
        now = _utc_now()
        running = [r["job_id"] for r in conn.execute(
            "SELECT job_id FROM async_jobs WHERE status = 'running'"
        ).fetchall()]
        cur = conn.execute(
            "UPDATE async_jobs SET status = 'interrupted', termination_reason = "
            "COALESCE(termination_reason, 'interrupted'), error_message = COALESCE(error_message, "
            "'Backend yeniden başlatıldı; iş tamamlanamadı.'), "
            "completed_at = ?, updated_at = ? WHERE status = 'running'",
            (now, now),
        )
        for job_id in running:
            seq = conn.execute(
                "SELECT COALESCE(MAX(seq), 0) + 1 FROM workflow_events WHERE job_id = ?", (job_id,)
            ).fetchone()[0]
            conn.execute(
                "INSERT INTO workflow_events (job_id, seq, agent, event_type, message, payload, created_at) "
                "VALUES (?, ?, 'orchestrator', 'workflow_interrupted', ?, NULL, ?)",
                (job_id, seq, "Backend yeniden başlatıldı; iş yarıda kaldı (interrupted).", now),
            )
        conn.commit()
        return cur.rowcount
    finally:
        conn.close()
