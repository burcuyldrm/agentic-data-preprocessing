"""
Genişletilmiş deterministik veri profili (Analysis Agent aracı).

build_extended_profile — Veri kalitesi, sütun türleri, hedef dağılımı,
                         aykırı değer, tekrar, sabit/kimlik sütunları ve
                         uyarıları içeren JSON-serileştirilebilir profil.

Tüm değerler gerçek ölçümlerdir; LLM'e ham veri değil, bu profilin
özetleri gönderilir.
"""

from __future__ import annotations

import math
import re
from typing import Any, Optional

import numpy as np
import pandas as pd

from src.profiling.loader import replace_infinite

HIGH_CARDINALITY_ABS   = 50     # kategorik sütunda bu sayıdan fazla benzersiz değer
HIGH_CARDINALITY_RATIO = 0.5    # veya satırların yarısından fazlası benzersiz
ID_UNIQUE_RATIO        = 0.95   # kimlik sütunu adayı
PREVIEW_ROWS           = 10
PREVIEW_MAX_CHARS      = 40
MAX_HIST_COLUMNS       = 8
HIST_BINS              = 10

_ID_NAME_PATTERN = re.compile(r"(^id$|_id$|^id_|identifier|uuid|^index$|^unnamed)", re.IGNORECASE)


def _safe_float(value: Any) -> Optional[float]:
    try:
        f = float(value)
    except (TypeError, ValueError):
        return None
    if math.isnan(f) or math.isinf(f):
        return None
    return round(f, 6)


def _looks_like_datetime(series: pd.Series) -> bool:
    """Metin sütununun tarih/saat olup olmadığını örnekle kontrol eder."""
    sample = series.dropna().astype(str).head(50)
    if len(sample) < 5:
        return False
    # Sadece sayılardan oluşan değerler tarih sayılmaz.
    if sample.str.fullmatch(r"-?\d+(\.\d+)?").all():
        return False
    if not sample.str.contains(r"\d{1,4}[-/.:]\d{1,2}", regex=True).mean() > 0.8:
        return False
    parsed = pd.to_datetime(sample, errors="coerce", format="mixed")
    return bool(parsed.notna().mean() > 0.8)


def _column_kind(series: pd.Series) -> str:
    if pd.api.types.is_bool_dtype(series):
        return "boolean"
    if pd.api.types.is_datetime64_any_dtype(series):
        return "datetime"
    if pd.api.types.is_numeric_dtype(series):
        non_null = series.dropna()
        if len(non_null) and non_null.nunique() <= 2 and set(non_null.unique()).issubset({0, 1}):
            return "boolean"
        return "numeric"
    if _looks_like_datetime(series):
        return "datetime"
    return "categorical"


def _outlier_stats(values: pd.Series) -> dict:
    values = values.dropna()
    if len(values) < 4:
        return {"outlier_count": None, "outlier_ratio": None}
    q1, q3 = values.quantile(0.25), values.quantile(0.75)
    iqr = q3 - q1
    if iqr == 0:
        return {"outlier_count": 0, "outlier_ratio": 0.0}
    mask = (values < q1 - 1.5 * iqr) | (values > q3 + 1.5 * iqr)
    return {"outlier_count": int(mask.sum()), "outlier_ratio": round(float(mask.mean()), 6)}


def _histogram(values: pd.Series) -> Optional[dict]:
    values = values.dropna()
    if values.empty or values.nunique() < 2:
        return None
    counts, edges = np.histogram(values.astype(float), bins=HIST_BINS)
    return {
        "counts": [int(c) for c in counts],
        "edges":  [round(float(e), 6) for e in edges],
    }


def _preview(df: pd.DataFrame) -> dict:
    head = df.head(PREVIEW_ROWS)
    rows = []
    for _, row in head.iterrows():
        cells = []
        for value in row.tolist():
            if value is None or (isinstance(value, float) and math.isnan(value)):
                cells.append(None)
            else:
                text = str(value)
                cells.append(text if len(text) <= PREVIEW_MAX_CHARS else text[:PREVIEW_MAX_CHARS] + "…")
        rows.append(cells)
    return {"columns": [str(c) for c in df.columns], "rows": rows}


def build_extended_profile(
    df: pd.DataFrame,
    target: str,
    task_type: str,
    *,
    include_preview: bool = True,
    scope: str = "full_dataset",
) -> dict:
    """
    Deterministik, JSON-serileştirilebilir genişletilmiş profil üretir.

    Args:
        df:        Profillenecek veri (orkestratörde yalnızca eğitim bölümü).
        target:    Hedef sütun.
        task_type: 'classification' | 'regression'.
        scope:     'train_split' veya 'full_dataset' — raporlamada açıkça gösterilir.
    """
    if target not in df.columns:
        raise ValueError(f"Hedef değişken bulunamadı: {target}")

    df = replace_infinite(df)
    n_rows = int(len(df))
    features = df.drop(columns=[target])

    columns: dict[str, dict] = {}
    kinds: dict[str, list[str]] = {"numeric": [], "categorical": [], "boolean": [], "datetime": []}
    constant_cols: list[str] = []
    high_card_cols: list[str] = []
    id_cols: list[str] = []
    all_missing_cols: list[str] = []
    skewed_cols: list[str] = []
    outlier_cols: list[str] = []

    for col in features.columns:
        series = features[col]
        kind = _column_kind(series)
        kinds[kind].append(str(col))
        missing = int(series.isna().sum())
        nunique = int(series.nunique(dropna=True))
        info: dict[str, Any] = {
            "kind": kind,
            "dtype": str(series.dtype),
            "missing_count": missing,
            "missing_ratio": round(missing / n_rows, 6) if n_rows else 0.0,
            "unique_count": nunique,
            "unique_ratio": round(nunique / n_rows, 6) if n_rows else 0.0,
        }

        if missing == n_rows:
            all_missing_cols.append(str(col))
        if nunique <= 1:
            constant_cols.append(str(col))

        is_integer_like = pd.api.types.is_integer_dtype(series) or (
            kind == "categorical"
        )
        if (
            n_rows >= 20
            and nunique >= ID_UNIQUE_RATIO * (n_rows - missing)
            and is_integer_like
            and kind in ("numeric", "categorical")
        ) or (_ID_NAME_PATTERN.search(str(col)) and nunique > 0.5 * n_rows):
            id_cols.append(str(col))

        if kind == "categorical" and (
            nunique > HIGH_CARDINALITY_ABS or (n_rows >= 20 and nunique > HIGH_CARDINALITY_RATIO * n_rows)
        ):
            high_card_cols.append(str(col))

        if kind == "numeric":
            numeric = pd.to_numeric(series, errors="coerce")
            skew = _safe_float(numeric.skew()) if numeric.notna().sum() > 2 else None
            info.update({
                "mean":   _safe_float(numeric.mean()),
                "std":    _safe_float(numeric.std()),
                "min":    _safe_float(numeric.min()),
                "max":    _safe_float(numeric.max()),
                "median": _safe_float(numeric.median()),
                "skewness": skew,
            })
            info.update(_outlier_stats(numeric))
            if skew is not None and abs(skew) >= 1.0:
                skewed_cols.append(str(col))
            if (info.get("outlier_ratio") or 0) >= 0.05:
                outlier_cols.append(str(col))
        elif kind == "categorical":
            top = series.astype(str).value_counts().head(5)
            info["top_values"] = {str(k): int(v) for k, v in top.items()}
        columns[str(col)] = info

    # Tekrarlı satırlar
    duplicate_rows = int(df.duplicated().sum())

    # Hedef dağılımı
    y = df[target]
    target_missing = int(y.isna().sum())
    target_info: dict[str, Any] = {
        "name": str(target),
        "dtype": str(y.dtype),
        "missing_count": target_missing,
        "unique_count": int(y.nunique(dropna=True)),
    }
    imbalance_ratio: Optional[float] = None
    if task_type == "classification":
        counts = y.dropna().astype(str).value_counts()
        target_info["class_counts"] = {str(k): int(v) for k, v in counts.head(30).items()}
        target_info["class_count"] = int(len(counts))
        if len(counts) >= 2:
            imbalance_ratio = round(float(counts.min() / counts.max()), 6)
        target_info["imbalance_ratio"] = imbalance_ratio
        target_info["minority_class_size"] = int(counts.min()) if len(counts) else None
    else:
        numeric_y = pd.to_numeric(y, errors="coerce")
        target_info.update({
            "mean":     _safe_float(numeric_y.mean()),
            "std":      _safe_float(numeric_y.std()),
            "min":      _safe_float(numeric_y.min()),
            "max":      _safe_float(numeric_y.max()),
            "median":   _safe_float(numeric_y.median()),
            "skewness": _safe_float(numeric_y.skew()) if numeric_y.notna().sum() > 2 else None,
            "histogram": _histogram(numeric_y),
        })

    # Dağılım grafikleri (sınırlı sayıda sayısal sütun)
    distributions = {}
    for col in kinds["numeric"][:MAX_HIST_COLUMNS]:
        hist = _histogram(pd.to_numeric(features[col], errors="coerce"))
        if hist:
            distributions[col] = hist

    total_cells = n_rows * max(len(features.columns), 1)
    total_missing = int(features.isna().sum().sum())
    missing_cols = [c for c, i in columns.items() if i["missing_count"] > 0]

    outlier_ratios = [
        i["outlier_ratio"] for i in columns.values()
        if i["kind"] == "numeric" and i.get("outlier_ratio") is not None
    ]
    abs_skews = [
        abs(i["skewness"]) for i in columns.values()
        if i["kind"] == "numeric" and i.get("skewness") is not None
    ]

    # Uyarılar ve ön işleme gereksinimleri (deterministik kurallar)
    warnings: list[str] = []
    requirements: list[dict] = []
    if missing_cols:
        requirements.append({
            "code": "imputation",
            "detail": f"{len(missing_cols)} sütunda eksik değer var; eksik değer doldurma gerekli.",
            "columns": missing_cols[:20],
        })
    if kinds["categorical"] or kinds["boolean"]:
        requirements.append({
            "code": "encoding",
            "detail": "Kategorik özellikler sayısala dönüştürülmeli (one-hot).",
            "columns": kinds["categorical"][:20],
        })
    if kinds["numeric"]:
        requirements.append({
            "code": "scaling",
            "detail": "Lojistik/Ridge regresyon ölçeğe duyarlıdır; ölçekleme gerekli.",
            "columns": kinds["numeric"][:20],
        })
    if skewed_cols:
        requirements.append({
            "code": "robust_scaling_candidate",
            "detail": f"{len(skewed_cols)} sayısal sütunda |çarpıklık| ≥ 1; robust ölçekleme adayı.",
            "columns": skewed_cols[:20],
        })
    if outlier_cols:
        requirements.append({
            "code": "outlier_handling_candidate",
            "detail": f"{len(outlier_cols)} sütunda IQR aykırı oranı ≥ %5; kırpma adayı.",
            "columns": outlier_cols[:20],
        })
    drop_candidates = sorted(set(constant_cols) | set(id_cols) | set(all_missing_cols)
                             | set(high_card_cols) | set(kinds["datetime"]))
    if drop_candidates:
        requirements.append({
            "code": "drop_invalid_features",
            "detail": "Sabit, kimlik, tamamen boş, yüksek kardinaliteli veya tarih sütunları modelden çıkarılmalı.",
            "columns": drop_candidates[:30],
        })

    infinite_values = df.attrs.get("infinite_values")
    if infinite_values:
        warnings.append(f"Veri setindeki {infinite_values} sonsuz (±inf) değer eksik değer sayıldı.")
    if duplicate_rows:
        warnings.append(f"{duplicate_rows} tekrarlı satır var.")
    if constant_cols:
        warnings.append(f"Sabit sütunlar: {', '.join(constant_cols[:5])}")
    if id_cols:
        warnings.append(f"Kimlik benzeri sütunlar: {', '.join(id_cols[:5])}")
    if high_card_cols:
        warnings.append(f"Yüksek kardinaliteli kategorik sütunlar: {', '.join(high_card_cols[:5])}")
    if kinds["datetime"]:
        warnings.append(f"Tarih/saat sütunları (modelde kullanılmıyor): {', '.join(kinds['datetime'][:5])}")
    if target_missing:
        warnings.append(f"Hedefte {target_missing} eksik değer var; bu satırlar eğitimden çıkarılır.")
    if imbalance_ratio is not None and imbalance_ratio < 0.2:
        warnings.append(
            f"Sınıf dengesizliği: azınlık/çoğunluk oranı {imbalance_ratio:.3f}. "
            "Birincil metrik makro-F1 olarak korunur."
        )
    if n_rows < 100:
        warnings.append("Az satır (<100): CV skorları yüksek varyanslı olabilir.")

    profile = {
        "scope": scope,
        "rows": n_rows,
        "columns": int(len(df.columns)),
        "feature_count": int(len(features.columns)),
        "feature_types": kinds,
        "column_details": columns,
        "missing": {
            "total_missing_cells": total_missing,
            "total_missing_ratio": round(total_missing / total_cells, 6) if total_cells else 0.0,
            "columns_with_missing": len(missing_cols),
        },
        "duplicate_rows": duplicate_rows,
        "constant_columns": constant_cols,
        "high_cardinality_columns": high_card_cols,
        "identifier_columns": id_cols,
        "all_missing_columns": all_missing_cols,
        "skewed_columns": skewed_cols,
        "outlier_columns": outlier_cols,
        "outlier_summary": {
            "mean_outlier_ratio": round(float(np.mean(outlier_ratios)), 6) if outlier_ratios else 0.0,
            "mean_abs_skewness":  round(float(np.mean(abs_skews)), 6) if abs_skews else 0.0,
        },
        "target": target_info,
        "task_type": task_type,
        "distributions": distributions,
        "warnings": warnings,
        "requirements": requirements,
    }
    if include_preview:
        profile["preview"] = _preview(df)
    return profile


def summarize_for_llm(profile: dict, dropped_columns: Optional[list] = None) -> dict:
    """LLM'e gönderilen kompakt özet (ham veri ve önizleme İÇERMEZ)."""
    kinds = profile.get("feature_types", {})
    target = profile.get("target", {})
    return {
        "rows": profile.get("rows"),
        "feature_count": profile.get("feature_count"),
        "numeric_features": len(kinds.get("numeric", [])),
        "categorical_features": len(kinds.get("categorical", [])) + len(kinds.get("boolean", [])),
        "missing_ratio": profile.get("missing", {}).get("total_missing_ratio"),
        "columns_with_missing": profile.get("missing", {}).get("columns_with_missing"),
        "duplicate_rows": profile.get("duplicate_rows"),
        "skewed_numeric_columns": len(profile.get("skewed_columns", [])),
        "outlier_heavy_columns": len(profile.get("outlier_columns", [])),
        "mean_abs_skewness": profile.get("outlier_summary", {}).get("mean_abs_skewness"),
        "mean_outlier_ratio": profile.get("outlier_summary", {}).get("mean_outlier_ratio"),
        "class_count": target.get("class_count"),
        "imbalance_ratio": target.get("imbalance_ratio"),
        "dropped_columns": len(dropped_columns or []),
    }
