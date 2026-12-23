"""
Analysis & Preprocessing Agent.

Deterministik ve test edilmiş araçların (load_dataset, split_dataset,
generate_data_profile, detect_column_types, build_extended_profile,
build_preprocessor_from_strategy) etrafında ajan soyutlaması.

Sorumluluklar:
  1. Veri setinin erişilebilirliğini ve bütünlüğünü (SHA-256) doğrulamak.
  2. Hedef değişkeni ve görev türünü doğrulamak / belirlemek.
  3. Eğitim bölümü üzerinde yapılandırılmış profil üretmek (sızıntı yok).
  4. Ön işleme gereksinimlerini ve modelden çıkarılacak geçersiz
     sütunları (sabit, kimlik, tamamen boş, yüksek kardinalite, tarih)
     deterministik kurallarla belirlemek.
  5. Strateji önerilerini izin listesine ve veri setine özgü
     uygulanabilirlik kısıtlarına göre doğrulamak / uyarlamak.

LLM bu ajanda ham veriye erişmez; LLM'e yalnızca summarize_for_llm()
çıktısı ve deneme geçmişi gönderilir. LLM tarafından üretilen kod
ÇALIŞTIRILMAZ — yalnızca izin listesindeki parametre değerleri kullanılır.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from typing import Any, Optional

import pandas as pd

from src.core.hashing import compute_strategy_signature
from src.datasets.split import split_dataset
from src.evaluation.metrics import SELECTKBEST_MAX_K, validate_strategy
from src.profiling.detector import detect_column_types
from src.profiling.extended import build_extended_profile, summarize_for_llm
from src.profiling.profiler import generate_data_profile
from src.task_detection import detect_task_type

logger = logging.getLogger(__name__)

KNN_MAX_TRAIN_ROWS = 20_000
MAX_CLASSIFICATION_CLASSES = 50


class AnalysisError(ValueError):
    """Analiz ajanının veri/hedef doğrulama hatası (kullanıcıya gösterilir)."""


@dataclass
class PreparedData:
    task_type: str
    target: str
    X_train: pd.DataFrame
    X_test: pd.DataFrame
    y_train: pd.Series
    y_test: pd.Series
    numeric_cols: list[str]
    categorical_cols: list[str]
    dropped_columns: dict[str, str]
    legacy_profile: dict
    extended_profile: dict
    llm_summary: dict
    rows_dropped_missing_target: int = 0
    classes_dropped: dict = field(default_factory=dict)
    task_type_source: str = "detected"
    notes: list[str] = field(default_factory=list)


def _has_missing(prepared: PreparedData, columns: list[str]) -> bool:
    """Eğitim bölümünde bu sütunlarda eksik değer var mı?"""
    return bool(columns) and bool(prepared.X_train[columns].isna().to_numpy().any())


def _encoded_feature_count(prepared: PreparedData) -> int:
    """One-hot sonrası özellik sayısının üst sınırı (eksikler ayrı kategori olabilir)."""
    categorical = prepared.X_train[prepared.categorical_cols]
    return len(prepared.numeric_cols) + int(
        sum(categorical[c].nunique() + int(categorical[c].isna().any()) for c in categorical.columns)
    )


class AnalysisAgent:
    """Deterministik araçlar üzerinde Analysis & Preprocessing Agent."""

    name = "analysis"

    # ------------------------------------------------------------------
    # Hedef ve görev türü
    # ------------------------------------------------------------------

    def resolve_task_type(
        self, df: pd.DataFrame, target: str, requested: Optional[str]
    ) -> tuple[str, str]:
        """
        İstenen görev türünü hedef değişkenle uyumluluğuna göre doğrular.

        Returns: (task_type, source) — source: 'requested' | 'detected'.
        Raises: AnalysisError uyumsuzlukta.
        """
        if target not in df.columns:
            raise AnalysisError(
                f"Hedef sütun '{target}' veri setinde yok. "
                f"Mevcut sütunlar: {', '.join(map(str, list(df.columns)[:15]))}"
            )
        y = df[target].dropna()
        if y.empty:
            raise AnalysisError(f"Hedef sütun '{target}' tamamen boş.")

        try:
            detected = detect_task_type(df, target)
        except ValueError as exc:  # modülün kendi doğrulama mesajları
            raise AnalysisError(str(exc)) from exc
        if requested in (None, "", "auto"):
            return detected, "detected"
        if requested not in ("classification", "regression"):
            raise AnalysisError(f"Geçersiz görev türü: {requested!r}")

        if requested == "regression" and not pd.api.types.is_numeric_dtype(y):
            raise AnalysisError(
                f"Regresyon istendi ancak '{target}' sayısal değil ({y.dtype})."
            )
        if requested == "classification":
            n_classes = int(y.nunique())
            if n_classes < 2:
                raise AnalysisError(f"'{target}' tek bir sınıf içeriyor; sınıflandırma yapılamaz.")
            if n_classes > MAX_CLASSIFICATION_CLASSES:
                raise AnalysisError(
                    f"Sınıflandırma istendi ancak '{target}' {n_classes} benzersiz değer içeriyor "
                    f"(üst sınır {MAX_CLASSIFICATION_CLASSES}); hedef sürekli görünüyor."
                )
        return requested, "requested"

    # ------------------------------------------------------------------
    # Hazırlık: bölme + profil + sütun filtreleme
    # ------------------------------------------------------------------

    def prepare(
        self,
        df: pd.DataFrame,
        target: str,
        requested_task_type: Optional[str] = None,
        random_seed: int = 42,
    ) -> PreparedData:
        task_type, source = self.resolve_task_type(df, target, requested_task_type)
        notes: list[str] = []

        # Hedefi eksik satırlar modellenemez — açıkça raporlanır.
        missing_target = int(df[target].isna().sum())
        if missing_target:
            df = df[df[target].notna()].copy()
            notes.append(f"Hedefi eksik {missing_target} satır çıkarıldı.")

        classes_dropped: dict = {}
        if task_type == "classification":
            counts = df[target].value_counts()
            rare = counts[counts < 2]
            if len(rare):
                classes_dropped = {str(k): int(v) for k, v in rare.items()}
                df = df[~df[target].isin(rare.index)].copy()
                notes.append(
                    f"2'den az örneği olan {len(rare)} sınıf tabakalı bölme için çıkarıldı."
                )
            if df[target].nunique() < 2:
                raise AnalysisError("Geçerli en az iki sınıf kalmadı.")

        try:
            X_train, X_test, y_train, y_test = split_dataset(
                df, target, task_type=task_type, random_state=random_seed,
            )
        except ValueError as exc:
            logger.warning("Eğitim/test bölmesi yapılamadı: %s", exc)
            raise AnalysisError(
                "Veri seti eğitim/test olarak bölünemedi: satır veya sınıf başına örnek sayısı yetersiz."
            ) from exc

        df_train = X_train.copy()
        df_train[target] = y_train.values

        legacy_profile = generate_data_profile(df_train, target)
        extended = build_extended_profile(df_train, target, task_type, scope="train_split")

        dropped: dict[str, str] = {}
        for col in extended.get("all_missing_columns", []):
            dropped.setdefault(col, "tamamen boş")
        for col in extended.get("constant_columns", []):
            dropped.setdefault(col, "sabit")
        for col in extended.get("identifier_columns", []):
            dropped.setdefault(col, "kimlik benzeri")
        for col in extended.get("feature_types", {}).get("datetime", []):
            dropped.setdefault(col, "tarih/saat")
        for col in extended.get("high_cardinality_columns", []):
            dropped.setdefault(col, "yüksek kardinalite")

        X_train = X_train.drop(columns=list(dropped))
        X_test = X_test.drop(columns=list(dropped))

        check = X_train.copy()
        check[target] = y_train.values
        col_types = detect_column_types(check, target)
        numeric_cols = col_types["numeric"]
        categorical_cols = col_types["categorical"]
        if not numeric_cols and not categorical_cols:
            raise AnalysisError(
                "Geçersiz sütunlar çıkarıldıktan sonra modellenebilir özellik kalmadı."
            )

        # Bool sütunlar one-hot için string'e dönüştürülür (SimpleImputer uyumu).
        for frame in (X_train, X_test):
            for col in categorical_cols:
                if pd.api.types.is_bool_dtype(frame[col]):
                    frame[col] = frame[col].astype(str)

        return PreparedData(
            task_type=task_type,
            target=target,
            X_train=X_train,
            X_test=X_test,
            y_train=y_train,
            y_test=y_test,
            numeric_cols=numeric_cols,
            categorical_cols=categorical_cols,
            dropped_columns=dropped,
            legacy_profile=legacy_profile,
            extended_profile=extended,
            llm_summary=summarize_for_llm(extended, list(dropped)),
            rows_dropped_missing_target=missing_target,
            classes_dropped=classes_dropped,
            task_type_source=source,
            notes=notes,
        )

    # ------------------------------------------------------------------
    # Strateji doğrulama / uyarlama
    # ------------------------------------------------------------------

    def feasibility_constraints(self, prepared: PreparedData) -> list[str]:
        """LLM'e iletilen, veri setine özgü uygulanabilirlik kısıtları."""
        constraints: list[str] = []
        if len(prepared.X_train) > KNN_MAX_TRAIN_ROWS:
            constraints.append(
                f"imputation_numeric='knn' is NOT allowed (training rows {len(prepared.X_train)} > {KNN_MAX_TRAIN_ROWS})."
            )
        if not prepared.numeric_cols:
            constraints.append("There are no numeric features: numeric imputation/scaling/outlier options have no effect.")
        if not prepared.categorical_cols:
            constraints.append("There are no categorical features: imputation_categorical has no effect.")
        if prepared.numeric_cols and not _has_missing(prepared, prepared.numeric_cols):
            constraints.append("There are no missing values in numeric features: imputation_numeric has no effect.")
        if prepared.categorical_cols and not _has_missing(prepared, prepared.categorical_cols):
            constraints.append("There are no missing values in categorical features: imputation_categorical has no effect.")
        constraints.append("outlier_handling='remove' drops extreme rows from TRAINING folds only.")
        return constraints

    def check_strategy(self, strategy: Optional[dict], prepared: PreparedData) -> tuple[bool, str]:
        """İzin listesi + veri setine özgü kısıtlarla stratejiyi doğrular."""
        if not strategy:
            return False, "Strateji boş."
        if not validate_strategy(strategy):
            return False, "İzin listesi dışı parametre değeri."
        if strategy.get("imputation_numeric") == "knn" and len(prepared.X_train) > KNN_MAX_TRAIN_ROWS:
            return False, (
                f"KNN imputation {len(prepared.X_train)} eğitim satırı için çok maliyetli "
                f"(sınır {KNN_MAX_TRAIN_ROWS})."
            )
        return True, "OK"

    def adapt_strategy(self, strategy: dict, prepared: PreparedData) -> tuple[dict, list[str]]:
        """Bellekten gelen stratejiyi mevcut veri setine uyarlar (gerekirse)."""
        adapted = dict(strategy)
        changes: list[str] = []
        if adapted.get("imputation_numeric") == "knn" and len(prepared.X_train) > KNN_MAX_TRAIN_ROWS:
            adapted["imputation_numeric"] = "median"
            changes.append("knn → median (büyük veri seti)")
        if adapted.get("outlier_handling") not in ("none", "clip", "remove"):
            adapted["outlier_handling"] = "none"
            changes.append("geçersiz aykırı değer yöntemi → none")
        return adapted, changes

    def effective_signature(self, strategy: dict, prepared: PreparedData) -> str:
        """
        Stratejinin bu veri setindeki ETKİSİNE göre imza.

        Örn. sayısal sütun yoksa sayısal parametreler etkisizdir; bu durumda
        yalnızca etkisiz alanları farklı olan iki strateji aynı sayılır ve
        tekrar denenmez (sahte çeşitlilik önlenir).

        Yalnızca eğitim bölümünden kesin olarak bilinen etkisizlikler sayılır:
          - eksik değer yoksa ilgili doldurma yöntemi;
          - kodlanmış özellik sayısı k'yi aşmıyorsa selectkbest;
          - kategorik sütun yokken standart ölçekleme sonrası variance_threshold
            (her sütunun varyansı 1'dir).
        """
        if not validate_strategy(strategy):
            # Geçersiz değer etkisiz sayılıp maskelenmez; geçerlilik denetimi reddetmelidir.
            return compute_strategy_signature(strategy)
        eff = dict(strategy)
        if not prepared.numeric_cols:
            eff.update({"imputation_numeric": "median", "scaling_method": "none", "outlier_handling": "none"})
        if not prepared.categorical_cols:
            eff["imputation_categorical"] = "most_frequent"
        if not _has_missing(prepared, prepared.numeric_cols):
            eff["imputation_numeric"] = "median"
        if not _has_missing(prepared, prepared.categorical_cols):
            eff["imputation_categorical"] = "most_frequent"
        selection = eff.get("feature_selection")
        if (selection == "selectkbest" and _encoded_feature_count(prepared) <= SELECTKBEST_MAX_K) or (
            selection == "variance_threshold"
            and not prepared.categorical_cols
            and eff.get("scaling_method") == "standard"
        ):
            eff["feature_selection"] = "none"
        return compute_strategy_signature(eff)

    def describe_preparation(self, prepared: PreparedData) -> dict[str, Any]:
        """Olay yükü ve rapor için kısa hazırlık özeti."""
        return {
            "task_type": prepared.task_type,
            "task_type_source": prepared.task_type_source,
            "target": prepared.target,
            "train_rows": int(len(prepared.X_train)),
            "test_rows": int(len(prepared.X_test)),
            "numeric_features": len(prepared.numeric_cols),
            "categorical_features": len(prepared.categorical_cols),
            "dropped_columns": prepared.dropped_columns,
            "rows_dropped_missing_target": prepared.rows_dropped_missing_target,
            "classes_dropped": prepared.classes_dropped,
            "notes": prepared.notes,
        }
