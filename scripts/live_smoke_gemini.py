"""
Opt-in, quota-conscious live smoke test for the real Gemini provider.

It never runs automatically (not collected by pytest) and refuses to start
without --confirm. It works on a COPY of the database in a temporary
directory, so the project database is never modified.

Worst-case provider calls: research ≤ 2 + analysis max_attempts (default 2)
→ at most 4 Gemini requests. Use --skip-research to spend at most 2.

Usage:
    source .venv/bin/activate
    python scripts/live_smoke_gemini.py --confirm                     # ≤ 4 calls
    python scripts/live_smoke_gemini.py --confirm --skip-research     # ≤ 2 calls (dataset 9)
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import sqlite3
import sys
import tempfile
import uuid
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--confirm", action="store_true", help="Required: acknowledge that real Gemini quota is used.")
    parser.add_argument("--skip-research", action="store_true", help="Use a registered dataset instead of research.")
    parser.add_argument("--dataset-id", type=int, default=9)
    parser.add_argument("--target", default="num")
    parser.add_argument("--query", default="Kalp hastalığı riskini tahmin etmek için sınıflandırma veri seti bul")
    parser.add_argument("--max-attempts", type=int, default=2, choices=[1, 2, 3])
    args = parser.parse_args()

    if not args.confirm:
        print("Refusing to run without --confirm (this uses real Gemini quota).")
        return 2

    from dotenv import load_dotenv
    load_dotenv(ROOT / ".env")
    if os.getenv("LLM_PROVIDER", "stub").lower() != "gemini" or not os.getenv("LLM_API_KEY"):
        print("LLM_PROVIDER=gemini and LLM_API_KEY must be configured in .env (value not printed).")
        return 2

    src_db = ROOT / os.getenv("DB_PATH", "agentic_preprocessing.db")
    tmp = Path(tempfile.mkdtemp(prefix="adi-live-smoke-"))
    db_copy = tmp / "smoke.db"
    if src_db.exists():
        src = sqlite3.connect(str(src_db))
        dst = sqlite3.connect(str(db_copy))
        src.backup(dst)
        src.close()
        dst.close()
    os.environ["RESEARCH_STORAGE_DIR"] = str(tmp / "research")

    from src.persistence.db import init_db
    from src.workflow.runner import run_workflow_job

    conn = init_db(str(db_copy))
    user_id = conn.execute("SELECT id FROM users ORDER BY id LIMIT 1").fetchone()
    user_id = user_id[0] if user_id else 1
    job_id = f"live-smoke-{uuid.uuid4().hex[:8]}"
    request = {"experiment_mode": "C", "max_attempts": args.max_attempts, "random_seed": 42, "llm_mode": "auto"}
    if args.skip_research:
        request.update({"dataset_id": args.dataset_id, "target": args.target})
    else:
        request.update({"query": args.query, "task_type": "classification"})
    conn.execute(
        "INSERT INTO async_jobs (job_id, user_id, status, current_stage, started_at, job_type, request_json, experiment_mode) "
        "VALUES (?, ?, 'running', 'queued', datetime('now'), 'live_smoke', ?, 'C')",
        (job_id, user_id, json.dumps(request, ensure_ascii=False)),
    )
    conn.commit()

    run_workflow_job(job_id, request, user_id, str(db_copy))

    job = conn.execute("SELECT status, termination_reason, llm_calls_used, error_message, run_id FROM async_jobs WHERE job_id = ?", (job_id,)).fetchone()
    for ev in conn.execute("SELECT seq, agent, event_type, message FROM workflow_events WHERE job_id = ? ORDER BY seq", (job_id,)):
        print(f"[{ev['seq']:>3}] {ev['agent']:<12} {ev['event_type']:<28} {ev['message'][:120]}")
    print(json.dumps(dict(job), ensure_ascii=False))
    conn.close()
    shutil.rmtree(tmp, ignore_errors=True)
    return 0 if job["status"] == "completed" else 1


if __name__ == "__main__":
    raise SystemExit(main())
