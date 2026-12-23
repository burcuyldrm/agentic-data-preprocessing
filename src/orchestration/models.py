"""
Orkestrasyon veri transfer nesneleri.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Optional


@dataclass
class AttemptRecord:
    attempt_number:     int
    strategy:           dict
    strategy_id:        int
    cv_primary_score:   Optional[float]
    cv_secondary_score: Optional[float]
    primary_metric:     str
    duration_seconds:   float
    status:             str            # 'success' | 'failed' | 'invalid'
    error_message:      Optional[str] = None
    decision_source:    Optional[str] = None   # baseline | rule_based | memory | llm | deterministic_candidates ...
    rationale:          Optional[str] = None
    feedback:           Optional[dict] = None  # Evaluation Agent yapılandırılmış geri bildirimi
    n_cv_splits:        Optional[int] = None
    llm_usage:          Optional[dict] = None  # yalnızca gerçek sağlayıcı: çağrı, önbellek, fallback, token


@dataclass
class AnalysisResult:
    status:              str           # 'completed' | 'failed'
    task_type:           str
    best_strategy:       Optional[dict]
    best_cv_score:       Optional[float]
    primary_metric:      Optional[str]
    final_test_scores:   Optional[dict]
    attempts:            list[AttemptRecord] = field(default_factory=list)
    total_duration_secs: float = 0.0
    run_id:              Optional[int] = None
    error_message:       Optional[str] = None
    total_llm_calls:     int  = 0   # mantıksal suggest_strategy çağrısı
    provider_calls:      int  = 0   # gerçek sağlayıcı HTTP isteği sayısı (AI-03)
    termination_reason:  str  = ""  # döngü neden durdu (AI-03)
    llm_fallback_used:   bool = False
    dataset_id:          Optional[int] = None
    memory:              Optional[dict] = None  # Mod D geri çağırma özeti (hit/miss)
    selection_rationale: Optional[str] = None
    llm_cache_hits:      int  = 0   # önbellekten karşılanan istekler (provider_calls'a dahil DEĞİL)
    llm_token_usage:     Optional[dict] = None  # sağlayıcının bildirdiği token toplamları
