"""
FR-07 — Strateji değerlendirici.

Dışa açık fonksiyonlar:
  validate_strategy                — Strateji parametrelerini doğrular.
  build_preprocessor_from_strategy — ColumnTransformer oluşturur.
  evaluate_strategy                — 5 katlı CV ile skor hesaplar.
  evaluate_on_test                 — Nihai test değerlendirmesi (bir kez çağrılır).
"""

from __future__ import annotations

import time

import numpy as np
import pandas as pd
from sklearn.base import BaseEstimator, TransformerMixin, clone
from sklearn.compose import ColumnTransformer
from sklearn.feature_selection import (
    SelectKBest,
    VarianceThreshold,
    f_classif,
    f_regression,
)
from sklearn.impute import KNNImputer, SimpleImputer
from sklearn.linear_model import LogisticRegression, Ridge
from sklearn.metrics import (
    accuracy_score,
    balanced_accuracy_score,
    confusion_matrix,
    f1_score,
    mean_absolute_error,
    mean_squared_error,
    precision_score,
    r2_score,
    recall_score,
)
from sklearn.model_selection import KFold, StratifiedKFold
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import (
    MinMaxScaler,
    OneHotEncoder,
    RobustScaler,
    StandardScaler,
)

VALID_IMPUTATION_NUMERIC     = {"mean", "median", "knn"}
VALID_IMPUTATION_CATEGORICAL = {"most_frequent", "constant"}
VALID_SCALING_METHOD         = {"standard", "robust", "minmax", "none"}
VALID_ENCODING_METHOD        = {"onehot"}
VALID_OUTLIER_HANDLING       = {"clip", "remove", "none"}
VALID_FEATURE_SELECTION      = {"none", "variance_threshold", "selectkbest"}


SELECTKBEST_MAX_K = 20
OUTLIER_REMOVAL_IQR_FACTOR = 3.0
OUTLIER_REMOVAL_MAX_FRACTION = 0.25


class IQRClipper(BaseEstimator, TransformerMixin):
    """
    Sayısal sütunları eğitim katında öğrenilen IQR sınırlarına kırpar
    (winsorization). Sınırlar yalnızca fit() verisinden öğrenilir;
    doğrulama/test verisine sızıntı olmaz.
    """

    def __init__(self, factor: float = 1.5):
        self.factor = factor

    def fit(self, X, y=None):
        arr = np.asarray(X, dtype=float)
        q1 = np.nanpercentile(arr, 25, axis=0)
        q3 = np.nanpercentile(arr, 75, axis=0)
        iqr = q3 - q1
        self.lower_ = q1 - self.factor * iqr
        self.upper_ = q3 + self.factor * iqr
        return self

    def transform(self, X):
        arr = np.asarray(X, dtype=float)
        return np.clip(arr, self.lower_, self.upper_)


def outlier_row_mask(X: pd.DataFrame, numeric_cols: list[str]) -> np.ndarray:
    """
    'remove' stratejisi için: yalnızca EĞİTİM katında, aşırı aykırı
    (3×IQR dışı) satırları işaretler. Satırların %25'inden fazlası
    işaretlenirse hiçbir satır çıkarılmaz (veri kaybını sınırlamak için).
    Doğrulama ve test satırları ASLA çıkarılmaz.
    """
    keep = np.ones(len(X), dtype=bool)
    if not numeric_cols:
        return keep
    num = X[numeric_cols].apply(pd.to_numeric, errors="coerce")
    q1 = num.quantile(0.25)
    q3 = num.quantile(0.75)
    iqr = q3 - q1
    lower = q1 - OUTLIER_REMOVAL_IQR_FACTOR * iqr
    upper = q3 + OUTLIER_REMOVAL_IQR_FACTOR * iqr
    outside = ((num < lower) | (num > upper)).fillna(False).any(axis=1).to_numpy()
    if outside.mean() > OUTLIER_REMOVAL_MAX_FRACTION:
        return keep
    return ~outside


def validate_strategy(strategy: dict) -> bool:
    return (
        strategy.get("imputation_numeric")     in VALID_IMPUTATION_NUMERIC
        and strategy.get("imputation_categorical") in VALID_IMPUTATION_CATEGORICAL
        and strategy.get("scaling_method")     in VALID_SCALING_METHOD
        and strategy.get("encoding_method")    in VALID_ENCODING_METHOD
        and strategy.get("outlier_handling",  "none") in VALID_OUTLIER_HANDLING
        and strategy.get("feature_selection", "none") in VALID_FEATURE_SELECTION
    )


def build_preprocessor_from_strategy(
    strategy: dict,
    numeric_cols: list[str],
    categorical_cols: list[str],
    task_type: str | None = None,
):
    """
    Stratejiden ön işleyici oluşturur.

    feature_selection='none' ise ColumnTransformer döner (geriye dönük uyumlu);
    aksi halde ColumnTransformer + seçici içeren Pipeline döner. Tüm dönüşümler
    yalnızca fit() verisinden (eğitim katı) öğrenilir.
    """
    imp_num = strategy["imputation_numeric"]
    imp_cat = strategy["imputation_categorical"]
    scaling = strategy["scaling_method"]
    extra   = strategy.get("extra_params") or {}

    # Sayısal imputer
    if imp_num == "knn":
        knn_n       = int(extra.get("knn_neighbors", 5))
        num_imputer = KNNImputer(n_neighbors=knn_n)
    else:
        num_imputer = SimpleImputer(strategy=imp_num)

    # Ölçekleyici
    if scaling == "standard":
        scaler = StandardScaler()
    elif scaling == "robust":
        scaler = RobustScaler()
    elif scaling == "minmax":
        scaler = MinMaxScaler()
    else:
        scaler = None  # none

    num_steps: list = [("imputer", num_imputer)]
    if strategy.get("outlier_handling", "none") == "clip":
        num_steps.append(("clipper", IQRClipper(factor=1.5)))
    if scaler is not None:
        num_steps.append(("scaler", scaler))

    # Kategorik imputer
    if imp_cat == "constant":
        cat_imputer = SimpleImputer(strategy="constant", fill_value="missing")
    else:
        cat_imputer = SimpleImputer(strategy="most_frequent")

    cat_steps = [
        ("imputer", cat_imputer),
        ("encoder", OneHotEncoder(handle_unknown="ignore", sparse_output=False)),
    ]

    transformers = []
    if numeric_cols:
        transformers.append(("num", Pipeline(num_steps), numeric_cols))
    if categorical_cols:
        transformers.append(("cat", Pipeline(cat_steps), categorical_cols))

    column_transformer = ColumnTransformer(transformers=transformers, remainder="drop")

    selection = strategy.get("feature_selection", "none")
    if selection == "variance_threshold":
        return Pipeline([
            ("columns", column_transformer),
            ("select", VarianceThreshold(threshold=float(extra.get("variance_threshold", 0.01)))),
        ])
    if selection == "selectkbest":
        return Pipeline([
            ("columns", column_transformer),
            ("select", _KBestSelector(
                k=int(extra.get("selectkbest_k", SELECTKBEST_MAX_K)), task_type=task_type,
            )),
        ])
    return column_transformer


class _KBestSelector(BaseEstimator, TransformerMixin):
    """
    SelectKBest sarmalayıcısı: k, kat içindeki özellik sayısını aşarsa
    otomatik olarak 'all' kullanılır. Skor fonksiyonu hedef türünden
    (sınıflandırma → f_classif, regresyon → f_regression) belirlenir.
    """

    def __init__(self, k: int = SELECTKBEST_MAX_K, task_type: str | None = None):
        self.k = k
        self.task_type = task_type

    def fit(self, X, y=None):
        y_arr = np.asarray(y)
        if self.task_type in ("classification", "regression"):
            is_classification = self.task_type == "classification"
        else:
            is_classification = not np.issubdtype(y_arr.dtype, np.number) or len(np.unique(y_arr)) <= 20
        score_func = f_classif if is_classification else f_regression
        n_features = np.asarray(X).shape[1]
        k = self.k if self.k < n_features else "all"
        self.selector_ = SelectKBest(score_func=score_func, k=k)
        import warnings as _warnings
        with _warnings.catch_warnings():
            _warnings.simplefilter("ignore")
            self.selector_.fit(X, y)
        return self

    def transform(self, X):
        return self.selector_.transform(X)


def effective_n_splits(y: pd.Series, task_type: str, n_splits: int) -> int:
    """
    Küçük/dengesiz veri setleri için kat sayısını güvenli şekilde düşürür.

    Sınıflandırmada en küçük sınıf n_splits'ten azsa kat sayısı o sınıfın
    boyutuna indirilir (en az 2). Regresyonda satır sayısı sınırlayıcıdır.
    """
    if task_type == "classification":
        min_class = int(y.value_counts().min()) if len(y) else 0
        return max(2, min(n_splits, min_class))
    return max(2, min(n_splits, len(y) // 2))


def evaluate_strategy(
    X_train: pd.DataFrame,
    y_train: pd.Series,
    preprocessor: ColumnTransformer,
    task_type: str,
    n_splits: int = 5,
    random_seed: int = 42,
    remove_outlier_rows: bool = False,
    numeric_cols: list[str] | None = None,
) -> dict:
    """
    K katlı çapraz doğrulama ile strateji performansını ölçer (varsayılan 5).

    Her katlama için pipeline klonlanır — preprocessor nesnesi
    katlamalar arasında paylaşılmaz; durum kirlenmesi olmaz.
    remove_outlier_rows=True ise aşırı aykırı satırlar YALNIZCA eğitim
    katından çıkarılır; doğrulama katı olduğu gibi değerlendirilir.
    """
    t0 = time.time()
    n_used = effective_n_splits(y_train, task_type, n_splits)
    removed_counts: list[int] = []

    def _fit_predict(pipeline, X_tr, y_tr, X_val):
        if remove_outlier_rows:
            keep = outlier_row_mask(X_tr, numeric_cols or [])
            removed_counts.append(int((~keep).sum()))
            X_tr, y_tr = X_tr[keep], y_tr[keep]
        p = clone(pipeline)
        p.fit(X_tr, y_tr)
        return p.predict(X_val)

    if task_type == "classification":
        model    = LogisticRegression(max_iter=1000, random_state=random_seed)
        cv       = StratifiedKFold(n_splits=n_used, shuffle=True, random_state=random_seed)
        pipeline = Pipeline([("preprocessor", preprocessor), ("model", model)])

        fold_scores: list[float] = []
        fold_acc: list[float] = []
        all_y_true: list = []
        all_y_pred: list = []

        for train_idx, val_idx in cv.split(X_train, y_train):
            X_tr  = X_train.iloc[train_idx]
            X_val = X_train.iloc[val_idx]
            y_tr  = y_train.iloc[train_idx]
            y_val = y_train.iloc[val_idx]

            yp = _fit_predict(pipeline, X_tr, y_tr, X_val)

            fold_scores.append(
                float(f1_score(y_val, yp, average="macro", zero_division=0))
            )
            fold_acc.append(float(accuracy_score(y_val, yp)))
            all_y_true.extend(y_val.tolist())
            all_y_pred.extend(yp.tolist())

        cv_primary   = float(np.mean(fold_scores))
        cv_secondary = float(balanced_accuracy_score(all_y_true, all_y_pred))
        labels = sorted({str(v) for v in all_y_true} | {str(v) for v in all_y_pred})
        cm = confusion_matrix(
            [str(v) for v in all_y_true], [str(v) for v in all_y_pred], labels=labels
        )

        return {
            "primary_metric_name":  "macro_f1",
            "cv_primary_score":     cv_primary,
            "cv_secondary_score":   cv_secondary,
            "cv_scores_detail": {
                "fold_scores": fold_scores,
                "mean":        cv_primary,
                "std":         float(np.std(fold_scores)),
                "n_splits":    n_used,
                "accuracy":    float(np.mean(fold_acc)),
                "precision_macro": float(precision_score(all_y_true, all_y_pred, average="macro", zero_division=0)),
                "recall_macro":    float(recall_score(all_y_true, all_y_pred, average="macro", zero_division=0)),
                "oof_confusion_matrix": {"labels": labels[:30], "matrix": cm[:30, :30].tolist()},
                "outlier_rows_removed_per_fold": removed_counts or None,
            },
            "model_type":       "logistic_regression",
            "duration_seconds": time.time() - t0,
        }

    else:  # regression
        model    = Ridge()
        cv       = KFold(n_splits=n_used, shuffle=True, random_state=random_seed)
        pipeline = Pipeline([("preprocessor", preprocessor), ("model", model)])

        fold_rmse: list[float] = []
        fold_mae:  list[float] = []
        fold_r2:   list[float] = []

        for train_idx, val_idx in cv.split(X_train):
            X_tr  = X_train.iloc[train_idx]
            X_val = X_train.iloc[val_idx]
            y_tr  = y_train.iloc[train_idx]
            y_val = y_train.iloc[val_idx]

            yp = _fit_predict(pipeline, X_tr, y_tr, X_val)

            fold_rmse.append(float(np.sqrt(mean_squared_error(y_val, yp))))
            fold_mae.append(float(mean_absolute_error(y_val, yp)))
            if len(y_val) >= 2:
                fold_r2.append(float(r2_score(y_val, yp)))

        cv_primary   = float(np.mean(fold_rmse))
        cv_secondary = float(np.mean(fold_mae))

        return {
            "primary_metric_name":  "rmse",
            "cv_primary_score":     cv_primary,
            "cv_secondary_score":   cv_secondary,
            "cv_scores_detail": {
                "fold_scores": fold_rmse,
                "fold_mae":    fold_mae,
                "mean":        cv_primary,
                "std":         float(np.std(fold_rmse)),
                "n_splits":    n_used,
                "r2":          float(np.mean(fold_r2)) if fold_r2 else None,
                "outlier_rows_removed_per_fold": removed_counts or None,
            },
            "model_type":       "ridge_regression",
            "duration_seconds": time.time() - t0,
        }


def evaluate_on_test(
    X_train: pd.DataFrame,
    y_train: pd.Series,
    X_test: pd.DataFrame,
    y_test: pd.Series,
    preprocessor: ColumnTransformer,
    task_type: str,
    random_seed: int = 42,
    remove_outlier_rows: bool = False,
    numeric_cols: list[str] | None = None,
) -> dict:
    """
    Test seti üzerinde nihai değerlendirme yapar.
    Strateji seçimi tamamlandıktan sonra yalnızca bir kez çağrılır.
    Sonuçlar strateji seçimine, öz-düzeltmeye veya deneyim belleğine
    geri beslenmez.
    """
    if task_type == "classification":
        model = LogisticRegression(max_iter=1000, random_state=random_seed)
    else:
        model = Ridge()

    if remove_outlier_rows:
        keep = outlier_row_mask(X_train, numeric_cols or [])
        X_train, y_train = X_train[keep], y_train[keep]

    pipeline = Pipeline([("preprocessor", preprocessor), ("model", model)])
    pipeline.fit(X_train, y_train)
    y_pred = pipeline.predict(X_test)

    if task_type == "classification":
        primary   = float(f1_score(y_test, y_pred, average="macro", zero_division=0))
        secondary = float(balanced_accuracy_score(y_test, y_pred))
        labels = sorted({str(v) for v in y_test} | {str(v) for v in y_pred})
        cm = confusion_matrix([str(v) for v in y_test], [str(v) for v in y_pred], labels=labels)
        return {
            "primary_metric_name":        "macro_f1",
            "final_test_primary_score":   primary,
            "final_test_secondary_score": secondary,
            "final_test_metrics_detail": {
                "macro_f1":          primary,
                "balanced_accuracy": secondary,
                "accuracy":          float(accuracy_score(y_test, y_pred)),
                "precision_macro":   float(precision_score(y_test, y_pred, average="macro", zero_division=0)),
                "recall_macro":      float(recall_score(y_test, y_pred, average="macro", zero_division=0)),
                "confusion_matrix":  {"labels": labels[:30], "matrix": cm[:30, :30].tolist()},
                "test_rows":         int(len(y_test)),
            },
        }
    else:
        primary   = float(np.sqrt(mean_squared_error(y_test, y_pred)))
        secondary = float(mean_absolute_error(y_test, y_pred))
        return {
            "primary_metric_name":        "rmse",
            "final_test_primary_score":   primary,
            "final_test_secondary_score": secondary,
            "final_test_metrics_detail": {
                "rmse": primary,
                "mae":  secondary,
                "r2":   float(r2_score(y_test, y_pred)) if len(y_test) >= 2 else None,
                "test_rows": int(len(y_test)),
            },
        }
