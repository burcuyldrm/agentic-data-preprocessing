"""
EXP-02 — A/B/C/D deney koşucusu.

  python -m experiments.run_grid --client rule_based              # tam ızgara
  python -m experiments.run_grid --client stub --smoke --datasets auto_mpg colic
  python -m experiments.run_grid --client gemini --confirm-cost --max-total-calls 500 --prior-calls 11 --workers 1

Her koşu ayrı bir JSON dosyasına atomik yazılır; aynı komut kaldığı yerden
sürer. Bir tohumun Mod C koşuları sonuçlanmadan Mod D koşuları başlamaz.
Gemini kolu tohum tohum tam bloklar halinde koşar. Kurallar: docs/deneyler/protokol.md
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import math
import multiprocessing
import os
import platform
import subprocess
import tempfile
import time
import traceback
import warnings
from concurrent.futures import FIRST_COMPLETED, ProcessPoolExecutor, wait
from datetime import datetime, timezone
from importlib import metadata
from pathlib import Path

from experiments import CODE_ROOT, gemini, verify_code_root
from experiments.clients import CLIENT_NAMES, ClientUnavailable, create_client
from experiments.download_datasets import DATA_DIR, MANIFEST_PATH, load_manifest, sha256_file, verify_local
from experiments.protocol import (
    MAX_ATTEMPTS, MAX_LLM_CALLS, MAX_NO_IMPROVE, MODES, N_CV_SPLITS, SEEDS, SMOKE_SEED,
    TIME_LIMIT_SECS, ProtocolError, verify_protocol,
)

ROOT        = Path(__file__).resolve().parents[1]
RESULTS_DIR = Path(__file__).resolve().parent / "results"
PACKAGES    = ("numpy", "pandas", "scikit-learn", "scipy", "google-genai")
THREAD_VARS = ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS", "VECLIB_MAXIMUM_THREADS")

# Devam ederken değişmemesi gereken yapılandırma alanları.
FROZEN_FIELDS = ("client", "smoke", "protocol_sha256", "manifest_sha256", "src_sha256", "packages", "python", "limits", "gemini")

RESULT_FIELDS = (
    "dataset", "task_type", "seed", "mode", "client", "status", "primary_metric",
    "cv_primary", "cv_secondary", "test_primary", "test_secondary",
    "evaluated_attempts", "invalid_attempts", "failed_attempts", "duplicate_rejections", "loop_slots_used",
    "best_attempt_ordinal", "best_decision_source", "first_attempt_cv", "termination_reason",
    "duration_seconds", "strategy_calls", "provider_calls", "prompt_tokens", "output_tokens", "cost_usd",
    "llm_outcome", "failed_calls", "fallback_used",
    "memory_hit", "memory_retrieved", "memory_top_similarity", "memory_pool_rows",
    "train_rows", "test_rows", "test_evaluations", "convergence_warnings",
    "split_sha256", "csv_sha256", "protocol_sha256", "src_sha256", "git_sha", "error", "previous_failures", "started_at_utc",
)
ATTEMPT_FIELDS = (
    "dataset", "task_type", "seed", "mode", "client", "ordinal", "loop_attempt_number", "status", "decision_source",
    "cv_primary", "cv_secondary", "fold_std", "duration_seconds",
    "imputation_numeric", "imputation_categorical", "scaling_method", "encoding_method",
    "outlier_handling", "feature_selection", "error",
)


# ---------------------------------------------------------------------------
# Yardımcılar
# ---------------------------------------------------------------------------

def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def atomic_write(path: Path, text: str) -> None:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(f"{path.name}.{os.getpid()}.tmp")
    with open(tmp, "w", encoding="utf-8", newline="") as handle:
        handle.write(text)
        handle.flush()
        os.fsync(handle.fileno())
    os.replace(tmp, path)


def run_key(dataset: str, seed: int, mode: str) -> str:
    return f"{dataset}__s{seed}__{mode}"


def source_tree_hash(root: Path = CODE_ROOT) -> str:
    """Koşuların bağlı olduğu src/ kodunun ve veritabanı şemasının özeti."""
    digest = hashlib.sha256()
    files = sorted((root / "src").rglob("*.py")) + [root / "docs" / "database" / "schema.sql"]
    for path in files:
        digest.update(str(path.relative_to(root)).encode())
        digest.update(path.read_bytes())
    return digest.hexdigest()


def _git(*args: str) -> str | None:
    try:
        return subprocess.run(
            ["git", *args], cwd=ROOT, capture_output=True, text=True, timeout=20, check=True
        ).stdout.strip()
    except (OSError, subprocess.SubprocessError):
        return None


def split_hash(prepared) -> str:
    """Eğitim/test satır kimliklerinin ve hedef değerlerinin özeti."""
    digest = hashlib.sha256()
    for part in (prepared.y_train, prepared.y_test):
        digest.update(json.dumps([[int(i), str(v)] for i, v in part.items()]).encode())
        digest.update(b"|")
    return digest.hexdigest()


# ---------------------------------------------------------------------------
# Tek koşu (işçi süreci)
# ---------------------------------------------------------------------------

def _summarize_attempts(result) -> tuple[list[dict], int | None]:
    """Değerlendirilen denemeleri sıralar; en iyi CV'ye ilk ulaşan sırayı bulur."""
    higher = result.task_type == "classification"
    rows, ordinal, best, best_ordinal = [], 0, None, None
    for attempt in result.attempts:
        evaluated = attempt.status in ("success", "failed")
        ordinal += int(evaluated)
        score = attempt.cv_primary_score
        if attempt.status == "success" and (best is None or (score > best if higher else score < best)):
            best, best_ordinal = score, ordinal
        rows.append({
            "ordinal": ordinal if evaluated else None,
            "loop_attempt_number": attempt.attempt_number,
            "status": attempt.status,
            "decision_source": attempt.decision_source,
            "cv_primary": score,
            "cv_secondary": attempt.cv_secondary_score,
            "fold_std": (attempt.feedback or {}).get("fold_std"),
            "duration_seconds": attempt.duration_seconds,
            "error": attempt.error_message,
            **{k: v for k, v in attempt.strategy.items() if not k.startswith("_")},
        })
    return rows, best_ordinal


def execute_run(task: dict) -> dict:
    """Tek (veri seti, tohum, mod) koşusunu src orkestratörüyle yürütür."""
    from experiments.memory_pool import build_pool, export_experiences
    from src.orchestration.config import OrchestratorConfig
    from src.orchestration.runner import Orchestrator

    spec, seed, mode = task["spec"], task["seed"], task["mode"]
    record: dict = {
        "dataset": spec["name"], "task_type": spec["task_type"], "seed": seed, "mode": mode,
        "client": task["client"], "csv_sha256": spec["csv_sha256"], "status": "failed", "error": None,
        **{k: task.get(k) for k in ("protocol_sha256", "src_sha256", "git_sha")},
        "previous_failures": task.get("previous_failures", []), "started_at_utc": _now(),
        "attempts": [], "memory_rows": [],
    }
    started, client, tokens, stop_reason = time.time(), None, None, None
    try:
        verify_code_root()
        client, tokens = create_client(task["client"], confirm_cost=task.get("confirm_cost", False))
        if task["client"] == "gemini":
            record["llm_settings"] = gemini.verify_client(client)
        orchestrator = Orchestrator(llm_client=client, config=OrchestratorConfig(
            max_attempts=MAX_ATTEMPTS, max_consecutive_failures=MAX_NO_IMPROVE,
            time_limit_seconds=TIME_LIMIT_SECS, random_seed=seed, experiment_mode=mode,
            n_cv_splits=N_CV_SPLITS, max_llm_calls=MAX_LLM_CALLS,
        ))

        # Orkestratörün gerçekten kullandığı bölme gözlenir; davranış değişmez.
        captured: dict = {}
        original_prepare = orchestrator.analysis_agent.prepare

        def _prepare(*args, **kwargs):
            prepared = original_prepare(*args, **kwargs)
            captured.update(split=split_hash(prepared), train=len(prepared.X_train), test=len(prepared.X_test))
            return prepared

        orchestrator.analysis_agent.prepare = _prepare
        events: list[tuple[str, dict]] = []

        with tempfile.TemporaryDirectory(prefix="deney-") as tmp, warnings.catch_warnings(record=True) as caught:
            warnings.simplefilter("always")
            db_path = str(Path(tmp) / "run.db")
            if mode == "D":
                record["memory_pool"] = build_pool(db_path, task["sources"], spec["csv_sha256"])
            result = orchestrator.run(
                task["csv_path"], spec["target"], db_path,
                dataset_name=spec["name"], task_type=spec["task_type"],
                emit=lambda agent, kind, message, payload=None: events.append((kind, payload or {})),
            )
            if mode == "C" and result.run_id is not None:
                record["memory_rows"] = export_experiences(db_path, result.run_id)

        attempts, best_ordinal = _summarize_attempts(result)
        final = result.final_test_scores or {}
        score = final.get("final_test_primary_score")
        valid = result.status == "completed" and score is not None and math.isfinite(score)
        memory = result.memory or {}
        retrieved = memory.get("retrieved", [])
        if spec["name"] in {r["source_dataset"] for r in retrieved}:
            raise ProtocolError("Bellek izolasyonu ihlali: hedef veri seti geri çağrıldı.")
        evaluated = [a for a in attempts if a["ordinal"] is not None]
        successes = [a for a in evaluated if a["status"] == "success"]
        best = result.best_strategy or {}
        record.update({
            "status": "success" if valid else "failed",
            "error": None if valid else (result.error_message or "Nihai test skoru üretilemedi."),
            "primary_metric": result.primary_metric,
            "cv_primary": result.best_cv_score,
            "cv_secondary": next((a["cv_secondary"] for a in evaluated if a["ordinal"] == best_ordinal), None),
            "test_primary": score,
            "test_secondary": final.get("final_test_secondary_score"),
            "test_detail": final.get("final_test_metrics_detail"),
            "best_strategy": best,
            "best_decision_source": next(
                (a["decision_source"] for a in evaluated if a["ordinal"] == best_ordinal), None),
            "best_attempt_ordinal": best_ordinal,
            "first_attempt_cv": successes[0]["cv_primary"] if successes else None,
            "attempts": attempts,
            "evaluated_attempts": len(evaluated),
            "failed_attempts": sum(a["status"] == "failed" for a in evaluated),
            "invalid_attempts": sum(a["status"] == "invalid" for a in attempts),
            "duplicate_rejections": sum(
                kind == "strategy_rejected" and p.get("reason") == "duplicate" for kind, p in events),
            "loop_slots_used": max(
                (p.get("attempt_number", 0) for kind, p in events if kind == "strategy_generated"), default=0),
            "termination_reason": result.termination_reason,
            "duration_seconds": result.total_duration_secs,
            "strategy_calls": result.total_llm_calls,
            "provider_calls": result.provider_calls,
            "memory": memory or None,
            "memory_hit": memory.get("hit") if mode == "D" else None,
            "memory_retrieved": len(retrieved) if mode == "D" else None,
            "memory_top_similarity": max((r["similarity"] for r in retrieved), default=None),
            "memory_pool_rows": record.get("memory_pool", {}).get("rows"),
            "split_sha256": captured.get("split"),
            "train_rows": captured.get("train"),
            "test_rows": captured.get("test"),
            "test_evaluations": sum(kind == "final_evaluation_started" for kind, _ in events),
            "convergence_warnings": sum(w.category.__name__ == "ConvergenceWarning" for w in caught),
        })
        stop_reason = next((p.get("provider_error") for kind, p in reversed(events) if kind == "strategy_unavailable"), None)
    except Exception as exc:
        record.update(status="failed", error=f"{type(exc).__name__}: {exc}", traceback=traceback.format_exc()[-4000:])
        record.setdefault("duration_seconds", time.time() - started)
        record.setdefault("provider_calls", getattr(client, "session_provider_calls", 0))
    if tokens is not None:
        _record_llm_usage(record, client, tokens, stop_reason)
    return record


def _record_llm_usage(record: dict, client, tokens, stop_reason: str | None) -> None:
    """Token, maliyet ve başarısız çağrıları yazar; sağlayıcı hatasıyla biten koşuyu başarısız sayar."""
    record.update(
        prompt_tokens=tokens.prompt_tokens, output_tokens=tokens.output_tokens,
        cost_usd=gemini.cost_usd(tokens.prompt_tokens, tokens.output_tokens),
        failed_calls=len(tokens.failures), call_errors=tokens.failures,
        last_error_code=tokens.failures[-1] if tokens.failures else None, last_call_failed=tokens.last_call_failed,
        fallback_used=bool(getattr(client, "fallback_activated", False)),
    )
    if record["mode"] not in ("C", "D"):
        return
    outcome = gemini.label_outcome(record, stop_reason=stop_reason, fallback_used=record["fallback_used"])
    record["llm_outcome"], record["llm_stop_reason"] = outcome, stop_reason
    if outcome in (gemini.PROVIDER_ERROR, gemini.FALLBACK) and record["status"] == "success":
        # Skor kayıtta kalır, ama koşu LLM başarısı sayılmaz ve karşılaştırmaya girmez.
        record.update(status="failed", error=f"{outcome}: {record['last_error_code'] or stop_reason}")


# ---------------------------------------------------------------------------
# Izgara
# ---------------------------------------------------------------------------

class GridStopped(RuntimeError):
    """Bütçe veya sağlayıcı kuralı ızgarayı durdurdu; aynı komutla sürdürülebilir."""


class Grid:
    """Koşu kayıtlarını yönetir; sıralama ve devam kurallarını uygular."""

    def __init__(self, out_dir: Path, specs: list[dict], seeds: list[int], modes: list[str],
                 client: str, *, pool_specs: list[dict] | None = None, options: dict | None = None,
                 data_dir: Path = DATA_DIR, budget: gemini.Budget | None = None) -> None:
        self.out_dir, self.specs, self.seeds, self.modes = Path(out_dir), specs, seeds, modes
        self.client, self.options, self.data_dir = client, options or {}, data_dir
        # Havuz, koşulan alt küme ne olursa olsun bütün veri setlerini kapsar.
        self.pool_specs = pool_specs or specs
        self.budget = budget

    def path(self, dataset: str, seed: int, mode: str) -> Path:
        return self.out_dir / "runs" / f"{run_key(dataset, seed, mode)}.json"

    def load(self, dataset: str, seed: int, mode: str) -> dict | None:
        path = self.path(dataset, seed, mode)
        return json.loads(path.read_text(encoding="utf-8")) if path.is_file() else None

    def pending(self, modes: list[str], retry_failed: bool = False) -> list[dict]:
        tasks = []
        for seed in self.seeds:
            for spec in self.specs:
                for mode in modes:
                    existing = self.load(spec["name"], seed, mode)
                    if existing and not (retry_failed and existing["status"] == "failed"):
                        continue
                    previous = []
                    if existing:
                        previous = existing.get("previous_failures", []) + [
                            {"error": existing["error"], "started_at_utc": existing["started_at_utc"],
                             "provider_calls": existing.get("provider_calls") or 0}]
                    tasks.append({
                        **self.options, "spec": spec, "seed": seed, "mode": mode, "client": self.client,
                        "csv_path": str(verify_local(spec, self.data_dir)), "previous_failures": previous,
                    })
        return tasks

    def attach_sources(self, task: dict) -> dict:
        """Mod D görevine havuzu ekler; eksik Mod C koşusu varsa reddeder."""
        from experiments.memory_pool import select_sources

        seed, spec = task["seed"], task["spec"]
        records, missing = [], []
        for source in self.pool_specs:
            rec = self.load(source["name"], seed, "C")
            if rec:
                records.append({**rec, "source": source.get("source")})
            else:
                missing.append(source["name"])
        if missing:
            raise ProtocolError(f"Tohum {seed}: Mod C koşuları eksik ({', '.join(missing)}); Mod D başlatılamaz.")
        return {**task, "sources": select_sources(records, spec["name"], spec["csv_sha256"], seed)}

    def provider_calls_spent(self) -> int:
        """Bu klasörde bugüne kadar yapılan sağlayıcı çağrıları (yinelenenler dahil)."""
        return sum(
            int(r.get("provider_calls") or 0) + sum(p.get("provider_calls", 0) for p in r.get("previous_failures", []))
            for r in self.records()
        )

    def records(self) -> list[dict]:
        order = {s["name"]: i for i, s in enumerate(self.pool_specs)}
        rows = [json.loads(p.read_text(encoding="utf-8")) for p in (self.out_dir / "runs").glob("*.json")]
        return sorted(rows, key=lambda r: (order.get(r["dataset"], 999), r["seed"], r["mode"]))

    def pending_provider_retries(self, seed: int, mode: str) -> list[dict]:
        """Sağlayıcı hatasıyla biten ve henüz yinelenmemiş koşular (en çok bir yineleme)."""
        tasks = []
        for spec in self.specs:
            old = self.load(spec["name"], seed, mode)
            if not old or old.get("llm_outcome") != gemini.PROVIDER_ERROR or old["previous_failures"]:
                continue
            kept = ("error", "started_at_utc", "provider_calls", "failed_calls", "call_errors", "cost_usd",
                    "prompt_tokens", "output_tokens")
            tasks.append({
                **self.options, "spec": spec, "seed": seed, "mode": mode, "client": self.client,
                "csv_path": str(verify_local(spec, self.data_dir)), "previous_failures": [{k: old.get(k) for k in kept}],
            })
        return tasks

    def _archive_failure(self, task: dict) -> None:
        """Yinelenen koşunun ilk kaydı üzerine yazılmaz."""
        path = self.path(task["spec"]["name"], task["seed"], task["mode"])
        if task["previous_failures"] and path.is_file():
            atomic_write(self.out_dir / "hatali_kosular" / path.name, path.read_text(encoding="utf-8"))

    def _execute_budgeted(self, tasks: list[dict]) -> None:
        """Koşuları sırayla yürütür; her koşudan önce bütçeyi, sonra sağlayıcı durumunu denetler."""
        consecutive = 0
        for task in tasks:
            if task["mode"] in ("C", "D"):
                reason = self.budget.blocks_run(self.records(), MAX_LLM_CALLS)
                if reason:
                    raise GridStopped(reason)
            self._archive_failure(task)
            self.execute([task], workers=1)
            record = self.load(task["spec"]["name"], task["seed"], task["mode"])
            if gemini.halts_grid(record):
                raise GridStopped(f"sağlayıcı istek, kimlik, ödeme veya kota hatası ({record['last_error_code']})")
            if task["mode"] in ("C", "D"):
                consecutive = consecutive + 1 if record.get("llm_outcome") == gemini.PROVIDER_ERROR else 0
                if consecutive >= gemini.MAX_CONSECUTIVE:
                    raise GridStopped(f"art arda {consecutive} koşu sağlayıcı hatasıyla bitti")

    def run_blocks(self) -> str | None:
        """
        Tohum tohum tam blok: A, B, C → hatalı C'leri bir kez yinele → D → hatalı D'leri bir kez yinele.

        Durma nedenini döndürür; bütün bloklar bittiyse None.
        """
        try:
            for seed in self.seeds:
                block = Grid(self.out_dir, self.specs, [seed], self.modes, self.client, pool_specs=self.pool_specs,
                             options=self.options, data_dir=self.data_dir, budget=self.budget)
                todo = block.pending(self.modes)
                started = any(self.load(s["name"], seed, m) for s in self.specs for m in ("C", "D"))
                reason = self.budget.blocks_seed(self.records()) if todo and not started and not self.options.get("smoke") else None
                if reason:
                    raise GridStopped(reason)
                block._execute_budgeted(block.pending([m for m in self.modes if m != "D"]))
                if not any(self.load(s["name"], seed, "D") for s in self.pool_specs):
                    block._execute_budgeted(block.pending_provider_retries(seed, "C"))
                if "D" in self.modes:
                    block._execute_budgeted([block.attach_sources(t) for t in block.pending(["D"])])
                    block._execute_budgeted([block.attach_sources(t) for t in block.pending_provider_retries(seed, "D")])
        except GridStopped as stop:
            print(f"DURDU: {stop}")
            return str(stop)
        return None

    def execute(self, tasks: list[dict], workers: int, max_total_calls: int | None = None) -> None:
        if not tasks:
            return
        queue, running = list(tasks), {}
        context = multiprocessing.get_context("spawn")
        with ProcessPoolExecutor(max_workers=workers, mp_context=context) as pool:
            while queue or running:
                while queue and len(running) < workers:
                    if max_total_calls is not None:
                        worst_case = self.provider_calls_spent() + (len(running) + 1) * MAX_LLM_CALLS
                        if worst_case > max_total_calls:
                            break
                    task = queue.pop(0)
                    running[pool.submit(execute_run, task)] = task
                if not running:
                    print(f"DURDU: --max-total-calls sınırı ({max_total_calls}); {len(queue)} koşu başlatılmadı.")
                    return
                done, _ = wait(running, return_when=FIRST_COMPLETED)
                for future in done:
                    task = running.pop(future)
                    record = future.result()  # işçi çökmesi burada yükselir; kayıt yazılmaz
                    atomic_write(self.path(record["dataset"], record["seed"], record["mode"]),
                                 json.dumps(record, ensure_ascii=False, default=str))
                    print(f"[{_now()}] {run_key(record['dataset'], record['seed'], record['mode']):<36} "
                          f"{record['status']:<8} {record.get('duration_seconds') or 0:7.1f} sn  "
                          f"{record.get('error') or ''}", flush=True)

    def run(self, workers: int, retry_failed: bool = False, max_total_calls: int | None = None) -> None:
        first = [m for m in self.modes if m != "D"]
        if retry_failed and "C" in self.modes:
            # Yinelenen C koşusu havuzu değiştirir; o tohumun eski D sonuçları geçersiz kalır.
            for seed in self.seeds:
                c_failed = any((self.load(s["name"], seed, "C") or {}).get("status") == "failed" for s in self.specs)
                if c_failed and any(self.load(s["name"], seed, "D") for s in self.pool_specs):
                    raise ProtocolError(
                        f"Tohum {seed}: Mod D bu havuzla koşulmuş; başarısız Mod C yalnızca yeni bir --out ile yinelenebilir.")
        self.execute(self.pending(first, retry_failed), workers, max_total_calls)
        if "D" in self.modes:
            tasks = [self.attach_sources(t) for t in self.pending(["D"], retry_failed)]
            self.execute(tasks, workers, max_total_calls)


def verify_records(records: list[dict]) -> list[str]:
    """Bölme eşleşmesini, tek test kullanımını ve bellek izolasyonunu denetler."""
    problems, splits = [], {}
    for rec in records:
        if rec["status"] != "success":
            continue
        key = run_key(rec["dataset"], rec["seed"], rec["mode"])
        splits.setdefault((rec["dataset"], rec["seed"]), {}).setdefault(rec["split_sha256"], []).append(rec["mode"])
        if rec["client"] != "gemini" and rec["provider_calls"]:
            problems.append(f"{key}: deterministik kolda sağlayıcı çağrısı yapıldı.")
        if rec["test_evaluations"] != 1:
            problems.append(f"{key}: test bölümü {rec['test_evaluations']} kez kullanıldı.")
        if rec["mode"] == "D" and rec["dataset"] in rec["memory_pool"]["source_datasets"]:
            problems.append(f"{key}: bellek havuzunda hedef veri seti var.")
        if rec["mode"] != "D" and rec.get("memory"):
            problems.append(f"{key}: Mod {rec['mode']} belleği okudu.")
    problems += [f"{d} s{s}: yöntemler farklı bölme kullandı: {v}" for (d, s), v in splits.items() if len(v) > 1]
    return problems


def _csv_text(fields: tuple[str, ...], rows: list[dict]) -> str:
    import io

    buffer = io.StringIO()
    writer = csv.DictWriter(buffer, fieldnames=fields, extrasaction="ignore", lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
    return buffer.getvalue()


def export(out_dir: Path, records: list[dict]) -> None:
    """results.csv, attempts.csv ve results.json dosyalarını yazar."""
    rows = [{**r, "previous_failures": len(r.get("previous_failures", []))} for r in records]
    attempts = [
        {**a, **{k: r[k] for k in ("dataset", "task_type", "seed", "mode", "client")}}
        for r in records for a in r["attempts"]
    ]
    atomic_write(out_dir / "results.csv", _csv_text(RESULT_FIELDS, rows))
    atomic_write(out_dir / "attempts.csv", _csv_text(ATTEMPT_FIELDS, attempts))
    atomic_write(out_dir / "results.json", json.dumps(records, ensure_ascii=False, indent=1, default=str))


def build_config(client: str, smoke: bool, specs: list[dict]) -> dict:
    return {
        "client": client, "smoke": smoke,
        "protocol_sha256": verify_protocol(),
        "manifest_sha256": sha256_file(MANIFEST_PATH),
        "src_sha256": source_tree_hash(),
        "src_file": verify_code_root(),
        "gemini": gemini.settings() if client == "gemini" else None,
        "packages": {p: metadata.version(p) for p in PACKAGES},
        "python": platform.python_version(),
        "limits": {
            "max_attempts": MAX_ATTEMPTS, "max_consecutive_no_improvement": MAX_NO_IMPROVE,
            "time_limit_seconds": TIME_LIMIT_SECS, "max_llm_calls": MAX_LLM_CALLS, "cv_splits": N_CV_SPLITS,
        },
        "planned": {
            "datasets": [s["name"] for s in specs],
            "seeds": [SMOKE_SEED] if smoke else list(SEEDS), "modes": list(MODES),
        },
        "platform": platform.platform(),
        "git_sha": _git("rev-parse", "HEAD"),
        "git_dirty": bool(_git("status", "--porcelain")),
        "created_at_utc": _now(),
    }


def ensure_config(out_dir: Path, config: dict) -> dict:
    """İlk koşuda yapılandırmayı yazar; devam ederken dondurulmuş alanları karşılaştırır."""
    path = Path(out_dir) / "config.json"
    if not path.is_file():
        atomic_write(path, json.dumps(config, ensure_ascii=False, indent=2))
        return config
    saved = json.loads(path.read_text(encoding="utf-8"))
    changed = [f for f in FROZEN_FIELDS if saved.get(f) != config.get(f)]
    if changed:
        raise ProtocolError(
            f"{out_dir} farklı bir yapılandırmayla başlatılmış ({', '.join(changed)}). "
            "Sonuçları karıştırmamak için yeni bir --out klasörü kullanın."
        )
    return saved


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--client", required=True, choices=CLIENT_NAMES)
    parser.add_argument("--smoke", action="store_true", help="Altyapı denetimi: ayrı tohum ve klasör; sonuç sayılmaz.")
    parser.add_argument("--datasets", nargs="+", help="Alt küme (varsayılan: hepsi).")
    parser.add_argument("--seeds", nargs="+", type=int, help="Protokol tohumlarının alt kümesi.")
    parser.add_argument("--modes", nargs="+", choices=MODES, default=list(MODES))
    parser.add_argument("--workers", type=int, default=3)
    parser.add_argument("--threads", type=int, default=1, choices=(1, 2), help="İşçi başına iş parçacığı.")
    parser.add_argument("--retry-failed", action="store_true")
    parser.add_argument("--out", type=Path)
    parser.add_argument("--confirm-cost", action="store_true", help="Yalnızca gemini: ücretli çağrıları onayla.")
    parser.add_argument("--max-total-calls", type=int, help="Yalnızca gemini: toplam sağlayıcı çağrısı üst sınırı.")
    parser.add_argument("--prior-calls", type=int, help="Yalnızca gemini: bu klasör dışında yapılmış çağrılar (pilot dahil).")
    parser.add_argument("--prior-usd", type=float, default=0.0, help="Yalnızca gemini: önceki çağrıların maliyeti.")
    parser.add_argument("--max-total-usd", type=float, default=gemini.TOTAL_USD, help="Yalnızca gemini: toplam maliyet sınırı.")
    args = parser.parse_args(argv)
    if args.client == "stub" and not args.smoke:
        parser.error("stub istemcisi yalnızca --smoke ile kullanılır (protokol 6. bölüm).")
    if args.client == "gemini" and not (args.confirm_cost and args.max_total_calls):
        parser.error("gemini ücretlidir: --confirm-cost ve --max-total-calls birlikte zorunludur.")
    if args.client == "gemini":
        limit = gemini.PILOT_CALLS if args.smoke else gemini.TOTAL_CALLS
        if args.prior_calls is None or args.prior_calls < 0 or args.prior_usd < 0:
            parser.error("gemini: --prior-calls zorunludur (önceki çağrı yoksa 0) ve negatif olamaz.")
        if args.max_total_calls > limit or not 0 < args.max_total_usd <= gemini.TOTAL_USD:
            parser.error(f"gemini: en çok {limit} çağrı ve {gemini.TOTAL_USD} USD (protokol eki).")
        if args.workers != 1:
            parser.error("gemini tek işçiyle koşar: --workers 1")
        if args.retry_failed:
            parser.error("gemini: hatalı koşular eke göre kendiliğinden bir kez yinelenir; --retry-failed kullanılmaz.")
        if not args.smoke and (args.datasets or args.modes != list(MODES)):
            parser.error("gemini yalnızca tam blok koşar: --datasets ve --modes yalnızca --smoke ile verilebilir.")
    if args.smoke and args.seeds:
        parser.error("--smoke kendi tohumunu kullanır; --seeds verilemez.")
    if args.seeds and set(args.seeds) - set(SEEDS):
        parser.error(f"Yalnızca protokol tohumları kullanılabilir: {SEEDS}")
    if args.workers < 1:
        parser.error("--workers en az 1 olmalı.")
    return args


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    all_specs = load_manifest()
    names = args.datasets or [s["name"] for s in all_specs]
    unknown = set(names) - {s["name"] for s in all_specs}
    if unknown:
        print(f"Bilinmeyen veri seti: {', '.join(sorted(unknown))}")
        return 2
    specs = [s for s in all_specs if s["name"] in names]
    pool_specs = specs if args.smoke else all_specs
    out_dir = args.out or RESULTS_DIR / (f"smoke_{args.client}" if args.smoke else args.client)

    # numpy yüklenmeden önce işçilere aktarılmalı (spawn ortamı devralır).
    for var in THREAD_VARS:
        os.environ[var] = str(args.threads)
    if args.client != "gemini":
        # Deterministik kollar sağlayıcı yapılandırmasını ve yanıt önbelleğini hiç görmez.
        for var in ("LLM_PROVIDER", "LLM_API_KEY", "LLM_CACHE_PATH"):
            os.environ.pop(var, None)
    else:
        gemini.fix_environment()
    try:
        create_client(args.client, confirm_cost=args.confirm_cost)
        config = build_config(args.client, args.smoke, pool_specs)
        if args.client == "gemini" and not args.smoke:
            config["gemini"]["addendum_sha256"] = gemini.verify_addendum(config["src_sha256"])
        config = ensure_config(out_dir, config)
        grid = Grid(
            out_dir, specs, [SMOKE_SEED] if args.smoke else sorted(args.seeds or SEEDS, key=SEEDS.index), args.modes,
            args.client, pool_specs=pool_specs,
            options={**{k: config[k] for k in ("protocol_sha256", "src_sha256", "git_sha")}, "confirm_cost": args.confirm_cost, "smoke": args.smoke},
            # Pilotun 30 çağrılık kendi sınırı vardır; önceki çağrılar yalnızca ana ızgaranın sınırından düşer.
            budget=gemini.Budget(args.max_total_calls, 0 if args.smoke else args.prior_calls,
                                 args.max_total_usd, args.prior_usd)
            if args.client == "gemini" else None,
        )
        try:
            if grid.budget:
                grid.run_blocks()
            else:
                grid.run(args.workers, args.retry_failed)
        finally:
            records = grid.records()
            export(out_dir, records)
    except (ProtocolError, ClientUnavailable) as exc:
        print(f"HATA: {exc}")
        return 2

    problems = verify_records(records)
    if source_tree_hash() != config["src_sha256"]:
        problems.append("src/ ağacı koşu sırasında değişti.")
    for problem in problems:
        print(f"PROTOKOL İHLALİ: {problem}")
    failed = sum(r["status"] != "success" for r in records)
    if grid.budget:
        print(f"Gemini: {grid.budget.calls(records)}/{grid.budget.max_calls} çağrı, "
              f"{grid.budget.usd(records):.4f}/{grid.budget.max_usd} USD (önceki çağrılar dahil)")
    print(f"{len(records)} kayıt, {failed} başarısız, {len(problems)} protokol ihlali → {out_dir}")
    return 1 if problems else 0


if __name__ == "__main__":
    raise SystemExit(main())
