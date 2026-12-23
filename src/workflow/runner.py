"""
Birleşik çok ajanlı iş akışı yürütücüsü (asenkron iş).

Kullanıcı isteği
  → Research Agent (isteğe bağlı: doğal dil sorgusu)
  → Veri seti doğrulama ve kayıt
  → Analysis Agent (profil, sütun filtreleme)
  → Experience Memory (Mod D)
  → Strateji üretimi → Ön işleme → Model eğitimi
  → Evaluation Agent (öz-düzeltme) → En iyi strateji → Nihai test
  → Deneyim belleği güncellemesi → Rapor

Paylaşılan iş akışı bağlamı:
  - Tek LLM istemcisi; Research Agent'ın çağrıları (≤2) 15'lik iş akışı
    bütçesinden düşülür, kalan bütçe Orchestrator'a geçirilir.
  - Ortak son zaman (deadline): araştırma + analiz toplam süresi sınırlıdır.
  - Toplu A/B/C/D karşılaştırmasında veri seti BİR KEZ keşfedilir/kaydedilir;
    her mod aynı veri, hedef, tohum, bölme ve protokolle çalışır. Adil
    karşılaştırma için her mod çalıştırmasına aynı LLM bütçesi
    (15 − araştırma çağrıları) verilir; bu bütçe çalıştırma başınadır.
"""

from __future__ import annotations

import json
import logging
import os
import time
from pathlib import Path
from typing import Optional

from src.agents.evaluation_agent import TERMINATION_LABELS
from src.core.utils import utc_now
from src.datasets.access import can_access_dataset, grant_dataset_access, visible_dataset_name
from src.llm_client import LLMConfigurationError, RuleBasedStrategyClient, StubLLMClient, create_llm_client
from src.orchestration.config import OrchestratorConfig
from src.orchestration.runner import Orchestrator
from src.persistence.db import init_db
from src.workflow.events import WorkflowEventLog

logger = logging.getLogger(__name__)

WORKFLOW_LLM_BUDGET = 15
# İstemciye ham istisna metni verilmez; ayrıntı job_id ile sunucu günlüğündedir.
UNEXPECTED_JOB_ERROR = "Beklenmeyen bir iş akışı hatası oluştu; ayrıntılar sunucu günlüğüne yazıldı."

_PROVIDER_LABELS = {"OpenAILLMClient": "OpenAI", "GeminiLLMClient": "Gemini"}
_STATUS_LABELS = {"completed": "tamamlandı", "failed": "başarısız"}

PROJECT_ROOT = Path(__file__).resolve().parents[2]


def workflow_deadline_seconds() -> float:
    try:
        return max(60.0, float(os.getenv("WORKFLOW_DEADLINE_SECONDS", "900")))
    except ValueError:
        return 900.0


def research_storage_dir() -> str:
    return os.getenv("RESEARCH_STORAGE_DIR", "data/research")


def resolve_dataset_path(file_path: str) -> str:
    """Göreli kayıtlı yolları proje köküne göre çözer."""
    p = Path(file_path)
    if p.is_absolute():
        return str(p)
    if p.exists():
        return str(p)
    return str(PROJECT_ROOT / p)


def build_llm_client(llm_mode: str):
    """llm_mode='deterministic' → kural tabanlı geri bildirim politikası; aksi halde ortam yapılandırması."""
    if llm_mode == "deterministic":
        return RuleBasedStrategyClient()
    return create_llm_client()


def run_workflow_job(job_id: str, request: dict, user_id: int, db_path: str) -> None:
    """Arka planda tam iş akışını çalıştırır; tüm sonuçlar SQLite'a yazılır."""
    log = WorkflowEventLog(db_path, job_id)
    started = time.time()
    deadline_ts = started + workflow_deadline_seconds()
    llm_mode = request.get("llm_mode") or "auto"
    research_calls = 0
    total_provider_calls = 0

    def _fail(reason: str, termination: str, extra: Optional[dict] = None) -> None:
        log.emit("orchestrator", "workflow_failed", reason, {"termination_reason": termination, **(extra or {})})
        log.update_job(status="failed", error_message=reason, termination_reason=termination,
                       completed_at=utc_now(), current_stage="done",
                       llm_calls_used=total_provider_calls)

    try:
        log.update_job(current_stage="running", started_at=utc_now())
        try:
            llm = build_llm_client(llm_mode)
        except LLMConfigurationError as exc:
            _fail(f"LLM yapılandırma hatası: {exc}. Deterministik modu açıkça seçebilirsiniz.",
                  "llm_configuration_error")
            return
        provider = type(llm).__name__
        log.emit("orchestrator", "workflow_started",
                 f"İş akışı başladı (karar kaynağı: {'deterministik kurallar, LLM yok' if isinstance(llm, StubLLMClient) else _PROVIDER_LABELS.get(provider, 'LLM')}).",
                 {"request": {k: v for k, v in request.items() if k != "upload_path"},
                  "llm_provider": provider, "llm_mode": llm_mode,
                  "llm_budget_total": WORKFLOW_LLM_BUDGET,
                  "deadline_seconds": workflow_deadline_seconds()})

        dataset_id = request.get("dataset_id")
        target = (request.get("target") or "").strip() or None
        task_type = request.get("task_type") or None
        dataset_path: Optional[str] = None
        dataset_name: Optional[str] = None

        # ---------------- Research Agent ----------------
        if request.get("query"):
            from src.agents.research_agent import ResearchAgent

            agent = ResearchAgent(
                llm_client=llm, storage_dir=research_storage_dir(), db_path=db_path,
                allow_llm_fallback=None,  # LLM_FALLBACK_ENABLED ortam değişkenine uyulur
                emit=log.emit,
            )
            constraints = dict(request.get("constraints") or {})
            if task_type:
                constraints.setdefault("task_type", task_type)
            result = agent.research(
                request["query"], db_path,
                constraints=constraints,
                sources=request.get("sources"),
                llm_budget=2,
                require_target=True,
                user_target=target,
            )
            research_calls = result.llm_calls_used
            total_provider_calls = research_calls
            log.set_llm_calls(total_provider_calls)
            research_payload = result.model_dump(exclude={"all_candidates", "file_path"})
            research_payload["top_candidates"] = [c.model_dump() for c in result.all_candidates[:10]]
            log.update_job(research_json=json.dumps(research_payload, ensure_ascii=False, default=str))

            if result.status != "success" or not result.dataset_id:
                termination = "no_suitable_dataset" if result.status == "no_suitable_dataset" else "research_failed"
                _fail(result.error or "Araştırma ajanı uygun veri seti bulamadı.", termination,
                      {"research_status": result.status, "failure_reason": result.failure_reason})
                return
            dataset_id = result.dataset_id
            conn = init_db(db_path)
            try:
                grant_dataset_access(conn, user_id, dataset_id, result.dataset_name)
            finally:
                conn.close()
            target = target or result.suggested_target
            task_type = task_type or (result.intent or {}).get("task_type")
            log.update_job(dataset_id=dataset_id)

        # ---------------- Dataset resolution ----------------
        if request.get("upload_path"):
            dataset_path = request["upload_path"]
            dataset_name = request.get("upload_name")
        else:
            conn = init_db(db_path)
            try:
                row = conn.execute(
                    "SELECT id, name, file_path, default_target, download_status FROM datasets WHERE id = ?",
                    (dataset_id,),
                ).fetchone()
                if row is not None and not can_access_dataset(conn, user_id, dataset_id):
                    row = None
                dataset_name = visible_dataset_name(conn, user_id, dataset_id)
            finally:
                conn.close()
            if row is None:
                _fail(f"Veri seti bulunamadı veya erişiminiz yok (kimlik: {dataset_id}).", "dataset_missing")
                return
            dataset_path = resolve_dataset_path(row["file_path"])
            target = target or row["default_target"]
            if not os.path.isfile(dataset_path):
                _fail("Veri setinin dosyası sunucuda bulunamadı; veri setini yeniden yükleyin.", "dataset_missing")
                return

        if not target:
            _fail("Hedef değişken belirlenemedi; lütfen hedef sütunu seçin.", "target_missing")
            return

        # ---------------- Analysis runs (single or batch) ----------------
        modes = request.get("modes") or [request.get("experiment_mode", "D")]
        run_ids: list[int] = []
        results: list[dict] = []
        last_result = None
        for mode in modes:
            if time.time() > deadline_ts:
                log.emit("orchestrator", "deadline_exceeded",
                         f"İş akışı süre sınırı aşıldı; Mod {mode} başlatılmadı.", {"mode": mode})
                break
            remaining = max(0, WORKFLOW_LLM_BUDGET - research_calls)
            log.emit("orchestrator", "analysis_run_started",
                     f"Mod {mode} analizi başlıyor (kalan LLM bütçesi: {remaining}/{WORKFLOW_LLM_BUDGET}).",
                     {"mode": mode, "llm_budget_remaining": remaining, "target": target,
                      "dataset_id": dataset_id, "dataset_name": dataset_name})
            cfg = OrchestratorConfig(
                max_attempts=int(request.get("max_attempts", 5)),
                experiment_mode=mode,
                random_seed=int(request.get("random_seed", 42)),
            )
            orch = Orchestrator(llm_client=llm, config=cfg)
            result = orch.run(
                dataset_path, target, db_path,
                user_request=request.get("query") or request.get("user_request")
                or f"Kayıtlı veri seti analizi (Mod {mode})",
                user_id=user_id,
                dataset_id=dataset_id if not request.get("upload_path") else None,
                dataset_name=dataset_name,
                task_type=task_type,
                emit=log.emit,
                llm_budget=remaining,
                deadline_ts=deadline_ts,
                job_id=job_id,
                llm_mode="deterministic" if isinstance(llm, StubLLMClient) else "llm",
            )
            last_result = result
            if dataset_id is None:
                dataset_id = result.dataset_id
            total_provider_calls += result.provider_calls
            log.set_llm_calls(total_provider_calls)
            if result.run_id:
                run_ids.append(result.run_id)
            summary = {
                "mode": mode, "run_id": result.run_id, "status": result.status,
                "task_type": result.task_type, "best_cv_score": result.best_cv_score,
                "primary_metric": result.primary_metric,
                "attempts": len(result.attempts), "llm_calls": result.total_llm_calls,
                "provider_calls": result.provider_calls,
                "termination_reason": result.termination_reason,
                "duration_seconds": round(result.total_duration_secs, 3),
                "memory": result.memory, "error": result.error_message,
            }
            results.append(summary)
            log.update_job(run_id=result.run_id, dataset_id=dataset_id,
                           attempt_count=len(result.attempts),
                           result_json=json.dumps({"runs": results, "target": target},
                                                  ensure_ascii=False, default=str))
            log.emit("orchestrator", "analysis_run_finished",
                     f"Mod {mode} {_STATUS_LABELS.get(result.status, result.status)}. Sonlanma nedeni: "
                     f"{TERMINATION_LABELS.get(result.termination_reason, 'belirtilmedi')}.",
                     summary)
            if result.status != "completed" and len(modes) == 1:
                break

        if last_result is None:
            _fail("Hiçbir analiz çalıştırılamadı (süre sınırı).", "time_limit_reached")
            return

        completed_any = any(r["status"] == "completed" for r in results)
        if completed_any:
            log.emit("orchestrator", "workflow_completed",
                     f"İş akışı tamamlandı ({len(results)} analiz, toplam {total_provider_calls} sağlayıcı çağrısı).",
                     {"run_ids": run_ids, "llm_calls_used": total_provider_calls,
                      "duration_seconds": round(time.time() - started, 3)})
            log.update_job(status="completed", termination_reason=last_result.termination_reason,
                           completed_at=utc_now(), current_stage="done",
                           run_id=run_ids[-1] if run_ids else None,
                           llm_calls_used=total_provider_calls)
        else:
            _fail(last_result.error_message or "Analiz başarısız oldu.",
                  last_result.termination_reason or "evaluation_failed",
                  {"run_ids": run_ids})
            if run_ids:
                log.update_job(run_id=run_ids[-1])
    except Exception as exc:  # beklenmeyen hata — sahte başarı yok
        logger.error("İş akışı hatası (job_id=%s): %s", job_id, exc, exc_info=True)
        try:
            _fail(UNEXPECTED_JOB_ERROR, "workflow_error")
        except Exception:
            logger.exception("İş hata durumu kaydedilemedi (job_id=%s)", job_id)
    finally:
        log.close()
