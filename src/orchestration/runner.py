"""
FR-07 — Deterministik Orkestratör: Geri Bildirim Döngüsü ve Özdenetim.

Dışa açık sınıf: Orchestrator

Orkestratör ajanlar arası akışı, geçerlilik kontrollerini, hataları ve
çalışma sınırlarını (deneme, LLM çağrısı, süre) yönetir:

  Analysis & Preprocessing Agent  → doğrulama, bölme, profil, sütun filtreleme
  Experience Memory               → (yalnızca Mod D) benzerlik tabanlı geri çağırma
  Strateji kaynağı                → A: sabit, B: kural tabanlı, C/D: LLM + geri bildirim
  Evaluation & Self-Correction    → CV değerlendirme, geri bildirim, en iyi strateji
  Nihai test                      → yalnızca bir kez; seçime geri beslenmez

İsteğe bağlı `emit(agent, event_type, message, payload)` geri çağrısı ile her
adım yapılandırılmış olay olarak yayımlanır (Agent Workspace).
"""

from __future__ import annotations

import inspect
import json
import logging
import sqlite3
import time
from dataclasses import dataclass, field
from typing import Any, Callable, Optional

from src.agents.analysis_agent import AnalysisAgent, AnalysisError, PreparedData
from src.agents.evaluation_agent import EvaluationAgent, is_better
from src.core.hashing import compute_profile_hash, compute_strategy_signature
from src.datasets.access import grant_dataset_access
from src.datasets.repository import build_profile_summary, save_dataset, save_dataset_profile
from src.evaluation.metrics import (
    build_preprocessor_from_strategy,
    evaluate_on_test,
    evaluate_strategy,
    validate_strategy,
)
from src.evaluation.repository import save_evaluation_attempt
from src.experience_memory.retrieval import (
    PROTOCOL_VERSION,
    characteristics_from_profile,
    compute_fingerprint,
    finalize_run_experiences,
    record_experience,
    retrieve_similar_experiences,
    save_retrieval,
    update_retrieval_usage,
)
from src.experience_memory.store import safe_record_attempt
from src.llm_client import (
    DECISION_SOURCE_RULE_BASED,
    RuleBasedStrategyClient,
    StubLLMClient,
    create_llm_client,
)
from src.memory import create_analysis_run, save_analysis_report, update_analysis_run
from src.orchestration.config import OrchestratorConfig
from src.orchestration.models import AnalysisResult, AttemptRecord
from src.profiling.loader import DatasetLoadError
from src.orchestration.utils import _file_hash
from src.persistence.db import init_db
from src.preprocessing.pipeline import build_baseline_preprocessor
from src.preprocessing.repository import upsert_strategy
from src.preprocessing.strategy import select_preprocessing_strategy
from src.profiling.loader import load_dataset

logger = logging.getLogger(__name__)

EmitFn = Callable[[str, str, str, Optional[dict]], None]

# Mod A sabit strateji. Mod B türetilmiş stratejiyle aynı anahtar kümesini kullanır.
_BASELINE_STRATEGY: dict = {
    "imputation_numeric":    "median",
    "imputation_categorical": "most_frequent",
    "scaling_method":        "standard",
    "encoding_method":       "onehot",
    "outlier_handling":      "none",
    "feature_selection":     "none",
}

_MEMORY_PRELOAD_LIMIT = 3


def _noop_emit(agent: str, event_type: str, message: str, payload: Optional[dict] = None) -> None:
    return None


@dataclass
class _RunContext:
    """
    run() boyunca taşınan çalışma durumu.

    Private metotlar arası state geçişini sağlar; döngü değişkenlerinin
    yanlışlıkla sıfırlanmasını engeller.
    """
    conn:    sqlite3.Connection
    cfg:     OrchestratorConfig
    t_start: float
    # _load_and_register
    run_id:     Optional[int] = None
    dataset_id: Optional[int] = None
    dataset_hash: str         = ""
    task_type:  str           = ""
    user_id:    Optional[int] = None
    job_id:     Optional[str] = None
    # _split_and_profile
    X_train:         Any  = None
    X_test:          Any  = None
    y_train:         Any  = None
    y_test:          Any  = None
    numeric_cols:    list = field(default_factory=list)
    cat_cols:        list = field(default_factory=list)
    profile_summary: dict = field(default_factory=dict)
    profile_hash:    str  = ""
    prepared:        Optional[PreparedData] = None
    fingerprint:     dict = field(default_factory=dict)
    # _query_memory
    memory_strategies: list = field(default_factory=list)
    memory_summary:    Optional[dict] = None
    retrieval_id:      Optional[int]  = None
    memory_usage:      list = field(default_factory=list)
    # _run_feedback_loop
    attempts:            list          = field(default_factory=list)
    best_score:          Optional[float] = None
    best_strategy:       Optional[dict]  = None
    best_strategy_id:    Optional[int]   = None
    best_primary_metric: Optional[str]   = None
    best_attempt:        Optional[AttemptRecord] = None
    # _run_feedback_loop / _run_single_attempt
    llm_call_count:      int = 0
    provider_call_count: int = 0
    termination_reason:  str = ""
    deadline_ts:         Optional[float] = None
    emit:                EmitFn = _noop_emit
    protocol:            dict = field(default_factory=dict)
    # _evaluate_final
    final_scores: Optional[dict] = None


class Orchestrator:
    """
    Çok ajanlı ön işleme orkestrasyonu (FR-07, Mod A/B/C/D).

    Akış:
      1. Veri setini doğrula ve kaydet (içerik hash'i).
      2. Analysis Agent: hedef/görev doğrulama, bölme (sızıntı önleme),
         eğitim bölümü profili, geçersiz sütunların çıkarılması.
      3. Mod D: deneyim belleğinden benzerlik tabanlı geri çağırma.
      4. Döngü: strateji seç → doğrula → CV değerlendir → geri bildirim →
                durdurma koşulu → belleği güncelle.
      5. En iyi stratejiyle test setini değerlendir (bir kez).
      6. Raporu kaydet.
    """

    def __init__(
        self,
        llm_client=None,
        config: OrchestratorConfig | None = None,
    ):
        self.config = config or OrchestratorConfig()
        self.llm    = llm_client or create_llm_client()
        self.analysis_agent   = AnalysisAgent()
        self.evaluation_agent = EvaluationAgent()

    def run(
        self,
        csv_path:     str,
        target:       str,
        db_path:      str,
        user_request: str = (
            "Veri setini analiz et ve en iyi önişleme stratejisini bul."
        ),
        user_id:      int = 1,
        *,
        dataset_id:   Optional[int] = None,
        dataset_name: Optional[str] = None,
        task_type:    Optional[str] = None,
        emit:         Optional[EmitFn] = None,
        llm_budget:   Optional[int] = None,
        deadline_ts:  Optional[float] = None,
        job_id:       Optional[str] = None,
        llm_mode:     Optional[str] = None,
    ) -> AnalysisResult:
        """
        Args (yalnızca anahtar kelime):
            dataset_id:  Önceden kaydedilmiş veri seti (Research Agent / yükleme).
                         Verilirse dosya bütünlüğü (SHA-256) kayıtla karşılaştırılır.
            task_type:   İstenen görev türü; hedefle uyumluluğu doğrulanır.
            emit:        Olay geri çağrısı (agent, event_type, message, payload).
            llm_budget:  Paylaşılan iş akışı bütçesinden kalan LLM çağrısı.
            deadline_ts: Paylaşılan iş akışı son zamanı (epoch saniye).
        """
        t_start = time.time()
        conn    = init_db(db_path)
        ctx     = _RunContext(conn=conn, cfg=self.config, t_start=t_start)
        ctx.emit        = self._safe_emit(emit)
        ctx.deadline_ts = deadline_ts
        ctx.user_id     = user_id
        ctx.job_id      = job_id

        try:
            set_seed = getattr(self.llm, "set_seed", None)
            if callable(set_seed):
                set_seed(self.config.random_seed)
            df = self._load_and_register(
                ctx, csv_path, target, user_request, user_id,
                dataset_id=dataset_id, dataset_name=dataset_name, llm_mode=llm_mode,
                requested_task_type=task_type,
            )
            self._split_and_profile(ctx, target, df, requested_task_type=task_type)
            budget = self.config.max_llm_calls if llm_budget is None else max(0, int(llm_budget))
            self.llm.begin_session(budget)
            if ctx.cfg.experiment_mode in ("A", "B"):
                ctx.emit("memory", "memory_skipped",
                         f"Mod {ctx.cfg.experiment_mode}: deneyim belleği kullanılmaz (deney tasarımı).", None)
                self._run_mode_ab(ctx)
            else:
                self._query_memory(ctx)
                self._run_feedback_loop(ctx)
            self._evaluate_final(ctx)
            return self._save_and_return(ctx)
        except Exception as exc:
            return self._handle_error(ctx, exc)

    @staticmethod
    def _safe_emit(emit: Optional[EmitFn]) -> EmitFn:
        if emit is None:
            return _noop_emit

        def _wrapped(agent: str, event_type: str, message: str, payload: Optional[dict] = None) -> None:
            try:
                emit(agent, event_type, message, payload)
            except Exception as exc:  # olay yayını analizi asla durdurmaz
                logger.warning("Olay yayını başarısız (%s): %s", event_type, exc)
        return _wrapped

    def _deadline_exceeded(self, ctx: _RunContext) -> bool:
        now = time.time()
        if ctx.deadline_ts is not None and now > ctx.deadline_ts:
            return True
        return now - ctx.t_start > ctx.cfg.time_limit_seconds

    # ----------------------------------------------------------------
    # Adım 1 — Veri yükleme ve kayıt
    # ----------------------------------------------------------------

    def _load_and_register(
        self,
        ctx:          _RunContext,
        csv_path:     str,
        target:       str,
        user_request: str,
        user_id:      int,
        *,
        dataset_id:   Optional[int] = None,
        dataset_name: Optional[str] = None,
        llm_mode:     Optional[str] = None,
        requested_task_type: Optional[str] = None,
    ) -> Any:
        ctx.emit("analysis", "dataset_loading", "Veri seti yükleniyor ve bütünlüğü doğrulanıyor.",
                 {"dataset_id": dataset_id})
        df        = load_dataset(csv_path)
        file_hash = _file_hash(csv_path)
        # Hedef/görev uyumsuzluğu analiz kaydı oluşturulmadan önce reddedilir.
        self.analysis_agent.resolve_task_type(df, target, requested_task_type)

        if dataset_id is not None:
            row = ctx.conn.execute(
                "SELECT id, file_hash, name FROM datasets WHERE id = ?", (dataset_id,)
            ).fetchone()
            if row is None:
                raise AnalysisError(f"Kayıtlı veri seti bulunamadı: dataset_id={dataset_id}")
            if row["file_hash"] != file_hash:
                raise AnalysisError(
                    f"Veri seti bütünlük kontrolü başarısız (dataset_id={dataset_id}): "
                    "dosya içeriği kayıtlı SHA-256 ile eşleşmiyor."
                )
        else:
            dataset_id = save_dataset(ctx.conn, {
                "name":         dataset_name or csv_path.split("/")[-1],
                "file_path":    csv_path,
                "file_hash":    file_hash,
                "row_count":    len(df),
                "column_count": len(df.columns),
            })
            # Dosyayı kullanıcı kendisi sağladı; içerik kayıtlı olsa bile erişim kazanır.
            grant_dataset_access(ctx.conn, user_id, dataset_id, dataset_name)

        run_id = create_analysis_run(
            ctx.conn,
            dataset_id      = dataset_id,
            user_request    = user_request,
            experiment_mode = ctx.cfg.experiment_mode,
            random_seed     = ctx.cfg.random_seed,
            max_attempts    = ctx.cfg.max_attempts,
            max_llm_calls   = ctx.cfg.max_llm_calls,
            user_id         = user_id,
        )
        ctx.conn.execute(
            "UPDATE analysis_runs SET job_id = ?, target_column = ?, llm_mode = ? WHERE id = ?",
            (ctx.job_id, target, llm_mode or self._llm_mode_label(), run_id),
        )
        ctx.conn.commit()

        ctx.dataset_id   = dataset_id
        ctx.dataset_hash = file_hash
        ctx.run_id       = run_id
        ctx.emit("analysis", "dataset_validated",
                 f"Veri seti doğrulandı: {len(df)} satır, {len(df.columns)} sütun.",
                 {"dataset_id": dataset_id, "run_id": run_id, "rows": len(df),
                  "columns": len(df.columns), "sha256": file_hash[:16]})
        return df

    def _llm_mode_label(self) -> str:
        if isinstance(self.llm, StubLLMClient):
            return "deterministic"
        if getattr(self.llm, "is_real_provider", False):
            return "llm"
        return "custom"

    # ----------------------------------------------------------------
    # Adım 2 — Bölme ve profilleme (Analysis Agent)
    # ----------------------------------------------------------------

    def _split_and_profile(
        self, ctx: _RunContext, target: str, df: Any, requested_task_type: Optional[str] = None,
    ) -> None:
        ctx.emit("analysis", "profiling_started",
                 "Analysis Agent: hedef doğrulanıyor, veri %80/%20 bölünüyor ve eğitim bölümü profilleniyor.",
                 {"target": target, "requested_task_type": requested_task_type})

        prepared = self.analysis_agent.prepare(
            df, target, requested_task_type=requested_task_type, random_seed=ctx.cfg.random_seed,
        )
        ctx.prepared  = prepared
        ctx.task_type = prepared.task_type

        profile_summary = build_profile_summary(prepared.legacy_profile, ctx.task_type)
        profile_hash    = compute_profile_hash(profile_summary)
        save_dataset_profile(ctx.conn, ctx.dataset_id, prepared.legacy_profile, profile_summary, profile_hash)

        ctx.X_train         = prepared.X_train
        ctx.X_test          = prepared.X_test
        ctx.y_train         = prepared.y_train
        ctx.y_test          = prepared.y_test
        ctx.numeric_cols    = prepared.numeric_cols
        ctx.cat_cols        = prepared.categorical_cols
        ctx.profile_summary = profile_summary
        ctx.profile_hash    = profile_hash
        ctx.fingerprint     = compute_fingerprint(prepared.extended_profile, list(prepared.dropped_columns))

        protocol = {
            "protocol_version": PROTOCOL_VERSION,
            "test_size": 0.2,
            "split": "stratified" if ctx.task_type == "classification" else "random",
            "requested_cv_splits": ctx.cfg.n_cv_splits,
            "random_seed": ctx.cfg.random_seed,
            "model": "logistic_regression" if ctx.task_type == "classification" else "ridge_regression",
            "primary_metric": "macro_f1" if ctx.task_type == "classification" else "rmse",
            "secondary_metric": "balanced_accuracy" if ctx.task_type == "classification" else "mae",
            "preprocessing_fit_scope": "training folds only",
        }
        if ctx.cfg.experiment_mode in ("C", "D"):
            info = getattr(self.llm, "reproducibility_info", None)
            protocol["llm"] = dict(info) if isinstance(info, dict) else {"client": type(self.llm).__name__}
        ctx.protocol = protocol
        stored_profile = dict(prepared.extended_profile)
        stored_profile["preparation"] = self.analysis_agent.describe_preparation(prepared)
        stored_profile["fingerprint"] = ctx.fingerprint
        ctx.conn.execute(
            "UPDATE analysis_runs SET task_type = ?, extended_profile = ?, protocol_json = ? WHERE id = ?",
            (ctx.task_type, json.dumps(stored_profile, ensure_ascii=False, default=str),
             json.dumps(protocol), ctx.run_id),
        )
        ctx.conn.commit()

        ext = prepared.extended_profile
        ctx.emit("analysis", "profiling_completed",
                 f"Profil hazır: görev={ctx.task_type}, {len(prepared.numeric_cols)} sayısal + "
                 f"{len(prepared.categorical_cols)} kategorik özellik, "
                 f"{len(prepared.dropped_columns)} sütun modelden çıkarıldı.",
                 {
                     **self.analysis_agent.describe_preparation(prepared),
                     "missing_ratio": ext.get("missing", {}).get("total_missing_ratio"),
                     "duplicate_rows": ext.get("duplicate_rows"),
                     "imbalance_ratio": ext.get("target", {}).get("imbalance_ratio"),
                     "warnings": ext.get("warnings", []),
                     "requirements": [r["detail"] for r in ext.get("requirements", [])],
                     "fingerprint": ctx.fingerprint,
                 })

    # ----------------------------------------------------------------
    # Adım 3 — Bellek sorgusu
    # ----------------------------------------------------------------

    def _query_memory(self, ctx: _RunContext) -> None:
        # Yalnızca Mod D geçmiş deneyim belleğini önyükler.
        # Mod C LLM döngüsü kullanır ama bellek önyüklemesi yapmaz.
        if ctx.cfg.experiment_mode != "D":
            ctx.emit("memory", "memory_skipped",
                     "Mod C: deneyim belleği okunmaz (yalnızca geri bildirimli öz-düzeltme). "
                     "Denemeler belleğe yazılır.", None)
            return

        ctx.emit("memory", "memory_search_started",
                 "Deneyim belleğinde benzer profilli geçmiş veri setleri aranıyor.",
                 {"fingerprint": ctx.fingerprint, "task_type": ctx.task_type,
                  "exclude_dataset_id": ctx.dataset_id})
        result = retrieve_similar_experiences(
            ctx.conn, ctx.fingerprint, ctx.task_type,
            exclude_dataset_id=ctx.dataset_id,
            exclude_dataset_hash=ctx.dataset_hash,
            user_id=ctx.user_id,
            top_k=_MEMORY_PRELOAD_LIMIT,
        )
        ctx.retrieval_id = save_retrieval(ctx.conn, ctx.run_id, ctx.job_id, result)
        summary = result.to_dict()
        ctx.memory_summary = {
            "hit": result.hit,
            "retrieval_id": ctx.retrieval_id,
            "considered_runs": result.considered_runs,
            "threshold": result.threshold,
            "retrieved": [
                {"experience_id": e.experience_id, "similarity": e.similarity,
                 "source_dataset": e.source_dataset_name, "source_run_id": e.source_run_id,
                 "cv_primary_score": e.cv_primary_score, "primary_metric": e.primary_metric}
                for e in result.experiences
            ],
            "nearest_below_threshold": result.nearest_below_threshold,
            "excluded": result.excluded,
            "avoid_count": len(result.avoid_signatures),
        }

        if not result.hit:
            nearest = result.nearest_below_threshold
            msg = "Bellek ISKASI (miss): eşik üstünde uyumlu deneyim yok."
            if nearest:
                msg += f" En yakın: {nearest['source_dataset_name']} (benzerlik {nearest['similarity']:.3f})."
            ctx.emit("memory", "memory_miss", msg, summary)
            return

        for exp in result.experiences:
            adapted, changes = self.analysis_agent.adapt_strategy(exp.strategy, ctx.prepared)
            ctx.memory_strategies.append({
                **adapted,
                "_memory": {
                    "experience_id": exp.experience_id,
                    "similarity": exp.similarity,
                    "source_dataset": exp.source_dataset_name,
                    "source_run_id": exp.source_run_id,
                    "adapted": bool(changes),
                    "changes": changes,
                    "reason": exp.reason,
                },
            })
        ctx.emit("memory", "memory_hit",
                 f"Bellek İSABETİ (hit): {len(result.experiences)} deneyim geri çağrıldı "
                 f"(en yüksek benzerlik {result.experiences[0].similarity:.3f}).",
                 summary)

    # ----------------------------------------------------------------
    # Mod A/B — Tek deneme ortak mekanizması
    # ----------------------------------------------------------------

    def _run_mode_ab(self, ctx: _RunContext) -> None:
        """
        Mod A: sabit baseline preprocessor, LLM yok.
        Mod B: profil tabanlı deterministik strateji, LLM yok.

        Her ikisi de tek deneme çalıştırır ve yalnızca evaluation_attempts'e
        yazar; experience_memory izolasyonu korunur.

        NOT — Deneme bütçesi farkı: A/B sabit 1 deneme; C/D max_attempts'e
        kadar döngü çalıştırır. Kontrollü deneylerde bu fark bir deneysel
        değişken olarak ele alınmalıdır.
        """
        if ctx.cfg.experiment_mode == "A":
            strategy    = dict(_BASELINE_STRATEGY)
            preprocessor = build_baseline_preprocessor(ctx.numeric_cols, ctx.cat_cols)
            source, rationale = "baseline", "Mod A: sabit referans ön işleme (median/most_frequent/one-hot/standard)."
        else:
            strategy    = self._derive_strategy_from_profile(ctx)
            preprocessor = build_preprocessor_from_strategy(
                strategy, ctx.numeric_cols, ctx.cat_cols, task_type=ctx.task_type or None
            )
            source = "rule_based_profile"
            rationale = (
                f"Mod B: eğitim profilinden kural tabanlı tek seçim "
                f"(ölçekleme={strategy['scaling_method']}, imputation={strategy['imputation_numeric']})."
            )
        ctx.emit("analysis", "strategy_generated", rationale,
                 {"attempt_number": 1, "strategy": strategy, "decision_source": source})
        self._run_single_attempt(ctx, strategy, preprocessor, source=source, rationale=rationale)
        ctx.termination_reason = "completed"

    def _run_single_attempt(
        self,
        ctx: _RunContext,
        strategy: dict,
        preprocessor,
        source: Optional[str] = None,
        rationale: Optional[str] = None,
    ) -> None:
        """
        Tek deneme çalıştırır. Yalnızca evaluation_attempts'e yazar;
        experience_memory'e yazmaz (Mod A/B bellek izolasyonu).
        """
        pmetric = "macro_f1" if ctx.task_type == "classification" else "rmse"
        mtype   = (
            "logistic_regression" if ctx.task_type == "classification"
            else "ridge_regression"
        )
        strategy_id = upsert_strategy(ctx.conn, strategy)
        t_attempt   = time.time()
        ctx.emit("evaluation", "evaluation_started",
                 f"Evaluation Agent: deneme #1 {ctx.cfg.n_cv_splits}-katlı CV ile değerlendiriliyor.",
                 {"attempt_number": 1})

        try:
            cv_result = self._evaluate_cv(ctx, strategy, preprocessor)
            cv_score = cv_result["cv_primary_score"]
            duration = cv_result["duration_seconds"]
            pmetric  = cv_result["primary_metric_name"]
            feedback = self.evaluation_agent.assess(
                task_type=ctx.task_type, attempt_number=1, strategy=strategy, cv_result=cv_result,
                previous_best_score=None, previous_best_strategy=None, status="success",
            )

            record = AttemptRecord(
                attempt_number     = 1,
                strategy           = strategy,
                strategy_id        = strategy_id,
                cv_primary_score   = cv_score,
                cv_secondary_score = cv_result.get("cv_secondary_score"),
                primary_metric     = pmetric,
                duration_seconds   = duration,
                status             = "success",
                decision_source    = source,
                rationale          = rationale,
                feedback           = feedback,
                n_cv_splits        = (cv_result.get("cv_scores_detail") or {}).get("n_splits"),
            )

            save_evaluation_attempt(
                ctx.conn, ctx.run_id, strategy_id,
                {
                    "attempt_number":      1,
                    "model_type":          cv_result.get("model_type", mtype),
                    "primary_metric_name": pmetric,
                    "cv_primary_score":    cv_score,
                    "cv_secondary_score":  cv_result.get("cv_secondary_score"),
                    "cv_scores_detail":    cv_result.get("cv_scores_detail"),
                    "duration_seconds":    duration,
                    "llm_call_count":      0,
                    "status":              "success",
                },
            )
            self._annotate_attempt(ctx, record, cv_result)

            ctx.attempts            = [record]
            ctx.best_score          = cv_score
            ctx.best_strategy       = strategy
            ctx.best_strategy_id    = strategy_id
            ctx.best_primary_metric = pmetric
            ctx.best_attempt        = record
            update_analysis_run(ctx.conn, ctx.run_id, "running", attempt_count=1)
            ctx.emit("evaluation", "evaluation_completed",
                     f"Deneme #1: CV {pmetric}={cv_score:.4f}.",
                     self._attempt_payload(record, cv_result))

        except Exception as exc:
            duration = time.time() - t_attempt
            logger.warning("Tek deneme değerlendirme hatası (mod A/B): %s", exc, exc_info=True)
            message = _user_error_message(exc, ATTEMPT_ERROR_MESSAGE)
            record = AttemptRecord(
                attempt_number     = 1,
                strategy           = strategy,
                strategy_id        = strategy_id,
                cv_primary_score   = None,
                cv_secondary_score = None,
                primary_metric     = pmetric,
                duration_seconds   = duration,
                status             = "failed",
                error_message      = message,
                decision_source    = source,
                rationale          = rationale,
            )
            save_evaluation_attempt(
                ctx.conn, ctx.run_id, strategy_id,
                {
                    "attempt_number":      1,
                    "model_type":          mtype,
                    "primary_metric_name": pmetric,
                    "cv_primary_score":    None,
                    "duration_seconds":    duration,
                    "llm_call_count":      0,
                    "status":              "failed",
                    "error_message":       message,
                },
            )
            self._annotate_attempt(ctx, record, None)
            ctx.attempts = [record]
            update_analysis_run(ctx.conn, ctx.run_id, "running", attempt_count=1)
            ctx.emit("evaluation", "evaluation_failed", f"Deneme #1 başarısız: {message}",
                     {"attempt_number": 1, "error": message})

    def _derive_strategy_from_profile(self, ctx: _RunContext) -> dict:
        """
        Eğitim verisinin çarpıklık dağılımına göre ön işleme stratejisi türetir.

        Çoğunluk oyu kuralı:
          - Sütunların yarısından fazlası |skewness| >= 1 → scaling="robust"
          - Eşitlik veya standart çoğunluğu → scaling="standard" (muhafazakâr)
          - imputation: "median" >= "mean" sayısı → "median" (eşitlikte median)
        Sayısal sütun yoksa veya türetme başarısız olursa baseline'a düşer.
        """
        if not ctx.numeric_cols:
            return dict(_BASELINE_STRATEGY)
        try:
            per_col = select_preprocessing_strategy(ctx.X_train, ctx.numeric_cols)
        except Exception as exc:
            logger.warning("Strateji türetme hatası, baseline'a düşüldü: %s", exc)
            return dict(_BASELINE_STRATEGY)
        if not per_col:
            return dict(_BASELINE_STRATEGY)

        scalers  = [v["scaler"]  for v in per_col.values()]
        imputers = [v["imputer"] for v in per_col.values()]

        scaling    = "robust"  if scalers.count("robust")  > scalers.count("standard") else "standard"
        imputation = "median"  if imputers.count("median") >= imputers.count("mean")    else "mean"

        return {
            "imputation_numeric":    imputation,
            "imputation_categorical": "most_frequent",
            "scaling_method":        scaling,
            "encoding_method":       "onehot",
            "outlier_handling":      "none",
            "feature_selection":     "none",
        }

    # ----------------------------------------------------------------
    # Ortak yardımcılar
    # ----------------------------------------------------------------

    def _evaluate_cv(self, ctx: _RunContext, strategy: dict, preprocessor) -> dict:
        """Evaluation Agent'ın CV aracı (modül düzeyinde evaluate_strategy — testlerde patch'lenebilir)."""
        return evaluate_strategy(
            ctx.X_train, ctx.y_train, preprocessor, ctx.task_type,
            n_splits=ctx.cfg.n_cv_splits,
            random_seed=ctx.cfg.random_seed,
            remove_outlier_rows=strategy.get("outlier_handling") == "remove",
            numeric_cols=ctx.numeric_cols,
        )

    @staticmethod
    def _attempt_payload(record: AttemptRecord, cv_result: Optional[dict]) -> dict:
        detail = (cv_result or {}).get("cv_scores_detail") or {}
        return {
            "attempt_number": record.attempt_number,
            "strategy": {k: v for k, v in record.strategy.items() if not k.startswith("_")},
            "status": record.status,
            "primary_metric": record.primary_metric,
            "cv_primary_score": record.cv_primary_score,
            "cv_secondary_score": record.cv_secondary_score,
            "fold_scores": detail.get("fold_scores"),
            "fold_std": detail.get("std"),
            "n_splits": detail.get("n_splits"),
            "accuracy": detail.get("accuracy"),
            "r2": detail.get("r2"),
            "duration_seconds": round(record.duration_seconds, 3) if record.duration_seconds else None,
            "decision_source": record.decision_source,
            "rationale": record.rationale,
            "feedback": record.feedback,
            "error": record.error_message,
        }

    def _annotate_attempt(self, ctx: _RunContext, record: AttemptRecord, cv_result: Optional[dict]) -> None:
        """evaluation_attempts satırına karar kaynağı, gerekçe ve geri bildirimi ekler."""
        try:
            metrics = None
            if cv_result:
                metrics = {
                    "cv_scores_detail": cv_result.get("cv_scores_detail"),
                    "duration_seconds": cv_result.get("duration_seconds"),
                }
            if record.llm_usage:
                metrics = {**(metrics or {}), "llm": record.llm_usage}
            ctx.conn.execute(
                """
                UPDATE evaluation_attempts
                SET decision_source = ?, rationale = ?, feedback_json = ?, metrics_json = ?
                WHERE analysis_run_id = ? AND attempt_number = ?
                """,
                (
                    record.decision_source, record.rationale,
                    json.dumps(record.feedback, ensure_ascii=False, default=str) if record.feedback else None,
                    json.dumps(metrics, default=str) if metrics else None,
                    ctx.run_id, record.attempt_number,
                ),
            )
            ctx.conn.commit()
        except Exception as exc:  # pragma: no cover
            logger.warning("Deneme açıklaması kaydedilemedi: %s", exc)

    def _save_rejected_attempt(self, ctx: _RunContext, record: AttemptRecord, llm_calls: int) -> None:
        """
        Reddedilen denemeyi evaluation_attempts'e status='invalid' ile yazar (#11).

        strategy_id NOT NULL + FK olduğundan strateji önce kataloğa eklenmelidir.
        Şema CHECK kısıtına uymayan veya alanı eksik stratejiler kataloğa
        yazılamaz; başka bir değere çevirmek yanlış kayıt üretir. Bu durumda
        deneme yalnızca sonuç nesnesinde ve olay günlüğünde kalır.
        """
        required = ("imputation_numeric", "imputation_categorical", "scaling_method", "encoding_method")
        try:
            if any(not isinstance(record.strategy.get(k), str) for k in required):
                raise ValueError("zorunlu strateji alanı eksik")
            strategy_id = upsert_strategy(ctx.conn, record.strategy)
            save_evaluation_attempt(
                ctx.conn, ctx.run_id, strategy_id,
                {
                    "attempt_number":      record.attempt_number,
                    "model_type":          "logistic_regression" if ctx.task_type == "classification"
                                           else "ridge_regression",
                    "primary_metric_name": record.primary_metric,
                    "cv_primary_score":    None,
                    "duration_seconds":    record.duration_seconds,
                    "llm_call_count":      llm_calls,
                    "status":              "invalid",
                    "error_message":       record.error_message,
                },
            )
            record.strategy_id = strategy_id
            self._annotate_attempt(ctx, record, None)
            update_analysis_run(ctx.conn, ctx.run_id, "running", attempt_count=record.attempt_number)
        except Exception as exc:
            ctx.conn.rollback()
            logger.warning("Reddedilen deneme #%d kaydedilemedi: %s", record.attempt_number, exc)

    def _usage_snapshot(self) -> tuple[int, int]:
        """(önbellek isabeti, kullanım kaydı sayısı) — deneme başına farkı almak için."""
        return (
            int(getattr(self.llm, "session_cache_hits", 0) or 0),
            len(getattr(self.llm, "session_usage", None) or []),
        )

    def _usage_since(self, before: tuple[int, int], provider_calls: int) -> Optional[dict]:
        """Tek denemenin LLM maliyeti; gerçek sağlayıcı yoksa None."""
        if not getattr(self.llm, "is_real_provider", False):
            return None
        calls = list(getattr(self.llm, "session_usage", None) or [])[before[1]:]
        return {
            "provider_calls": provider_calls,
            "cache_hits":     int(getattr(self.llm, "session_cache_hits", 0) or 0) - before[0],
            "fallback_used":  bool(getattr(self.llm, "last_call_used_fallback", False)),
            **_sum_tokens(calls),
        }

    def _token_totals(self) -> Optional[dict]:
        if not getattr(self.llm, "is_real_provider", False):
            return None
        return _sum_tokens(list(getattr(self.llm, "session_usage", None) or []))

    def _record_memory_experience(
        self, ctx: _RunContext, record: AttemptRecord, llm_calls: int, status: Optional[str] = None,
    ) -> None:
        if ctx.prepared is None:
            return
        exp_id = record_experience(
            ctx.conn,
            dataset_id=ctx.dataset_id,
            dataset_hash=ctx.dataset_hash,
            run_id=ctx.run_id,
            user_id=ctx.user_id,
            experiment_mode=ctx.cfg.experiment_mode,
            task_type=ctx.task_type,
            fingerprint=ctx.fingerprint,
            characteristics=characteristics_from_profile(ctx.prepared.extended_profile),
            strategy=record.strategy,
            decision_source=record.decision_source,
            primary_metric=record.primary_metric,
            cv_primary_score=record.cv_primary_score,
            cv_secondary_score=record.cv_secondary_score,
            attempt_number=record.attempt_number,
            status=status or record.status,
            failure_reason=record.error_message,
            n_cv_splits=record.n_cv_splits,
            random_seed=ctx.cfg.random_seed,
            llm_calls=llm_calls,
            duration_seconds=record.duration_seconds,
        )
        if exp_id:
            ctx.emit("memory", "experience_saved",
                     f"Deneyim #{exp_id} belleğe yazıldı (deneme #{record.attempt_number}, durum={status or record.status}).",
                     {"experience_id": exp_id, "attempt_number": record.attempt_number,
                      "status": status or record.status, "cv_primary_score": record.cv_primary_score})

    # ----------------------------------------------------------------
    # Adım 4 — Geri bildirim döngüsü (Mod C/D)
    # ----------------------------------------------------------------

    def _run_feedback_loop(self, ctx: _RunContext) -> None:
        attempts:              list[AttemptRecord] = []
        tried_signatures:      set[str]            = set()   # ham imzalar (LLM'e iletilir)
        tried_effective:       set[str]            = set()   # veri setindeki etkiye göre imzalar
        best_score:            Optional[float]     = None
        best_strategy:         Optional[dict]      = None
        best_strategy_id:      Optional[int]       = None
        best_primary_metric:   Optional[str]       = None
        best_attempt:          Optional[AttemptRecord] = None
        consecutive_fails:     int                 = 0   # istisna/geçersiz hatalar
        consecutive_no_improve: int                = 0   # FR-07: iyileşmeyen başarılı denemeler
        termination_reason:    str                 = "max_attempts_reached"
        last_feedback:         Optional[dict]      = None

        mem_iter = iter(ctx.memory_strategies)


        for attempt_num in range(1, ctx.cfg.max_attempts + 1):
            if self._deadline_exceeded(ctx):
                logger.info("Zaman sınırına ulaşıldı (attempt %d).", attempt_num)
                termination_reason = "time_limit_reached"
                break

            pre_provider_calls     = self.llm.session_provider_calls
            pre_usage              = self._usage_snapshot()
            strategy, source, rationale, mem_meta = self._select_strategy(
                ctx, mem_iter, tried_signatures, attempt_num, attempts, last_feedback,
            )
            attempt_provider_delta = self.llm.session_provider_calls - pre_provider_calls
            attempt_usage          = self._usage_since(pre_usage, attempt_provider_delta)

            if strategy is None:
                if self.llm.budget_exhausted:
                    logger.info("LLM çağrı bütçesi tükendi (attempt %d).", attempt_num)
                    termination_reason = "llm_call_limit_reached"
                else:
                    logger.info("LLM strateji önerisi tükendi (attempt %d).", attempt_num)
                    termination_reason = "strategies_exhausted"
                ctx.emit("orchestrator", "strategy_unavailable",
                         "Yeni strateji üretilemedi: "
                         + ("LLM çağrı bütçesi tükendi." if termination_reason == "llm_call_limit_reached"
                            else "geçerli/yeni öneri yok (sağlayıcı hatası, geçersiz çıktı veya aday tükendi)."),
                         {"attempt_number": attempt_num,
                          "provider_error": getattr(self.llm, "last_call_error_reason", None),
                          "provider_calls_this_attempt": attempt_provider_delta})
                break

            clean_strategy = {k: v for k, v in strategy.items() if not k.startswith("_")}
            ctx.emit("analysis", "strategy_generated",
                     f"Deneme #{attempt_num} stratejisi önerildi (kaynak: {source}).",
                     {"attempt_number": attempt_num, "strategy": clean_strategy,
                      "decision_source": source, "rationale": rationale, "memory": mem_meta,
                      "provider_calls": attempt_provider_delta, "llm_usage": attempt_usage})

            sig = compute_strategy_signature(clean_strategy)
            eff_sig = (self.analysis_agent.effective_signature(clean_strategy, ctx.prepared)
                       if ctx.prepared is not None else sig)
            if sig in tried_signatures or eff_sig in tried_effective:
                tried_signatures.add(sig)
                ctx.emit("orchestrator", "strategy_rejected",
                         f"Deneme #{attempt_num}: strateji daha önce denenmiş (veya bu veri setinde etkisi aynı); tekrar edilmez.",
                         {"attempt_number": attempt_num, "reason": "duplicate", "strategy": clean_strategy})
                continue
            tried_signatures.add(sig)
            tried_effective.add(eff_sig)

            if ctx.prepared is not None:
                valid, reason = self.analysis_agent.check_strategy(clean_strategy, ctx.prepared)
            else:
                valid, reason = validate_strategy(clean_strategy), "İzin listesi dışı parametre değeri."
            if not valid:
                record = AttemptRecord(
                    attempt_number     = attempt_num,
                    strategy           = clean_strategy,
                    strategy_id        = 0,
                    cv_primary_score   = None,
                    cv_secondary_score = None,
                    primary_metric     = "macro_f1" if ctx.task_type == "classification" else "rmse",
                    duration_seconds   = 0.0,
                    status             = "invalid",
                    error_message      = reason if reason != "OK" else "Geçersiz strateji parametreleri.",
                    decision_source    = source,
                    rationale          = rationale,
                    llm_usage          = attempt_usage,
                )
                attempts.append(record)
                self._save_rejected_attempt(ctx, record, attempt_provider_delta)
                ctx.emit("orchestrator", "strategy_rejected",
                         f"Deneme #{attempt_num} reddedildi: {record.error_message}",
                         {"attempt_number": attempt_num, "reason": record.error_message,
                          "strategy": clean_strategy})
                if ctx.prepared is not None and validate_like(clean_strategy):
                    self._record_memory_experience(ctx, record, attempt_provider_delta, status="rejected")
                consecutive_fails += 1
                if consecutive_fails >= ctx.cfg.max_consecutive_failures:
                    termination_reason = "consecutive_failures"
                    break
                continue

            strategy_id = upsert_strategy(ctx.conn, clean_strategy)

            t_attempt = time.time()
            cv_result: Optional[dict] = None
            try:
                preprocessor = build_preprocessor_from_strategy(
                    clean_strategy, ctx.numeric_cols, ctx.cat_cols, task_type=ctx.task_type or None
                )
                ctx.emit("analysis", "preprocessing_started",
                         f"Deneme #{attempt_num}: ön işleme hattı oluşturuldu (kat içinde fit edilir).",
                         {"attempt_number": attempt_num, "pipeline": _describe_pipeline(clean_strategy)})
                ctx.emit("evaluation", "evaluation_started",
                         f"Evaluation Agent: deneme #{attempt_num} çapraz doğrulama ile değerlendiriliyor.",
                         {"attempt_number": attempt_num})
                cv_result = self._evaluate_cv(ctx, clean_strategy, preprocessor)
                cv_score = cv_result["cv_primary_score"]
                duration = cv_result["duration_seconds"]
                pmetric  = cv_result["primary_metric_name"]

                feedback = self.evaluation_agent.assess(
                    task_type=ctx.task_type, attempt_number=attempt_num, strategy=clean_strategy,
                    cv_result=cv_result, previous_best_score=best_score,
                    previous_best_strategy=best_strategy, status="success",
                )
                record = AttemptRecord(
                    attempt_number     = attempt_num,
                    strategy           = clean_strategy,
                    strategy_id        = strategy_id,
                    cv_primary_score   = cv_score,
                    cv_secondary_score = cv_result.get("cv_secondary_score"),
                    primary_metric     = pmetric,
                    duration_seconds   = duration,
                    status             = "success",
                    decision_source    = source,
                    rationale          = rationale,
                    feedback           = feedback,
                    n_cv_splits        = (cv_result.get("cv_scores_detail") or {}).get("n_splits"),
                    llm_usage          = attempt_usage,
                )
                consecutive_fails = 0
                stop_now = False

                # FR-07: Başarılı değerlendirme — iyileşme kontrolü
                if best_score is None or is_better(cv_score, best_score, ctx.task_type):
                    best_score           = cv_score
                    best_strategy        = clean_strategy
                    best_strategy_id     = strategy_id
                    best_primary_metric  = pmetric
                    best_attempt         = record
                    consecutive_no_improve = 0
                else:
                    # Eşit veya daha kötü skor → iyileşme sayılmaz
                    consecutive_no_improve += 1
                    if consecutive_no_improve >= ctx.cfg.max_consecutive_failures:
                        logger.info(
                            "%d ardışık iyileşmeyen deneme; erken durdurma (attempt %d).",
                            consecutive_no_improve, attempt_num,
                        )
                        termination_reason = "early_stopping"
                        stop_now = True

                safe_record_attempt(
                    ctx.conn, ctx.run_id, strategy_id, ctx.profile_hash, ctx.task_type,
                    {
                        "attempt_number":      attempt_num,
                        "model_type":          cv_result.get("model_type", "logistic_regression"),
                        "primary_metric_name": pmetric,
                        "cv_primary_score":    cv_score,
                        "cv_secondary_score":  cv_result.get("cv_secondary_score"),
                        "cv_scores_detail":    cv_result.get("cv_scores_detail"),
                        "duration_seconds":    duration,
                        "llm_call_count":      attempt_provider_delta,
                        "status":              "success",
                    },
                    dataset_id=ctx.dataset_id,
                )
                self._annotate_attempt(ctx, record, cv_result)
                attempts.append(record)
                update_analysis_run(ctx.conn, ctx.run_id, "running", attempt_count=attempt_num)
                ctx.emit("evaluation", "evaluation_completed",
                         f"Deneme #{attempt_num}: CV {pmetric}={cv_score:.4f} "
                         + ("(yeni en iyi)." if feedback.get("improved") else "(iyileşme yok)."),
                         self._attempt_payload(record, cv_result))
                self._record_memory_experience(ctx, record, attempt_provider_delta)
                if mem_meta:
                    ctx.memory_usage.append({
                        "attempt_number": attempt_num, **mem_meta,
                        "cv_primary_score": cv_score, "improved": feedback.get("improved"),
                    })
                last_feedback = feedback
                if stop_now:
                    break

            except Exception as exc:
                duration = time.time() - t_attempt
                logger.warning("Değerlendirme hatası (attempt %d): %s", attempt_num, exc, exc_info=True)
                message = _user_error_message(exc, ATTEMPT_ERROR_MESSAGE)
                pmetric = "macro_f1" if ctx.task_type == "classification" else "rmse"
                mtype   = "logistic_regression" if ctx.task_type == "classification" else "ridge_regression"
                feedback = self.evaluation_agent.assess(
                    task_type=ctx.task_type, attempt_number=attempt_num, strategy=clean_strategy,
                    cv_result=None, previous_best_score=best_score,
                    previous_best_strategy=best_strategy, status="failed", error=message,
                )
                record = AttemptRecord(
                    attempt_number     = attempt_num,
                    strategy           = clean_strategy,
                    strategy_id        = strategy_id,
                    cv_primary_score   = None,
                    cv_secondary_score = None,
                    primary_metric     = pmetric,
                    duration_seconds   = duration,
                    status             = "failed",
                    error_message      = message,
                    decision_source    = source,
                    rationale          = rationale,
                    feedback           = feedback,
                    llm_usage          = attempt_usage,
                )
                consecutive_fails += 1
                # Çalışma hatası iyileşme sayacını sıfırlamaz
                safe_record_attempt(
                    ctx.conn, ctx.run_id, strategy_id, ctx.profile_hash, ctx.task_type,
                    {
                        "attempt_number":      attempt_num,
                        "model_type":          mtype,
                        "primary_metric_name": pmetric,
                        "cv_primary_score":    None,
                        "duration_seconds":    duration,
                        "llm_call_count":      attempt_provider_delta,
                        "status":              "failed",
                        "error_message":       message,
                    },
                    dataset_id=ctx.dataset_id,
                )
                self._annotate_attempt(ctx, record, None)
                attempts.append(record)
                update_analysis_run(ctx.conn, ctx.run_id, "running", attempt_count=attempt_num)
                ctx.emit("evaluation", "evaluation_failed",
                         f"Deneme #{attempt_num} değerlendirme hatası: {message}",
                         {"attempt_number": attempt_num, "error": message, "strategy": clean_strategy})
                self._record_memory_experience(ctx, record, attempt_provider_delta)
                last_feedback = feedback
                if consecutive_fails >= ctx.cfg.max_consecutive_failures:
                    termination_reason = "consecutive_failures"
                    break

            if attempt_num < ctx.cfg.max_attempts and last_feedback is not None:
                ctx.emit("evaluation", "self_correction_requested",
                         "Öz-düzeltme: " + str(last_feedback.get("recommendation", "")),
                         {"attempt_number": attempt_num, "feedback": last_feedback})

        ctx.attempts            = attempts
        ctx.best_score          = best_score
        ctx.best_strategy       = best_strategy
        ctx.best_strategy_id    = best_strategy_id
        ctx.best_primary_metric = best_primary_metric
        ctx.best_attempt        = best_attempt
        ctx.termination_reason  = termination_reason
        ctx.provider_call_count = self.llm.session_provider_calls

        if ctx.retrieval_id and ctx.memory_usage:
            update_retrieval_usage(ctx.conn, ctx.retrieval_id, {"attempts": ctx.memory_usage})


    def _select_strategy(
        self,
        ctx:              _RunContext,
        mem_iter:         Any,
        tried_signatures: set[str],
        attempt_num:      int,
        attempts:         Optional[list] = None,
        last_feedback:    Optional[dict] = None,
    ) -> tuple[Optional[dict], str, Optional[str], Optional[dict]]:
        """
        Sıradaki stratejiyi seçer.

        Returns: (strategy, decision_source, rationale, memory_meta)
        """
        for mem_row in mem_iter:
            meta = dict(mem_row.get("_memory") or {})
            strategy = {
                "imputation_numeric":     mem_row["imputation_numeric"],
                "imputation_categorical": mem_row["imputation_categorical"],
                "scaling_method":         mem_row["scaling_method"],
                "encoding_method":        mem_row["encoding_method"],
                "outlier_handling":       mem_row.get("outlier_handling", "none"),
                "feature_selection":      mem_row.get("feature_selection", "none"),
            }
            if compute_strategy_signature(strategy) in tried_signatures:
                continue
            source = "memory_adapted" if meta.get("adapted") else "memory_reuse"
            rationale = meta.get("reason") or "Deneyim belleğinden geri çağrıldı."
            if meta.get("adapted"):
                rationale += " Uyarlama: " + ", ".join(meta.get("changes", []))
            return strategy, source, rationale, meta

        ctx.llm_call_count += 1
        feedback_payload = None
        if ctx.prepared is not None:
            feedback_payload = {
                "profile": ctx.prepared.llm_summary,
                "history": self.evaluation_agent.history_for_llm(attempts or []),
                "evaluation_feedback": (last_feedback or {}).get("recommendation"),
                "constraints": self.analysis_agent.feasibility_constraints(ctx.prepared),
            }
            if ctx.memory_summary and ctx.memory_summary.get("avoid_count"):
                rows = ctx.conn.execute(
                    "SELECT result_json FROM memory_retrievals WHERE id = ?", (ctx.retrieval_id,)
                ).fetchone()
                if rows:
                    feedback_payload["avoid"] = json.loads(rows["result_json"]).get("avoid_strategies", [])[:5]
        strategy = self._call_llm(ctx, tried_signatures, attempt_num, feedback_payload)
        return strategy, self._llm_source_label(), getattr(self.llm, "last_rationale", None), None

    def _call_llm(self, ctx: _RunContext, tried: set[str], attempt_num: int, feedback: Optional[dict]):
        fn = self.llm.suggest_strategy
        try:
            params = inspect.signature(fn).parameters
            accepts_feedback = "feedback" in params or any(
                p.kind == inspect.Parameter.VAR_KEYWORD for p in params.values()
            )
        except (TypeError, ValueError):
            accepts_feedback = False
        if accepts_feedback and feedback is not None:
            return fn(ctx.profile_summary, ctx.task_type, tried, attempt_num, feedback=feedback)
        return fn(ctx.profile_summary, ctx.task_type, tried, attempt_num)

    def _llm_source_label(self) -> str:
        if isinstance(self.llm, RuleBasedStrategyClient):
            return DECISION_SOURCE_RULE_BASED
        if isinstance(self.llm, StubLLMClient):
            return "deterministic_candidates"
        # Deneme bazında: yalnızca bu öneri fallback'ten geldiyse böyle etiketlenir.
        if getattr(self.llm, "last_call_used_fallback", False):
            return "llm_fallback_rule_based"
        if getattr(self.llm, "is_real_provider", False):
            return "llm"
        return "custom_client"

    # ----------------------------------------------------------------
    # Adım 5 — Nihai test değerlendirmesi
    # ----------------------------------------------------------------

    def _evaluate_final(self, ctx: _RunContext) -> None:
        if ctx.best_strategy is None:
            return
        ctx.emit("evaluation", "final_evaluation_started",
                 "Seçilen strateji held-out %20 test kümesinde BİR KEZ değerlendiriliyor "
                 "(sonuç seçime ve belleğe geri beslenmez).", {"strategy": ctx.best_strategy})
        try:
            preprocessor = build_preprocessor_from_strategy(
                ctx.best_strategy, ctx.numeric_cols, ctx.cat_cols, task_type=ctx.task_type or None
            )
            ctx.final_scores = evaluate_on_test(
                ctx.X_train, ctx.y_train, ctx.X_test, ctx.y_test,
                preprocessor, ctx.task_type,
                random_seed=ctx.cfg.random_seed,
                remove_outlier_rows=ctx.best_strategy.get("outlier_handling") == "remove",
                numeric_cols=ctx.numeric_cols,
            )
            ctx.emit("evaluation", "final_evaluation_completed",
                     f"Held-out test: {ctx.final_scores['primary_metric_name']}="
                     f"{ctx.final_scores['final_test_primary_score']:.4f}.",
                     {"final_test": ctx.final_scores})
        except Exception as exc:
            logger.error("Test değerlendirme hatası: %s", exc, exc_info=True)
            ctx.emit("evaluation", "final_evaluation_failed",
                     f"Test değerlendirme hatası: {_user_error_message(exc, TEST_ERROR_MESSAGE)}", None)

    # ----------------------------------------------------------------
    # Adım 6 — Rapor kaydı ve dönüş
    # ----------------------------------------------------------------

    def _selection_rationale(self, ctx: _RunContext) -> Optional[str]:
        best = ctx.best_attempt
        if best is None:
            return None
        text = (
            f"En iyi geçerli CV sonucu deneme #{best.attempt_number} ile elde edildi "
            f"({best.primary_metric}={best.cv_primary_score:.4f}, kaynak={best.decision_source}). "
            f"Toplam {len(ctx.attempts)} deneme; seçim yalnızca eğitim bölümündeki CV skoruna göre yapıldı."
        )
        if best.rationale:
            text += f" Strateji gerekçesi: {best.rationale}"
        return text[:1000]

    def _save_and_return(self, ctx: _RunContext) -> AnalysisResult:
        total_duration     = time.time() - ctx.t_start
        termination_reason = ctx.termination_reason or "completed"
        rationale = self._selection_rationale(ctx)

        if ctx.cfg.experiment_mode in ("C", "D") and ctx.run_id is not None:
            baseline_score = next(
                (a.cv_primary_score for a in ctx.attempts
                 if a.status == "success"
                 and compute_strategy_signature(a.strategy) == compute_strategy_signature(_BASELINE_STRATEGY)),
                None,
            )
            finalize_run_experiences(
                ctx.conn, ctx.run_id,
                compute_strategy_signature(ctx.best_strategy) if ctx.best_strategy else None,
                baseline_score,
            )

        if ctx.best_strategy is not None:
            update_analysis_run(
                ctx.conn, ctx.run_id, "completed", attempt_count=len(ctx.attempts)
            )
            save_analysis_report(
                ctx.conn,
                run_id                 = ctx.run_id,
                best_strategy_id       = ctx.best_strategy_id,
                final_scores           = ctx.final_scores or {},
                cv_primary_score       = ctx.best_score,
                total_attempts         = len(ctx.attempts),
                total_duration_seconds = total_duration,
                total_llm_calls        = ctx.llm_call_count,
                total_provider_calls   = ctx.provider_call_count,
                termination_reason     = termination_reason,
                selection_rationale    = rationale,
            )
            result_status = "completed"
        else:
            update_analysis_run(
                ctx.conn, ctx.run_id, "failed",
                attempt_count=len(ctx.attempts),
                error_message="Geçerli strateji bulunamadı.",
            )
            result_status = "failed"
        cache_hits   = int(getattr(self.llm, "session_cache_hits", 0) or 0)
        token_totals = self._token_totals()
        if token_totals is not None and "llm" in ctx.protocol:
            ctx.protocol["llm"]["usage"] = {
                "provider_calls": ctx.provider_call_count, "cache_hits": cache_hits, **token_totals,
            }
        ctx.conn.execute(
            "UPDATE analysis_runs SET termination_reason = ?, protocol_json = ? WHERE id = ?",
            (termination_reason, json.dumps(ctx.protocol), ctx.run_id),
        )
        ctx.conn.commit()

        ctx.conn.close()
        return AnalysisResult(
            status              = result_status,
            task_type           = ctx.task_type,
            best_strategy       = ctx.best_strategy,
            best_cv_score       = ctx.best_score,
            primary_metric      = ctx.best_primary_metric,
            final_test_scores   = ctx.final_scores,
            attempts            = ctx.attempts,
            total_duration_secs = total_duration,
            run_id              = ctx.run_id,
            error_message       = None if result_status == "completed" else "Geçerli strateji bulunamadı.",
            total_llm_calls     = ctx.llm_call_count,
            provider_calls      = ctx.provider_call_count,
            termination_reason  = termination_reason,
            llm_fallback_used   = bool(
                getattr(self.llm, "fallback_activated", False)
            ),
            dataset_id          = ctx.dataset_id,
            memory              = ctx.memory_summary,
            selection_rationale = rationale,
            llm_cache_hits      = cache_hits,
            llm_token_usage     = token_totals,
        )

    # ----------------------------------------------------------------
    # Hata işleyici
    # ----------------------------------------------------------------

    def _handle_error(self, ctx: _RunContext, exc: Exception) -> AnalysisResult:
        logger.error("Orkestrasyon hatası: %s", exc, exc_info=True)
        message = _user_error_message(exc, RUN_ERROR_MESSAGE)
        ctx.emit("orchestrator", "analysis_failed", f"Analiz hatası: {message}", {"error": message})
        if ctx.run_id is not None:
            try:
                update_analysis_run(ctx.conn, ctx.run_id, "failed", error_message=message)
                ctx.conn.execute(
                    "UPDATE analysis_runs SET termination_reason = 'evaluation_failed' WHERE id = ?",
                    (ctx.run_id,),
                )
                ctx.conn.commit()
            except Exception:
                pass
        try:
            ctx.conn.close()
        except Exception:
            pass
        try:
            provider_calls = self.llm.session_provider_calls
        except Exception:
            provider_calls = ctx.provider_call_count
        return AnalysisResult(
            status              = "failed",
            task_type           = ctx.task_type,
            best_strategy       = None,
            best_cv_score       = None,
            primary_metric      = None,
            final_test_scores   = None,
            attempts            = [],
            total_duration_secs = time.time() - ctx.t_start,
            run_id              = ctx.run_id,
            error_message       = message,
            total_llm_calls     = ctx.llm_call_count,
            provider_calls      = provider_calls,
            termination_reason  = "evaluation_failed",
            llm_fallback_used   = bool(
                getattr(self.llm, "fallback_activated", False)
            ),
            dataset_id          = ctx.dataset_id,
        )


RUN_ERROR_MESSAGE     = "Analiz beklenmeyen bir hata nedeniyle tamamlanamadı; ayrıntılar sunucu günlüğüne yazıldı."
ATTEMPT_ERROR_MESSAGE = "Bu strateji veri setinde çalıştırılamadı; ayrıntılar sunucu günlüğüne yazıldı."
TEST_ERROR_MESSAGE    = "Nihai test hesaplanamadı; ayrıntılar sunucu günlüğüne yazıldı."


def _user_error_message(exc: Exception, fallback: str) -> str:
    """Yalnızca kullanıcıya yönelik yazılmış hata metinlerini iletir; diğerleri genel iletiyle değişir."""
    return str(exc) if isinstance(exc, (AnalysisError, DatasetLoadError)) else fallback


def validate_like(strategy: dict) -> bool:
    """Şema CHECK kısıtlarına uyan (DB'ye yazılabilir) strateji mi?"""
    return validate_strategy(strategy)


def _sum_tokens(calls: list[dict]) -> dict:
    """Token toplamları; sağlayıcının token bildirmediği çağrılar ayrıca sayılır."""
    reported = [c for c in calls if c.get("prompt_tokens") is not None or c.get("completion_tokens") is not None]
    return {
        "prompt_tokens":            sum(c.get("prompt_tokens") or 0 for c in reported),
        "completion_tokens":        sum(c.get("completion_tokens") or 0 for c in reported),
        "calls_with_token_usage":   len(reported),
        "calls_without_token_usage": len(calls) - len(reported),
    }


def _describe_pipeline(strategy: dict) -> list[str]:
    steps = [
        f"sayısal: {strategy.get('imputation_numeric')} imputation",
    ]
    if strategy.get("outlier_handling") == "clip":
        steps.append("sayısal: IQR kırpma (1.5×IQR)")
    if strategy.get("outlier_handling") == "remove":
        steps.append("eğitim katı: aşırı aykırı satır çıkarma (3×IQR)")
    if strategy.get("scaling_method") != "none":
        steps.append(f"sayısal: {strategy.get('scaling_method')} ölçekleme")
    steps.append(f"kategorik: {strategy.get('imputation_categorical')} imputation + one-hot")
    if strategy.get("feature_selection") != "none":
        steps.append(f"özellik seçimi: {strategy.get('feature_selection')}")
    return steps
