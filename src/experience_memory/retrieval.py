"""
Deneyim Belleği — benzerlik tabanlı kayıt ve geri çağırma (FR-08 genişletmesi).

Bu modül, yalnızca kesin profile_hash eşleşmesine dayanan eski sorgunun
(query_similar_strategies) yanına açıklanabilir bir benzerlik ölçüsü ekler.

Tasarım ilkeleri:
  - Deterministik: aynı girdiler → aynı benzerlik skoru ve sıralama.
  - Açıklanabilir: her tanımlayıcının skora katkısı ayrıca raporlanır.
  - Sızıntı önleme: mevcut veri seti (dataset_id) ve aynı içerik hash'ine
    sahip kayıtlar dışlanır; test kümesi metrikleri bellekte saklanmaz
    ve sıralamada kullanılmaz.
  - Uyumluluk: farklı görev türü veya değerlendirme protokolü sürümü
    olan deneyimler dışlanır.
  - Paylaşım politikası: deneyimler kullanıcılar arasında paylaşılan bir
    bilgi tabanıdır; yalnızca toplu profil tanımlayıcıları, strateji
    parametreleri ve CV metrikleri saklanır — ham veri, satır veya
    sütun değerleri SAKLANMAZ.
"""

from __future__ import annotations

import json
import logging
import math
import sqlite3
from dataclasses import asdict, dataclass, field
from typing import Optional

from src.core.hashing import compute_strategy_signature
from src.core.utils import utc_now
from src.datasets.access import ACCESS_JOIN_SQL, VISIBLE_NAME_SQL

logger = logging.getLogger(__name__)

# Değerlendirme protokolü sürümü — uyumsuz protokoller karşılaştırılmaz.
# v2: %20 tabakalı hold-out + eğitim üzerinde K-katlı CV (K≤5, küçük sınıflarda uyarlanır),
#     kat-içi öğrenilen ön işleme, LogisticRegression / Ridge referans modelleri.
PROTOCOL_VERSION = "holdout20-cv5-baseline-v2"

DEFAULT_THRESHOLD = 0.80
DEFAULT_TOP_K     = 3

# Tanımlayıcı ağırlıkları (toplam 1.0) ve ölçek (fark bu değere ulaşınca katkı 0 olur).
_DESCRIPTORS: dict[str, tuple[float, float, str]] = {
    # ad:                 (ağırlık, ölçek, açıklama)
    "log_rows":            (0.15, 2.0,  "satır sayısı (log10)"),
    "log_features":        (0.15, 1.5,  "özellik sayısı (log10)"),
    "numeric_ratio":       (0.20, 1.0,  "sayısal özellik oranı"),
    "missing_ratio":       (0.15, 0.3,  "eksik değer oranı"),
    "imbalance_ratio":     (0.10, 1.0,  "sınıf dengesi (azınlık/çoğunluk)"),
    "outlier_ratio":       (0.10, 0.15, "ortalama IQR aykırı oranı"),
    "skewness":            (0.10, 3.0,  "ortalama |çarpıklık|"),
    "high_card_ratio":     (0.05, 0.5,  "yüksek kardinaliteli/çıkarılan sütun oranı"),
}


def compute_fingerprint(profile: dict, dropped_columns: Optional[list] = None) -> dict:
    """Genişletilmiş profilden normalize, kararlı tanımlayıcı vektörü üretir."""
    kinds = profile.get("feature_types", {})
    n_feat = max(int(profile.get("feature_count") or 0), 1)
    numeric = len(kinds.get("numeric", []))
    target = profile.get("target", {})
    imbalance = target.get("imbalance_ratio")
    outlier = profile.get("outlier_summary", {})
    return {
        "log_rows":        round(math.log10(max(int(profile.get("rows") or 1), 1)), 6),
        "log_features":    round(math.log10(n_feat), 6),
        "numeric_ratio":   round(numeric / n_feat, 6),
        "missing_ratio":   round(float(profile.get("missing", {}).get("total_missing_ratio") or 0.0), 6),
        "imbalance_ratio": round(float(imbalance), 6) if imbalance is not None else 1.0,
        "outlier_ratio":   round(float(outlier.get("mean_outlier_ratio") or 0.0), 6),
        "skewness":        round(min(float(outlier.get("mean_abs_skewness") or 0.0), 10.0), 6),
        "high_card_ratio": round(len(dropped_columns or []) / n_feat, 6),
    }


def characteristics_from_profile(profile: dict) -> dict:
    """Bellek ekranında gösterilecek okunabilir veri özellikleri."""
    kinds = profile.get("feature_types", {})
    target = profile.get("target", {})
    return {
        "rows": profile.get("rows"),
        "features": profile.get("feature_count"),
        "numeric_features": len(kinds.get("numeric", [])),
        "categorical_features": len(kinds.get("categorical", [])) + len(kinds.get("boolean", [])),
        "missing_ratio": profile.get("missing", {}).get("total_missing_ratio"),
        "class_count": target.get("class_count"),
        "imbalance_ratio": target.get("imbalance_ratio"),
        "skewed_columns": len(profile.get("skewed_columns", [])),
        "outlier_columns": len(profile.get("outlier_columns", [])),
    }


def similarity(a: dict, b: dict) -> tuple[float, dict]:
    """
    Ağırlıklı, sınırlı mutlak-fark benzerliği.

    Her tanımlayıcı için katkı = ağırlık × max(0, 1 − |a−b| / ölçek).
    Sonuç [0, 1] aralığındadır; katkılar açıklama olarak döner.
    """
    total = 0.0
    contributions: dict[str, dict] = {}
    for name, (weight, scale, label) in _DESCRIPTORS.items():
        va, vb = a.get(name), b.get(name)
        if va is None or vb is None:
            part = 0.0
            diff = None
        else:
            diff = abs(float(va) - float(vb))
            part = weight * max(0.0, 1.0 - diff / scale)
        total += part
        contributions[name] = {
            "label": label,
            "weight": weight,
            "current": va,
            "past": vb,
            "difference": round(diff, 6) if diff is not None else None,
            "contribution": round(part, 6),
        }
    return round(total, 6), contributions


# ---------------------------------------------------------------------------
# Kayıt
# ---------------------------------------------------------------------------

def record_experience(
    conn: sqlite3.Connection,
    *,
    dataset_id: int,
    dataset_hash: str,
    run_id: int,
    user_id: Optional[int],
    experiment_mode: str,
    task_type: str,
    fingerprint: dict,
    characteristics: dict,
    strategy: dict,
    decision_source: Optional[str],
    primary_metric: str,
    cv_primary_score: Optional[float],
    cv_secondary_score: Optional[float],
    attempt_number: int,
    status: str,
    failure_reason: Optional[str],
    n_cv_splits: Optional[int],
    random_seed: int,
    llm_calls: int,
    duration_seconds: Optional[float],
) -> Optional[int]:
    """Tek deneme deneyimini kaydeder; hata ana akışı durdurmaz."""
    try:
        cur = conn.execute(
            """
            INSERT INTO memory_experiences (
                dataset_id, dataset_hash, analysis_run_id, user_id, experiment_mode,
                task_type, profile_fingerprint, characteristics, strategy_json,
                strategy_signature, decision_source, primary_metric,
                cv_primary_score, cv_secondary_score, attempt_number, status,
                failure_reason, protocol_version, n_cv_splits, random_seed,
                llm_calls, duration_seconds, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                dataset_id, dataset_hash, run_id, user_id, experiment_mode,
                task_type, json.dumps(fingerprint, sort_keys=True),
                json.dumps(characteristics, sort_keys=True),
                json.dumps(_canonical_strategy(strategy), sort_keys=True),
                compute_strategy_signature(strategy), decision_source, primary_metric,
                cv_primary_score, cv_secondary_score, attempt_number, status,
                failure_reason, PROTOCOL_VERSION, n_cv_splits, random_seed,
                llm_calls, duration_seconds, utc_now(),
            ),
        )
        conn.commit()
        return cur.lastrowid
    except Exception as exc:  # pragma: no cover - savunmacı
        logger.error("Deneyim kaydı başarısız (run_id=%s): %s", run_id, exc, exc_info=True)
        return None


def finalize_run_experiences(
    conn: sqlite3.Connection,
    run_id: int,
    best_signature: Optional[str],
    baseline_cv_score: Optional[float],
) -> None:
    """Çalıştırma sonunda en iyi denemeyi işaretler ve referans skoru yazar."""
    try:
        if best_signature:
            conn.execute(
                "UPDATE memory_experiences SET is_best_in_run = "
                "CASE WHEN strategy_signature = ? THEN 1 ELSE 0 END "
                "WHERE analysis_run_id = ?",
                (best_signature, run_id),
            )
        if baseline_cv_score is not None:
            conn.execute(
                "UPDATE memory_experiences SET baseline_cv_score = ? WHERE analysis_run_id = ?",
                (baseline_cv_score, run_id),
            )
        conn.commit()
    except Exception as exc:  # pragma: no cover
        logger.error("Deneyim sonlandırma başarısız (run_id=%s): %s", run_id, exc)


def _canonical_strategy(strategy: dict) -> dict:
    return {
        "imputation_numeric":     strategy.get("imputation_numeric", "median"),
        "imputation_categorical": strategy.get("imputation_categorical", "most_frequent"),
        "scaling_method":         strategy.get("scaling_method", "standard"),
        "encoding_method":        strategy.get("encoding_method", "onehot"),
        "outlier_handling":       strategy.get("outlier_handling", "none"),
        "feature_selection":      strategy.get("feature_selection", "none"),
    }


# ---------------------------------------------------------------------------
# Geri çağırma
# ---------------------------------------------------------------------------

@dataclass
class RetrievedExperience:
    experience_id: int
    source_run_id: int
    source_dataset_id: int
    source_dataset_name: Optional[str]
    similarity: float
    contributions: dict
    strategy: dict
    strategy_signature: str
    primary_metric: str
    cv_primary_score: Optional[float]
    run_rank: int
    improvement_vs_first: Optional[float]
    reason: str


@dataclass
class RetrievalResult:
    hit: bool
    threshold: float
    top_k: int
    considered_runs: int
    excluded: dict = field(default_factory=dict)
    experiences: list[RetrievedExperience] = field(default_factory=list)
    avoid_signatures: list[str] = field(default_factory=list)
    avoid_strategies: list[dict] = field(default_factory=list)
    nearest_below_threshold: Optional[dict] = None
    protocol_version: str = PROTOCOL_VERSION

    def to_dict(self) -> dict:
        data = asdict(self)
        return data


def retrieve_similar_experiences(
    conn: sqlite3.Connection,
    fingerprint: dict,
    task_type: str,
    *,
    exclude_dataset_id: Optional[int],
    exclude_dataset_hash: Optional[str],
    user_id: Optional[int] = None,
    threshold: float = DEFAULT_THRESHOLD,
    top_k: int = DEFAULT_TOP_K,
) -> RetrievalResult:
    """
    Mevcut veri setine benzer geçmiş çalıştırmaların en iyi stratejilerini döndürür.

    Adımlar:
      1. Uyumlu adayları seç: aynı görev türü + aynı protokol sürümü.
      2. Aynı dataset_id ve aynı içerik hash'ine sahip kayıtları dışla.
      3. Her geçmiş çalıştırma için parmak izi benzerliğini hesapla.
      4. Eşik üstündeki çalıştırmaların çalıştırma-içi en iyi (CV) stratejisini al.
      5. Benzerliğe göre sırala; aynı imzayı tekrarlama; ilk top_k'yı döndür.
      6. Benzer veri setlerinde başarısız olan stratejileri kaçınma listesine ekle.
    """
    rows = conn.execute(
        f"""
        SELECT me.*, {VISIBLE_NAME_SQL} AS dataset_name
        FROM memory_experiences me
        LEFT JOIN datasets d ON d.id = me.dataset_id
        {ACCESS_JOIN_SQL}
        WHERE me.task_type = ? AND me.protocol_version = ?
        ORDER BY me.analysis_run_id, me.attempt_number
        """,
        (user_id, task_type, PROTOCOL_VERSION),
    ).fetchall()

    excluded = {"same_dataset": 0, "same_content_hash": 0, "corrupted": 0}
    runs: dict[int, list[sqlite3.Row]] = {}
    for row in rows:
        if exclude_dataset_id is not None and row["dataset_id"] == exclude_dataset_id:
            excluded["same_dataset"] += 1
            continue
        if exclude_dataset_hash and row["dataset_hash"] == exclude_dataset_hash:
            excluded["same_content_hash"] += 1
            continue
        runs.setdefault(row["analysis_run_id"], []).append(row)

    higher_is_better = task_type == "classification"
    scored_runs: list[tuple[float, dict, list[sqlite3.Row]]] = []
    for run_rows in runs.values():
        try:
            fp = json.loads(run_rows[0]["profile_fingerprint"])
        except (TypeError, json.JSONDecodeError):
            excluded["corrupted"] += len(run_rows)
            continue
        sim, contributions = similarity(fingerprint, fp)
        scored_runs.append((sim, contributions, run_rows))

    scored_runs.sort(key=lambda item: (-item[0], item[2][0]["analysis_run_id"]))

    result = RetrievalResult(
        hit=False, threshold=threshold, top_k=top_k,
        considered_runs=len(scored_runs), excluded=excluded,
    )

    seen_signatures: set[str] = set()
    avoid: dict[str, dict] = {}
    for sim, contributions, run_rows in scored_runs:
        if sim < threshold:
            if result.nearest_below_threshold is None:
                result.nearest_below_threshold = {
                    "similarity": sim,
                    "source_run_id": run_rows[0]["analysis_run_id"],
                    "source_dataset_name": run_rows[0]["dataset_name"],
                }
            continue
        successes = [r for r in run_rows if r["status"] == "success" and r["cv_primary_score"] is not None]
        for r in run_rows:
            if r["status"] in ("failed", "invalid") and r["strategy_signature"] not in avoid:
                avoid[r["strategy_signature"]] = json.loads(r["strategy_json"])
        if not successes:
            continue
        ranked = sorted(
            successes,
            key=lambda r: (-(r["cv_primary_score"]) if higher_is_better else r["cv_primary_score"],
                           r["attempt_number"]),
        )
        first_score = min(successes, key=lambda r: r["attempt_number"])["cv_primary_score"]
        for rank, r in enumerate(ranked[:2], start=1):
            sig = r["strategy_signature"]
            if sig in seen_signatures:
                continue
            seen_signatures.add(sig)
            improvement = (
                r["cv_primary_score"] - first_score if higher_is_better
                else first_score - r["cv_primary_score"]
            )
            top_terms = sorted(contributions.items(), key=lambda kv: -kv[1]["contribution"])[:3]
            reason = (
                f"Benzerlik {sim:.3f} ≥ eşik {threshold:.2f}; en güçlü ortaklıklar: "
                + ", ".join(v["label"] for _, v in top_terms)
                + f". Kaynak çalıştırmada CV sıralaması #{rank}."
            )
            result.experiences.append(RetrievedExperience(
                experience_id=r["id"],
                source_run_id=r["analysis_run_id"],
                source_dataset_id=r["dataset_id"],
                source_dataset_name=r["dataset_name"],
                similarity=sim,
                contributions=contributions,
                strategy=json.loads(r["strategy_json"]),
                strategy_signature=sig,
                primary_metric=r["primary_metric"],
                cv_primary_score=r["cv_primary_score"],
                run_rank=rank,
                improvement_vs_first=round(improvement, 6) if improvement is not None else None,
                reason=reason,
            ))
            if len(result.experiences) >= top_k:
                break
        if len(result.experiences) >= top_k:
            break

    # Başarılı olarak geri çağrılan imzaları kaçınma listesinden çıkar.
    for sig in seen_signatures:
        avoid.pop(sig, None)
    result.avoid_signatures = list(avoid.keys())
    result.avoid_strategies = list(avoid.values())
    result.hit = bool(result.experiences)
    return result


def save_retrieval(
    conn: sqlite3.Connection,
    run_id: int,
    job_id: Optional[str],
    result: RetrievalResult,
    usage: Optional[dict] = None,
) -> Optional[int]:
    payload = result.to_dict()
    if usage:
        payload["usage"] = usage
    try:
        cur = conn.execute(
            """
            INSERT INTO memory_retrievals (analysis_run_id, job_id, hit, threshold,
                                           considered_count, result_json, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (run_id, job_id, int(result.hit), result.threshold, result.considered_runs,
             json.dumps(payload, ensure_ascii=False), utc_now()),
        )
        conn.commit()
        return cur.lastrowid
    except Exception as exc:  # pragma: no cover
        logger.error("Bellek geri çağırma kaydı başarısız: %s", exc)
        return None


def update_retrieval_usage(conn: sqlite3.Connection, retrieval_id: int, usage: dict) -> None:
    """Geri çağrılan stratejilerin nasıl kullanıldığını (yeniden kullanım/uyarlama) kaydeder."""
    row = conn.execute("SELECT result_json FROM memory_retrievals WHERE id = ?", (retrieval_id,)).fetchone()
    if row is None:
        return
    payload = json.loads(row["result_json"])
    payload["usage"] = usage
    conn.execute(
        "UPDATE memory_retrievals SET result_json = ? WHERE id = ?",
        (json.dumps(payload, ensure_ascii=False), retrieval_id),
    )
    conn.commit()
