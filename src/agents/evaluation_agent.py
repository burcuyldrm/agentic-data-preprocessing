"""
Evaluation & Self-Correction Agent.

Mevcut deterministik değerlendirme araçları (evaluate_strategy,
evaluate_on_test) etrafında ajan soyutlaması:

  - Stratejiyi eğitim bölümünde K-katlı CV ile değerlendirir
    (kat içi öğrenilen ön işleme → veri sızıntısı yok).
  - Sonucu önceki denemelerle karşılaştırır, sorunları belirler ve
    bir sonraki strateji önerisi için YAPILANDIRILMIŞ geri bildirim üretir.
  - En iyi geçerli stratejiyi izler.
  - Held-out test kümesini yalnızca nihai aşamada, bir kez kullanır;
    test metrikleri strateji seçimine, öz-düzeltmeye veya belleğe
    geri beslenmez.

İyileşme garanti edilmez ve simüle edilmez: daha kötü bir deneme
olduğu gibi kaydedilir ve en iyi strateji korunur.
"""

from __future__ import annotations

from typing import Optional

from src.evaluation.metrics import evaluate_on_test, evaluate_strategy

_STRATEGY_FIELDS = (
    "imputation_numeric", "imputation_categorical", "scaling_method",
    "encoding_method", "outlier_handling", "feature_selection",
)

TERMINATION_LABELS = {
    "max_attempts_reached":   "Maksimum deneme sayısına ulaşıldı",
    "early_stopping":         "Ardışık iki denemede iyileşme yok (erken durdurma)",
    "llm_call_limit_reached": "LLM çağrı bütçesi tükendi",
    "time_limit_reached":     "İş akışı süre sınırı aşıldı",
    "strategies_exhausted":   "Geçerli alternatif strateji kalmadı",
    "consecutive_failures":   "Ardışık değerlendirme/strateji hataları",
    "evaluation_failed":      "Değerlendirme hatası",
    "completed":              "Başarıyla tamamlandı",
    "single_attempt_protocol": "Tek deneme protokolü (Mod A/B)",
    "no_suitable_dataset":    "Uygun veri seti bulunamadı",
    "research_failed":        "Araştırma ajanı başarısız oldu",
}


def is_better(new_score: float, best_score: float, task_type: str) -> bool:
    if task_type == "classification":
        return new_score > best_score
    return new_score < best_score


class EvaluationAgent:
    name = "evaluation"

    def evaluate(self, prepared, preprocessor, strategy: dict, n_splits: int, random_seed: int) -> dict:
        return evaluate_strategy(
            prepared.X_train, prepared.y_train, preprocessor, prepared.task_type,
            n_splits=n_splits,
            random_seed=random_seed,
            remove_outlier_rows=strategy.get("outlier_handling") == "remove",
            numeric_cols=prepared.numeric_cols,
        )

    def final_test(self, prepared, preprocessor, strategy: dict, random_seed: int) -> dict:
        return evaluate_on_test(
            prepared.X_train, prepared.y_train, prepared.X_test, prepared.y_test,
            preprocessor, prepared.task_type,
            random_seed=random_seed,
            remove_outlier_rows=strategy.get("outlier_handling") == "remove",
            numeric_cols=prepared.numeric_cols,
        )

    @staticmethod
    def changed_parameters(strategy: dict, reference: Optional[dict]) -> dict:
        if not reference:
            return {}
        return {
            f: {"from": reference.get(f), "to": strategy.get(f)}
            for f in _STRATEGY_FIELDS
            if reference.get(f) != strategy.get(f)
        }

    def assess(
        self,
        *,
        task_type: str,
        attempt_number: int,
        strategy: dict,
        cv_result: Optional[dict],
        previous_best_score: Optional[float],
        previous_best_strategy: Optional[dict],
        status: str,
        error: Optional[str] = None,
    ) -> dict:
        """
        Deneme sonucunu yapılandırılmış geri bildirime dönüştürür.

        Dönüş:
          improved, delta, observations[], changed_parameters{},
          recommendation (metin), metric, cv_score, fold_std
        """
        metric = "macro_f1" if task_type == "classification" else "rmse"
        feedback: dict = {
            "attempt_number": attempt_number,
            "status": status,
            "metric": metric,
            "higher_is_better": task_type == "classification",
            "improved": False,
            "delta_vs_best": None,
            "observations": [],
            "changed_parameters": self.changed_parameters(strategy, previous_best_strategy),
        }
        if status != "success" or not cv_result:
            feedback["observations"].append(f"Deneme başarısız: {error or 'bilinmeyen hata'}")
            feedback["recommendation"] = "Farklı bir parametre kombinasyonu deneyin; başarısız stratejiyi tekrarlamayın."
            return feedback

        score = cv_result["cv_primary_score"]
        detail = cv_result.get("cv_scores_detail") or {}
        std = detail.get("std")
        feedback["cv_score"] = score
        feedback["cv_secondary"] = cv_result.get("cv_secondary_score")
        feedback["fold_std"] = std
        feedback["n_splits"] = detail.get("n_splits")

        if previous_best_score is None:
            feedback["improved"] = True
            feedback["observations"].append(f"İlk geçerli sonuç: {metric}={score:.4f}.")
        else:
            delta = score - previous_best_score
            feedback["delta_vs_best"] = round(delta, 6)
            better = is_better(score, previous_best_score, task_type)
            feedback["improved"] = better
            if better:
                feedback["observations"].append(
                    f"İyileşme: {metric} {previous_best_score:.4f} → {score:.4f} (Δ={delta:+.4f})."
                )
            else:
                feedback["observations"].append(
                    f"İyileşme yok: {metric} {score:.4f}, en iyi {previous_best_score:.4f} (Δ={delta:+.4f})."
                )

        if std is not None and score and abs(score) > 0 and std / abs(score) > 0.10:
            feedback["observations"].append(
                f"Katlar arası varyans yüksek (std={std:.4f}); sonuç kararsız olabilir."
            )
        if task_type == "classification":
            acc = detail.get("accuracy")
            bal = cv_result.get("cv_secondary_score")
            if acc is not None and bal is not None and acc - bal > 0.10:
                feedback["observations"].append(
                    f"Doğruluk ({acc:.3f}) dengeli doğruluktan ({bal:.3f}) belirgin yüksek: "
                    "azınlık sınıf(lar)ı zayıf tahmin ediliyor."
                )
        if detail.get("outlier_rows_removed_per_fold"):
            feedback["observations"].append(
                f"Eğitim katlarından çıkarılan aşırı aykırı satırlar: {detail['outlier_rows_removed_per_fold']}."
            )

        if feedback["improved"]:
            feedback["recommendation"] = (
                "Bu stratejinin güçlü yönlerini koruyup tek bir parametreyi (ör. ölçekleme "
                "veya aykırı değer işleme) değiştirerek iyileştirmeyi deneyin."
            )
        else:
            changed = ", ".join(feedback["changed_parameters"]) or "parametre değişikliği"
            feedback["recommendation"] = (
                f"Son değişiklik ({changed}) yardımcı olmadı; en iyi stratejiye dönüp "
                "farklı bir boyutu (imputation, feature_selection) değiştirin."
            )
        return feedback

    @staticmethod
    def history_for_llm(attempts: list) -> list[dict]:
        """LLM'e gönderilecek kısa deneme geçmişi (yalnızca CV — test YOK)."""
        out = []
        for a in attempts:
            out.append({
                "attempt": a.attempt_number,
                "strategy": {f: a.strategy.get(f) for f in _STRATEGY_FIELDS},
                "status": a.status,
                # Anlamlı basamağa göre yuvarlanır: küçük ölçekli RMSE farkları kaybolmamalı.
                "cv_primary_score": float(f"{a.cv_primary_score:.10g}") if a.cv_primary_score is not None else None,
                "metric": a.primary_metric,
                "error": a.error_message,
            })
        return out
