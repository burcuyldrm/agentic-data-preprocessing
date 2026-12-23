"""
Sistem durumu (Python Stack Core ekranı).

GET /system/health — Kimlik doğrulamasız canlılık kontrolü.
GET /system/status — Backend, veritabanı, LLM yapılandırması (anahtar YOK),
                     bağımlılık sürümleri, veri kaynakları, ajanlar ve iş sayıları.

Gizli değerler (API anahtarı, JWT, SECRET_KEY) ve dosya sistemi yolları
döndürülmez. CPU/GPU/bellek gibi ölçülmeyen değerler üretilmez.
"""

from __future__ import annotations

import os
import platform
import sqlite3
import time
from importlib import metadata

from fastapi import APIRouter, Depends

from src.api.dependencies import get_current_user, get_db

router = APIRouter(prefix="/system", tags=["system"])

_STARTED_AT = time.time()
_PACKAGES = ("fastapi", "uvicorn", "pandas", "numpy", "scikit-learn", "pydantic",
             "google-genai", "openai", "openml", "ucimlrepo", "PyJWT")


def _version(name: str):
    try:
        return metadata.version(name)
    except metadata.PackageNotFoundError:
        return None


@router.get("/health")
def health():
    return {"status": "ok", "uptime_seconds": round(time.time() - _STARTED_AT, 1)}


_COUNT_QUERIES = {
    "datasets": "SELECT COUNT(*) FROM datasets d WHERE d.source IN ('openml', 'uci') OR EXISTS "
                "(SELECT 1 FROM dataset_access da WHERE da.dataset_id = d.id AND da.user_id = :user_id)",
    "analysis_runs": "SELECT COUNT(*) FROM analysis_runs WHERE user_id = :user_id",
    "memory_experiences": "SELECT COUNT(*) FROM memory_experiences",
    "memory_retrievals": "SELECT COUNT(*) FROM memory_retrievals mr "
                         "JOIN analysis_runs ar ON ar.id = mr.analysis_run_id WHERE ar.user_id = :user_id",
    "async_jobs": "SELECT COUNT(*) FROM async_jobs WHERE user_id = :user_id",
    "workflow_events": "SELECT COUNT(*) FROM workflow_events we "
                       "JOIN async_jobs aj ON aj.job_id = we.job_id WHERE aj.user_id = :user_id",
}


@router.get("/status")
def system_status(
    current_user: dict       = Depends(get_current_user),
    conn: sqlite3.Connection = Depends(get_db),
):
    from src.experience_memory.retrieval import PROTOCOL_VERSION
    from src.workflow.runner import WORKFLOW_LLM_BUDGET, workflow_deadline_seconds

    db_ok = True
    counts = {}
    try:
        # Sayılar kullanıcının görebildiği kayıtlardır; memory_experiences ortak bilgi tabanıdır.
        for table, query in _COUNT_QUERIES.items():
            counts[table] = conn.execute(query, {"user_id": current_user["id"]}).fetchone()[0]
        running = conn.execute(
            "SELECT COUNT(*) FROM async_jobs WHERE status = 'running' AND user_id = ?",
            (current_user["id"],),
        ).fetchone()[0]
        journal = conn.execute("PRAGMA journal_mode").fetchone()[0]
    except Exception:
        db_ok, running, journal = False, None, None

    provider = os.getenv("LLM_PROVIDER", "stub").lower() or "stub"
    return {
        "backend": {"status": "ok", "uptime_seconds": round(time.time() - _STARTED_AT, 1),
                    "python": platform.python_version()},
        "database": {"status": "ok" if db_ok else "error", "engine": "SQLite",
                     "journal_mode": journal, "row_counts": counts},
        "llm": {
            "provider": provider,
            "model": os.getenv("LLM_MODEL") if provider in ("openai", "gemini") else None,
            "api_key_configured": bool(os.getenv("LLM_API_KEY")),
            "fallback_enabled": os.getenv("LLM_FALLBACK_ENABLED", "true").lower() in ("1", "true", "yes"),
            "timeout_seconds": os.getenv("LLM_TIMEOUT_SECONDS", "30.0"),
            "max_retries": os.getenv("LLM_MAX_RETRIES", "2"),
            "sdk_automatic_retries": "disabled (HttpRetryOptions attempts=1 / max_retries=0)",
            "workflow_call_budget": WORKFLOW_LLM_BUDGET,
            "research_call_budget": 2,
            "note": "Sağlayıcı erişilebilirliği yalnızca gerçek bir çağrıda doğrulanır; bu ekran çağrı yapmaz.",
        },
        "workflow": {"deadline_seconds": workflow_deadline_seconds(), "max_attempts": 5,
                     "early_stopping_non_improving": 2, "protocol_version": PROTOCOL_VERSION},
        "jobs": {"running": running},
        "data_sources": [
            {"name": "OpenML", "package": "openml", "version": _version("openml")},
            {"name": "UCI ML Repository", "package": "ucimlrepo", "version": _version("ucimlrepo")},
            {"name": "CSV upload", "package": None, "version": None},
        ],
        "agents": [
            {"name": "Research Agent", "llm": "intent extraction + candidate re-ranking (≤2 calls)",
             "tools": "OpenML/UCI search, ranker, secure downloader, CSV validator"},
            {"name": "Analysis & Preprocessing Agent", "llm": "none (profile summaries go to strategy LLM)",
             "tools": "profiler, extended profile, split, column filter, strategy allowlist"},
            {"name": "Evaluation & Self-Correction Agent", "llm": "strategy proposals with CV feedback (Mode C/D)",
             "tools": "K-fold CV, held-out test, structured feedback"},
            {"name": "Experience Memory", "llm": "none",
             "tools": "fingerprint similarity retrieval (SQLite)"},
            {"name": "Deterministic Orchestrator", "llm": "none",
             "tools": "budgets, deadline, termination, events"},
        ],
        "dependencies": {name: _version(name) for name in _PACKAGES},
    }
