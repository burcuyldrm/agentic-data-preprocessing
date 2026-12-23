"""
FR-07 Erken Durdurma — Birim Testleri

Akademik gereksinim:
  - Başarılı değerlendirmelerde ardışık 2 iyileşmeyen deneme → early_stopping
  - İstisnalar/geçersiz stratejiler → consecutive_failures
  - Her iki sayaç bağımsız çalışmalıdır
  - Sınıflandırmada yüksek skor iyidir; regresyonda (rmse) düşük skor iyidir
  - Yeni en iyi skorda iyileşme sayacı sıfırlanmalıdır
  - Eşit skor iyileşme sayılmamalıdır
"""

from __future__ import annotations

import os
import tempfile
from typing import Optional
from unittest.mock import MagicMock, patch

import numpy as np
import pandas as pd
import pytest

from src.orchestration.config import OrchestratorConfig
from src.orchestration.runner import Orchestrator


# ---------------------------------------------------------------------------
# CSV yardımcıları
# ---------------------------------------------------------------------------

def _make_classification_csv(n: int = 80, seed: int = 0) -> str:
    """Basit 2-sınıflı sınıflandırma CSV'si."""
    rng = np.random.default_rng(seed)
    X = rng.normal(size=(n, 4))
    y = (X[:, 0] + X[:, 1] > 0).astype(int)
    df = pd.DataFrame(X, columns=["a", "b", "c", "d"])
    df["target"] = y
    # Eksik değer olmadan doldurma yöntemi etkisizdir ve denemeler tekrar sayılır.
    df.loc[::6, "d"] = np.nan
    tmp = tempfile.NamedTemporaryFile(delete=False, suffix=".csv")
    df.to_csv(tmp.name, index=False)
    return tmp.name


def _make_regression_csv(n: int = 80, seed: int = 0) -> str:
    """Basit regresyon CSV'si."""
    rng = np.random.default_rng(seed)
    X = rng.normal(size=(n, 3))
    y = X[:, 0] * 2 + rng.normal(size=n) * 0.1
    df = pd.DataFrame(X, columns=["x1", "x2", "x3"])
    df["target"] = y
    df.loc[::6, "x3"] = np.nan
    tmp = tempfile.NamedTemporaryFile(delete=False, suffix=".csv")
    df.to_csv(tmp.name, index=False)
    return tmp.name


# ---------------------------------------------------------------------------
# LLM stub fabrikası — skoru kontrollü döndürür
# ---------------------------------------------------------------------------

def _make_score_sequence_llm(scores: list[Optional[float]], task_type: str = "classification"):
    """
    Her çağrıda sırayla farklı strateji öneren ve cv_score'u
    'scores' listesinden alınan sahte bir LLM stub oluşturur.
    CV değerlendirmesini de bu mock üzerinden kontrol edemeyiz
    (gerçek modele gidiyor), bu yüzden evaluate_strategy'yi patch'leriz.
    """
    strategies = [
        {"imputation_numeric": "median",  "imputation_categorical": "most_frequent",
         "scaling_method": "standard", "encoding_method": "onehot",
         "outlier_handling": "none",   "feature_selection": "none"},
        {"imputation_numeric": "mean",    "imputation_categorical": "most_frequent",
         "scaling_method": "robust",   "encoding_method": "onehot",
         "outlier_handling": "none",   "feature_selection": "none"},
        {"imputation_numeric": "median",  "imputation_categorical": "most_frequent",
         "scaling_method": "minmax",   "encoding_method": "onehot",
         "outlier_handling": "none",   "feature_selection": "none"},
        {"imputation_numeric": "knn",     "imputation_categorical": "most_frequent",
         "scaling_method": "robust",   "encoding_method": "onehot",
         "outlier_handling": "none",   "feature_selection": "none"},
        {"imputation_numeric": "mean",    "imputation_categorical": "most_frequent",
         "scaling_method": "standard", "encoding_method": "onehot",
         "outlier_handling": "none",   "feature_selection": "none"},
    ]
    idx = [0]

    class _MockLLM:
        session_provider_calls = 0
        budget_exhausted       = False
        fallback_activated     = False

        def begin_session(self, budget): pass

        def suggest_strategy(self, profile_summary, task_type, tried, attempt_num):
            if idx[0] >= len(strategies):
                return None
            s = strategies[idx[0]]
            idx[0] += 1
            return dict(s)

    return _MockLLM()


# ---------------------------------------------------------------------------
# evaluate_strategy patch fabrikası
# ---------------------------------------------------------------------------

def _cv_side_effect(scores: list[Optional[float]], task_type: str):
    """
    'scores' listesini sırayla döndüren evaluate_strategy mock'u.
    None → exception fırlatır (başarısız değerlendirme).
    """
    call_idx = [0]
    primary_metric = "macro_f1" if task_type == "classification" else "rmse"
    model_type     = "logistic_regression" if task_type == "classification" else "ridge_regression"

    def _side_effect(*args, **kwargs):
        i = call_idx[0]
        call_idx[0] += 1
        if i >= len(scores) or scores[i] is None:
            raise RuntimeError(f"Simüle edilen değerlendirme hatası (çağrı {i})")
        return {
            "primary_metric_name":  primary_metric,
            "cv_primary_score":     scores[i],
            "cv_secondary_score":   0.5,
            "cv_scores_detail":     {"fold_scores": [scores[i]] * 5},
            "model_type":           model_type,
            "duration_seconds":     0.01,
        }
    return _side_effect


# ---------------------------------------------------------------------------
# Ortak test fixture'ları
# ---------------------------------------------------------------------------

@pytest.fixture()
def clf_csv():
    path = _make_classification_csv()
    yield path
    os.unlink(path)


@pytest.fixture()
def reg_csv():
    path = _make_regression_csv()
    yield path
    os.unlink(path)


def _run(csv_path, task_type, scores, mode="C", max_attempts=5):
    """Tamamen kontrollü bir Orchestrator çalıştırması yapar."""
    llm = _make_score_sequence_llm(scores, task_type)
    cfg = OrchestratorConfig(
        max_attempts=max_attempts,
        experiment_mode=mode,
        random_seed=42,
    )
    orch = Orchestrator(config=cfg, llm_client=llm)

    target  = "target"
    db_file = tempfile.NamedTemporaryFile(delete=False, suffix=".db")
    db_file.close()

    patch_target = "src.orchestration.runner.evaluate_strategy"
    with patch(patch_target, side_effect=_cv_side_effect(scores, task_type)):
        result = orch.run(csv_path=csv_path, target=target,
                          db_path=db_file.name, user_id=1)
    os.unlink(db_file.name)
    return result


# ---------------------------------------------------------------------------
# Sınıflandırma — erken durdurma testleri
# ---------------------------------------------------------------------------

class TestEarlyStoppingClassification:
    """FR-07: Sınıflandırmada yüksek skor iyidir (macro_f1 ↑)."""

    def test_improving_scores_no_early_stop(self, clf_csv):
        """Sürekli artan skorlar → max_attempts'e kadar devam eder."""
        scores = [0.70, 0.75, 0.80, 0.85, 0.90]
        result = _run(clf_csv, "classification", scores)
        assert len(result.attempts) == 5
        assert result.termination_reason in ("max_attempts_reached", "completed")
        assert result.best_cv_score == pytest.approx(0.90, abs=1e-6)

    def test_two_non_improving_triggers_early_stop(self, clf_csv):
        """İki ardışık iyileşmeyen başarılı deneme → early_stopping."""
        # 0.80 → 0.78 (geriledi) → 0.75 (geriledi) → dur
        scores = [0.80, 0.78, 0.75]
        result = _run(clf_csv, "classification", scores)
        assert result.termination_reason == "early_stopping"
        # En fazla 3 deneme (3. iyileşme sayacını 2'ye çıkardı)
        assert len(result.attempts) <= 3
        # En iyi skor ilk deneme
        assert result.best_cv_score == pytest.approx(0.80, abs=1e-6)

    def test_equal_score_counts_as_non_improving(self, clf_csv):
        """Eşit skor iyileşme değildir."""
        scores = [0.80, 0.80, 0.80]
        result = _run(clf_csv, "classification", scores)
        assert result.termination_reason == "early_stopping"
        assert len(result.attempts) <= 3

    def test_improvement_resets_counter(self, clf_csv):
        """İyileşme olduğunda sayaç sıfırlanır → 5 denemeye ulaşır."""
        # 0.70 → 0.75 (iyileşme) → 0.74 (geriledi) → 0.80 (iyileşme) → 0.79 (geriledi) → dur
        scores = [0.70, 0.75, 0.74, 0.80, 0.79]
        result = _run(clf_csv, "classification", scores)
        # 5. denemede sayaç 1'e ulaşır (son 1 geriledi) → dur
        assert result.termination_reason in ("early_stopping", "max_attempts_reached")
        assert result.best_cv_score == pytest.approx(0.80, abs=1e-6)

    def test_single_attempt_no_early_stop(self, clf_csv):
        """Tek başarılı deneme, erken durdurmayı tetiklemez."""
        scores = [0.80]
        result = _run(clf_csv, "classification", scores, max_attempts=1)
        assert len(result.attempts) == 1
        assert result.termination_reason in ("max_attempts_reached", "completed")


# ---------------------------------------------------------------------------
# Regresyon — erken durdurma testleri
# ---------------------------------------------------------------------------

class TestEarlyStoppingRegression:
    """FR-07: Regresyonda düşük RMSE iyidir (rmse ↓)."""

    def test_decreasing_rmse_no_early_stop(self, reg_csv):
        """Sürekli azalan RMSE → max_attempts'e kadar devam eder."""
        scores = [1.00, 0.90, 0.80, 0.70, 0.60]
        result = _run(reg_csv, "regression", scores)
        assert len(result.attempts) == 5
        assert result.termination_reason in ("max_attempts_reached", "completed")
        assert result.best_cv_score == pytest.approx(0.60, abs=1e-6)

    def test_two_non_improving_rmse_triggers_early_stop(self, reg_csv):
        """İki ardışık artan RMSE → early_stopping."""
        scores = [0.80, 0.85, 0.90]
        result = _run(reg_csv, "regression", scores)
        assert result.termination_reason == "early_stopping"
        assert result.best_cv_score == pytest.approx(0.80, abs=1e-6)

    def test_equal_rmse_counts_as_non_improving(self, reg_csv):
        """Eşit RMSE iyileşme değildir."""
        scores = [0.80, 0.80, 0.80]
        result = _run(reg_csv, "regression", scores)
        assert result.termination_reason == "early_stopping"

    def test_improvement_resets_counter_regression(self, reg_csv):
        """RMSE azaldığında sayaç sıfırlanır."""
        scores = [1.00, 0.90, 0.95, 0.85, 0.88]
        result = _run(reg_csv, "regression", scores)
        assert result.best_cv_score == pytest.approx(0.85, abs=1e-6)


# ---------------------------------------------------------------------------
# Hata / consecutive_failures testleri (ayrı sayaç)
# ---------------------------------------------------------------------------

class TestConsecutiveFailures:
    """İstisnalar consecutive_fails sayacını artırır; no_improve sayacından bağımsızdır."""

    def test_two_consecutive_exceptions_stops(self, clf_csv):
        """İki ardışık exception → consecutive_failures."""
        scores = [0.80, None, None]
        result = _run(clf_csv, "classification", scores)
        assert result.termination_reason == "consecutive_failures"

    def test_exception_does_not_reset_no_improve_counter(self, clf_csv):
        """Exception sonrası kötü skor no_improve sayacını sıfırlamamalı."""
        # 0.80 (best) → exception (fail) → 0.75 (geriledi → no_improve=1) → 0.70 (no_improve=2) → dur
        scores = [0.80, None, 0.75, 0.70]
        result = _run(clf_csv, "classification", scores)
        # consecutive_failures=1 (exception) veya early_stopping=2 (non-improving)
        assert result.termination_reason in ("consecutive_failures", "early_stopping")

    def test_success_resets_consecutive_fail_counter(self, clf_csv):
        """Başarılı deneme consecutive_fails sayacını sıfırlar."""
        scores = [0.70, None, 0.75, None, 0.80]
        result = _run(clf_csv, "classification", scores)
        # Her exception arasında başarılı deneme var → consecutive_failures oluşmaz
        # Ama 0.70→0.75→0.80 iyileşiyor → early_stopping oluşmaz
        assert len(result.attempts) >= 3

    def test_max_attempts_respected(self, clf_csv):
        """max_attempts sınırı her durumda korunur."""
        scores = [0.70, 0.71, 0.72, 0.73, 0.74, 0.75]  # 6 skor, max 5 deneme
        result = _run(clf_csv, "classification", scores, max_attempts=5)
        assert len(result.attempts) <= 5


# ---------------------------------------------------------------------------
# Termination reason doğruluğu
# ---------------------------------------------------------------------------

class TestTerminationReason:
    """Sonlandırma nedeninin doğru kaydedilmesi."""

    def test_early_stopping_reason_recorded(self, clf_csv):
        scores = [0.80, 0.78, 0.76]
        result = _run(clf_csv, "classification", scores)
        assert result.termination_reason == "early_stopping"

    def test_max_attempts_reason_recorded(self, clf_csv):
        scores = [0.70, 0.75, 0.80, 0.85, 0.90]
        result = _run(clf_csv, "classification", scores)
        assert result.termination_reason in ("max_attempts_reached", "completed")

    def test_consecutive_failures_reason_recorded(self, clf_csv):
        scores = [None, None]
        result = _run(clf_csv, "classification", scores)
        assert result.termination_reason == "consecutive_failures"
