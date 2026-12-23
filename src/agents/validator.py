"""
CSV doğrulama ve veri seti kayıt modülü.

Yüklenen / indirilen dosyayı validate eder, kalıcı konuma taşır,
SHA-256 hash hesaplar ve datasets tablosuna kaydeder.
"""

from __future__ import annotations

import hashlib
import logging
import os
import shutil
from typing import Optional

import pandas as pd

from src.agents.schemas import DatasetCandidate

logger = logging.getLogger(__name__)

MIN_ROWS    = 10
MIN_COLS    = 2
MAX_SIZE_MB = 50


class ValidationError(Exception):
    """CSV doğrulama hatası."""


def compute_file_hash(file_path: str) -> str:
    """SHA-256 özeti hesaplar (64 karakter hex)."""
    hasher = hashlib.sha256()
    with open(file_path, "rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            hasher.update(chunk)
    return hasher.hexdigest()


def validate_csv(file_path: str) -> pd.DataFrame:
    """
    CSV dosyasını yükler ve temel yapısal doğrulamalardan geçirir.

    Raises:
        ValidationError: Dosya okunamıyorsa, boşsa veya minimum boyut altındaysa.
    """
    size_mb = os.path.getsize(file_path) / (1024 * 1024)
    if size_mb > MAX_SIZE_MB:
        raise ValidationError(f"Dosya boyutu sınırı aşıldı: {size_mb:.1f} MB > {MAX_SIZE_MB} MB.")

    try:
        df = pd.read_csv(file_path, nrows=5)
    except Exception as exc:
        raise ValidationError(f"CSV okunamadı: {exc}") from exc

    if df.empty:
        raise ValidationError("CSV dosyası boş.")

    # Gerçek satır sayısı için yeniden oku
    try:
        df = pd.read_csv(file_path)
    except Exception as exc:
        raise ValidationError(f"CSV tam okuma başarısız: {exc}") from exc

    if len(df) < MIN_ROWS:
        raise ValidationError(f"Yetersiz satır sayısı: {len(df)} < {MIN_ROWS}.")

    if len(df.columns) < MIN_COLS:
        raise ValidationError(f"Yetersiz sütun sayısı: {len(df.columns)} < {MIN_COLS}.")

    return df


def register_dataset(
    conn,
    candidate: DatasetCandidate,
    file_path: str,
    file_hash: str,
    df: pd.DataFrame,
    suggested_target: Optional[str] = None,
    storage_dir: Optional[str] = None,
) -> int:
    """
    Veri setini datasets tablosuna kaydeder.

    Aynı file_hash zaten varsa mevcut dataset_id'yi döndürür (idempotent).

    Returns:
        dataset_id (int)
    """
    from src.datasets.repository import save_dataset

    persistent_path = file_path
    if storage_dir:
        os.makedirs(storage_dir, exist_ok=True)
        dest = os.path.join(storage_dir, os.path.basename(file_path))
        if os.path.abspath(file_path) != os.path.abspath(dest):
            shutil.copy2(file_path, dest)
            persistent_path = dest

    file_size = os.path.getsize(persistent_path)

    dataset_id = save_dataset(conn, {
        "source":            candidate.source,
        "source_dataset_id": candidate.source_id,
        "name":              candidate.name,
        "file_path":         persistent_path,
        "file_hash":         file_hash,
        "row_count":         len(df),
        "column_count":      len(df.columns),
        "file_size_bytes":   file_size,
        "download_status":   "ready",
    })
    if suggested_target:
        conn.execute(
            "UPDATE datasets SET default_target = COALESCE(default_target, ?) WHERE id = ?",
            (suggested_target, dataset_id),
        )
        conn.commit()
    logger.info(
        "Veri seti kaydedildi: id=%d, satır=%d, sütun=%d",
        dataset_id, len(df), len(df.columns),
    )
    return dataset_id
