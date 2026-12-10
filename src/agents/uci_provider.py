"""
UCI ML Repository veri seti keşfi ve indirme sağlayıcısı.

ucimlrepo resmi Python paketi kullanılır (ucimlrepo>=0.0.3).
Ağ hatası veya rate-limit durumunda boş liste / RuntimeError döner.
"""

from __future__ import annotations

import hashlib
import logging
import os
from typing import Optional

import pandas as pd

from src.agents.schemas import DatasetCandidate, ResearchIntent

logger = logging.getLogger(__name__)

_TASK_TYPE_MAP = {
    "Classification":        "classification",
    "Regression":            "regression",
    "Clustering":            None,
    "Other":                 None,
}


def search_uci(intent: ResearchIntent, max_results: int = 20) -> list[DatasetCandidate]:
    """
    UCI ML Repo'da intent'e göre veri seti arar.

    Arama stratejisi:
    1. ucimlrepo.list_available_datasets() ile tüm veri setlerini al.
    2. Görev türüne göre filtrele (classification/regression).
    3. Anahtar kelimelerle isme göre eşleşen adayları döndür.
    """
    try:
        from ucimlrepo import list_available_datasets
    except ImportError:
        logger.warning("ucimlrepo paketi yüklü değil; UCI arama atlanıyor.")
        return []

    try:
        logger.info("UCI veri seti listesi alınıyor...")
        df = list_available_datasets(filter=_to_uci_task_filter(intent.task_type))
    except Exception as exc:
        logger.warning("UCI liste alınamadı: %s", exc)
        return []

    if df is None or (hasattr(df, "empty") and df.empty):
        return []

    keywords_lower = [k.lower() for k in intent.keywords]

    def _matches(row) -> bool:
        name = str(row.get("name", "")).lower()
        return any(kw in name for kw in keywords_lower)

    try:
        mask     = df.apply(_matches, axis=1)
        filtered = df[mask]
    except Exception as exc:
        logger.warning("UCI filtresi başarısız: %s", exc)
        return []

    # Boyut kısıtları
    for col, attr, lo, hi in [
        ("num_instances",  None, intent.row_count_min,     intent.row_count_max),
        ("num_features",   None, intent.feature_count_min, intent.feature_count_max),
    ]:
        if col in filtered.columns:
            if lo:
                filtered = filtered[filtered[col].fillna(0) >= lo]
            if hi:
                filtered = filtered[filtered[col].fillna(float("inf")) <= hi]

    candidates: list[DatasetCandidate] = []
    for _, row in filtered.head(max_results).iterrows():
        row_count     = int(row["num_instances"]) if "num_instances" in row.index and pd.notna(row.get("num_instances")) else None
        feature_count = int(row["num_features"])  if "num_features"  in row.index and pd.notna(row.get("num_features"))  else None
        candidates.append(DatasetCandidate(
            name=str(row.get("name", f"uci_{row.get('id', '?')}")),
            source="uci",
            source_id=str(int(row["id"])),
            row_count=row_count,
            feature_count=feature_count,
            reported_task_type=intent.task_type,
        ))

    logger.info("UCI: %d aday bulundu (anahtar kelimeler: %s)", len(candidates), intent.keywords)
    return candidates


def _to_uci_task_filter(task_type: str) -> str:
    return "classification" if task_type == "classification" else "regression"


def download_uci_dataset(candidate: DatasetCandidate, storage_dir: str) -> tuple[str, str, Optional[str]]:
    """
    UCI ML Repo veri setini CSV olarak indirir.

    Returns:
        (file_path, sha256_hex, suggested_target_column)

    Raises:
        RuntimeError: İndirme başarısız olursa.
    """
    try:
        from ucimlrepo import fetch_dataset
    except ImportError as exc:
        raise RuntimeError("ucimlrepo paketi gerekli: pip install ucimlrepo") from exc

    try:
        logger.info("UCI dataset_id=%s indiriliyor...", candidate.source_id)
        dataset = fetch_dataset(id=int(candidate.source_id))
    except Exception as exc:
        raise RuntimeError(f"UCI indirme hatası (id={candidate.source_id}): {exc}") from exc

    try:
        X = dataset.data.features
        y = dataset.data.targets
        if y is not None and not y.empty:
            target_col = y.columns[0] if len(y.columns) == 1 else None
            df = pd.concat([X, y], axis=1)
        else:
            target_col = None
            df = X.copy()
    except Exception as exc:
        raise RuntimeError(f"UCI DataFrame birleştirme hatası: {exc}") from exc

    os.makedirs(storage_dir, exist_ok=True)
    safe_name = "".join(c if c.isalnum() or c in "-_." else "_" for c in candidate.name)
    file_path  = os.path.join(storage_dir, f"uci_{candidate.source_id}_{safe_name}.csv")
    df.to_csv(file_path, index=False)

    with open(file_path, "rb") as f:
        sha256 = hashlib.sha256(f.read()).hexdigest()

    logger.info("UCI dataset kaydedildi: %s (%d satır)", file_path, len(df))
    return file_path, sha256, target_col
