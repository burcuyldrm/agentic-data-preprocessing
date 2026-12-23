"""
Kalıcı iş akışı olay günlüğü ve iş (async_jobs) ilerleme güncellemeleri.

Her olay: zaman damgası, ajan adı, olay türü, kısa mesaj ve yapılandırılmış yük.
Olaylar SQLite'a yazılır; sayfa yenilendiğinde veya backend yeniden
başlatıldığında Agent Workspace geçmişi buradan geri yükler.

Olaylar yalnızca gerçek işlemler gerçekleştiğinde üretilir; yapay
zamanlayıcı veya sahte olay YOKTUR.
"""

from __future__ import annotations

import json
import logging
import sqlite3
import threading
from typing import Optional

from src.core.utils import utc_now
from src.persistence.db import init_db

logger = logging.getLogger(__name__)

AGENTS = ("orchestrator", "research", "analysis", "evaluation", "memory")

TERMINAL_JOB_STATUSES = {"completed", "failed", "interrupted", "cancelled"}


def _json_default(value):
    try:
        import numpy as np
        if isinstance(value, np.generic):
            return value.item()
        if isinstance(value, np.ndarray):
            return value.tolist()
    except Exception:  # pragma: no cover
        pass
    return str(value)


class WorkflowEventLog:
    """Tek bir iş için thread-güvenli olay yazıcısı."""

    def __init__(self, db_path: str, job_id: str) -> None:
        self.db_path = db_path
        self.job_id = job_id
        self._lock = threading.Lock()
        self._conn: sqlite3.Connection = init_db(db_path)
        row = self._conn.execute(
            "SELECT COALESCE(MAX(seq), 0) AS m FROM workflow_events WHERE job_id = ?", (job_id,)
        ).fetchone()
        self._seq = int(row["m"])

    def emit(self, agent: str, event_type: str, message: str, payload: Optional[dict] = None) -> int:
        with self._lock:
            self._seq += 1
            now = utc_now()
            self._conn.execute(
                """
                INSERT INTO workflow_events (job_id, seq, agent, event_type, message, payload, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    self.job_id, self._seq, agent, event_type, message,
                    json.dumps(payload, ensure_ascii=False, default=_json_default) if payload is not None else None,
                    now,
                ),
            )
            stage_fields = {"current_agent": agent, "current_stage": event_type, "updated_at": now}
            if payload and isinstance(payload, dict):
                if event_type in ("evaluation_completed", "evaluation_failed", "strategy_rejected") \
                        and payload.get("attempt_number"):
                    stage_fields["attempt_count"] = int(payload["attempt_number"])
                if payload.get("run_id") and event_type == "dataset_validated":
                    stage_fields["run_id"] = int(payload["run_id"])
                if payload.get("dataset_id") and event_type in ("dataset_validated", "dataset_registered"):
                    stage_fields["dataset_id"] = int(payload["dataset_id"])
            sets = ", ".join(f"{k} = ?" for k in stage_fields)
            self._conn.execute(
                f"UPDATE async_jobs SET {sets} WHERE job_id = ?",
                (*stage_fields.values(), self.job_id),
            )
            self._conn.commit()
            return self._seq

    def set_llm_calls(self, used: int) -> None:
        with self._lock:
            self._conn.execute(
                "UPDATE async_jobs SET llm_calls_used = ?, updated_at = ? WHERE job_id = ?",
                (int(used), utc_now(), self.job_id),
            )
            self._conn.commit()

    def update_job(self, **fields) -> None:
        if not fields:
            return
        with self._lock:
            fields["updated_at"] = utc_now()
            sets = ", ".join(f"{k} = ?" for k in fields)
            self._conn.execute(
                f"UPDATE async_jobs SET {sets} WHERE job_id = ?", (*fields.values(), self.job_id)
            )
            self._conn.commit()

    def close(self) -> None:
        try:
            self._conn.close()
        except Exception:  # pragma: no cover
            pass


def fetch_events(conn: sqlite3.Connection, job_id: str, after_seq: int = 0, limit: int = 500) -> list[dict]:
    rows = conn.execute(
        """
        SELECT seq, agent, event_type, message, payload, created_at
        FROM workflow_events WHERE job_id = ? AND seq > ?
        ORDER BY seq LIMIT ?
        """,
        (job_id, after_seq, limit),
    ).fetchall()
    out = []
    for r in rows:
        payload = None
        if r["payload"]:
            try:
                payload = json.loads(r["payload"])
            except json.JSONDecodeError:
                payload = None
        out.append({
            "seq": r["seq"], "agent": r["agent"], "event_type": r["event_type"],
            "message": r["message"], "payload": payload, "timestamp": r["created_at"],
        })
    return out


_FAIL_EVENTS = {"research_failed", "no_suitable_dataset", "analysis_failed", "workflow_failed",
                "evaluation_failed_fatal"}


def derive_agent_states(events: list[dict], job_status: str, job_type: str,
                        current_agent: Optional[str]) -> dict:
    """
    Gerçek olaylardan ajan durumlarını türetir:
    waiting | running | completed | failed | skipped
    """
    states = {a: "waiting" for a in AGENTS}
    seen: set[str] = set()
    for ev in events:
        agent = ev["agent"]
        etype = ev["event_type"]
        seen.add(agent)
        if etype == "memory_skipped":
            states["memory"] = "skipped"
            continue
        if etype in _FAIL_EVENTS:
            states[agent] = "failed"
            continue
        if states.get(agent) != "failed":
            states[agent] = "completed" if etype in ("research_completed", "profiling_completed",
                                                    "memory_hit", "memory_miss",
                                                    "final_evaluation_completed") else "running"

    if job_type != "research" and not any(e["event_type"] == "research_started" for e in events):
        states["research"] = "skipped"

    running = job_status == "running"
    for agent in AGENTS:
        if states[agent] == "running" and (not running or agent != current_agent):
            states[agent] = "completed" if agent in seen else states[agent]
    if running:
        states["orchestrator"] = "running"
        if current_agent in states and states[current_agent] not in ("failed", "skipped"):
            states[current_agent] = "running"
    elif job_status == "completed":
        states["orchestrator"] = "completed"
    elif job_status in ("failed", "interrupted"):
        states["orchestrator"] = "failed"
        if current_agent in states and states[current_agent] == "running":
            states[current_agent] = "failed"
    return states
