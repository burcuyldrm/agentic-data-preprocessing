"""
OpenML veri seti keşfi ve indirme sağlayıcısı.

openml resmi Python paketi kullanılır (openml>=0.14.0).
Ağ hatası durumunda boş liste döner; araştırma ajanı UCI'ya düşer.
"""

from __future__ import annotations

import logging
import os
import tempfile
from typing import Optional

import pandas as pd

from src.agents.schemas import DatasetCandidate, ResearchIntent

logger = logging.getLogger(__name__)

# OpenML sonuç listesi boyutu sınırı (rate-limit ve gecikme dengesi)
_MAX_SEARCH_RESULTS = 30


def search_openml(intent: ResearchIntent, max_results: int = _MAX_SEARCH_RESULTS) -> list[DatasetCandidate]:
    """
    OpenML'de intent'e göre veri seti arar.

    Arama stratejisi:
    1. openml.datasets.list_datasets() ile tüm aktif veri setlerini al (DataFrame).
    2. Anahtar kelimelere göre isme göre filtrele.
    3. Satır/özellik sayısı kısıtlarını uygula.
    4. En fazla max_results aday döndür.
    """
    try:
        import openml
    except ImportError:
        logger.warning("openml paketi yüklü değil; OpenML arama atlanıyor.")
        return []

    # OpenML API kilitleme mekanizması — otomatik testlerde gerçek çağrı istemiyoruz.
    # (Testler bu fonksiyonu mock.patch ile devre dışı bırakır.)
    try:
        logger.info("OpenML veri seti listesi alınıyor...")
        datasets_df = openml.datasets.list_datasets(
            output_format="dataframe",
            status="active",
        )
    except Exception as exc:
        logger.warning("OpenML liste alınamadı: %s", exc)
        return []

    if datasets_df is None or datasets_df.empty:
        return []

    # Sütun isimlerini normalleştir (farklı openml sürümleri farklı isimler kullanır)
    col_map = {
        "NumberOfInstances":        "row_count",
        "NumberOfFeatures":         "feature_count",
        "NumberOfClasses":          "num_classes",
        "did":                      "did",
        "name":                     "name",
        "NumberOfNumericFeatures":  "num_numeric",
    }
    for old, new in col_map.items():
        if old in datasets_df.columns and new not in datasets_df.columns:
            datasets_df = datasets_df.rename(columns={old: new})

    # Konu anahtar kelimeleri (ML terimleri içermeyen), yoksa genel keywords kullan.
    topic_kws  = intent.topic_keywords or intent.keywords
    synonyms   = intent.synonyms or []
    all_search_terms = [k.lower() for k in (topic_kws + synonyms)]

    def _matches(row) -> bool:
        name = str(row.get("name", "")).lower()
        return any(kw in name for kw in all_search_terms)

    mask = datasets_df.apply(_matches, axis=1)
    filtered = datasets_df[mask]

    # Satır sayısı filtresi
    if "row_count" in filtered.columns:
        if intent.row_count_min:
            filtered = filtered[
                filtered["row_count"].fillna(0) >= intent.row_count_min
            ]
        if intent.row_count_max:
            filtered = filtered[
                filtered["row_count"].fillna(float("inf")) <= intent.row_count_max
            ]

    # Özellik sayısı filtresi
    if "feature_count" in filtered.columns:
        if intent.feature_count_min:
            filtered = filtered[
                filtered["feature_count"].fillna(0) >= intent.feature_count_min
            ]
        if intent.feature_count_max:
            filtered = filtered[
                filtered["feature_count"].fillna(float("inf")) <= intent.feature_count_max
            ]

    candidates: list[DatasetCandidate] = []
    for _, row in filtered.head(max_results).iterrows():
        row_count     = int(row["row_count"])     if "row_count"     in row.index and pd.notna(row.get("row_count"))     else None
        feature_count = int(row["feature_count"]) if "feature_count" in row.index and pd.notna(row.get("feature_count")) else None

        # NumberOfClasses > 1 → sınıflandırma; = 0 → regresyon olarak yorumla.
        num_classes   = int(row["num_classes"])   if "num_classes"   in row.index and pd.notna(row.get("num_classes"))   else None
        reported_task: Optional[str] = None
        if num_classes is not None:
            reported_task = "classification" if num_classes > 1 else "regression"

        candidates.append(DatasetCandidate(
            name=str(row["name"]),
            source="openml",
            source_id=str(int(row["did"])),
            row_count=row_count,
            feature_count=feature_count,
            reported_task_type=reported_task,
        ))

    logger.info("OpenML: %d aday bulundu (anahtar kelimeler: %s)", len(candidates), intent.keywords)
    return candidates


def download_openml_dataset(candidate: DatasetCandidate, storage_dir: str) -> tuple[str, str, Optional[str]]:
    """
    OpenML veri setini CSV olarak indirir.

    Returns:
        (file_path, sha256_hex, default_target_column)

    Raises:
        RuntimeError: İndirme veya dönüşüm başarısız olursa.
    """
    import hashlib
    import openml

    try:
        logger.info("OpenML dataset_id=%s indiriliyor...", candidate.source_id)
        dataset = openml.datasets.get_dataset(
            int(candidate.source_id),
            download_data=True,
            download_qualities=False,
            download_features_meta_data=False,
        )
    except Exception as exc:
        raise RuntimeError(f"OpenML indirme hatası (id={candidate.source_id}): {exc}") from exc

    target_col: Optional[str] = getattr(dataset, "default_target_attribute", None)

    try:
        X, y, _, attr_names = dataset.get_data(
            target=target_col,
            dataset_format="dataframe",
        )
        df = pd.DataFrame(X, columns=attr_names if attr_names else X.columns)
        if y is not None and target_col:
            df[target_col] = y.values
    except Exception as exc:
        raise RuntimeError(f"OpenML DataFrame dönüşüm hatası: {exc}") from exc

    os.makedirs(storage_dir, exist_ok=True)
    safe_name = "".join(c if c.isalnum() or c in "-_." else "_" for c in candidate.name)
    file_path  = os.path.join(storage_dir, f"openml_{candidate.source_id}_{safe_name}.csv")
    df.to_csv(file_path, index=False)

    with open(file_path, "rb") as f:
        sha256 = hashlib.sha256(f.read()).hexdigest()

    logger.info("OpenML dataset kaydedildi: %s (%d satır)", file_path, len(df))
    return file_path, sha256, target_col
