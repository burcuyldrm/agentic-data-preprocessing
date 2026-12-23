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
import tempfile
from typing import Optional

import pandas as pd

from src.agents.schemas import DatasetCandidate
from src.profiling.loader import csv_error_message, replace_infinite

logger = logging.getLogger(__name__)

MIN_ROWS    = 10
MAX_ROWS    = 50_000
MIN_COLS    = 2
MAX_SIZE_MB = 50


# CSV uzantısıyla gelse de metin tablosu olmayan yaygın biçimlerin imzaları.
_NON_CSV_SIGNATURES = {
    b"PK\x03\x04": "ZIP/Excel", b"\xd0\xcf\x11\xe0": "Excel (xls)", b"%PDF": "PDF",
    b"\x89PNG": "PNG", b"\xff\xd8\xff": "JPEG", b"GIF8": "GIF", b"\x1f\x8b": "GZIP",
    b"PAR1": "Parquet",
}


class ValidationError(Exception):
    """CSV doğrulama hatası."""


def _reject_non_csv(file_path: str) -> None:
    """İçerik imzasıyla CSV olmayan dosyaları reddeder (uzantıya güvenilmez)."""
    with open(file_path, "rb") as fh:
        head = fh.read(8192)
    for signature, label in _NON_CSV_SIGNATURES.items():
        if head.startswith(signature):
            raise ValidationError(f"Dosya CSV değil ({label} biçimi algılandı). Yalnızca CSV desteklenir.")
    if b"\x00" in head:
        raise ValidationError("Dosya CSV değil (ikili içerik algılandı). Yalnızca CSV desteklenir.")
    text = head.removeprefix(b"\xef\xbb\xbf").lstrip().lower()
    if text.startswith((b"<!doctype", b"<html", b"<?xml")):
        raise ValidationError("Dosya CSV değil (HTML/XML içeriği algılandı). Yalnızca CSV desteklenir.")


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
        ValidationError: Dosya okunamıyorsa, CSV değilse, boşsa veya
                         boyut/satır sınırlarının dışındaysa.
    """
    size_mb = os.path.getsize(file_path) / (1024 * 1024)
    if size_mb > MAX_SIZE_MB:
        raise ValidationError(f"Dosya boyutu sınırı aşıldı: {size_mb:.1f} MB > {MAX_SIZE_MB} MB.")

    _reject_non_csv(file_path)

    try:
        df = pd.read_csv(file_path, nrows=5)
    except Exception as exc:
        raise ValidationError(csv_error_message(exc)) from exc

    if df.empty:
        raise ValidationError("CSV dosyası boş.")

    # Gerçek satır sayısı için yeniden oku (sınırın bir fazlası aşımı kanıtlar)
    try:
        df = pd.read_csv(file_path, nrows=MAX_ROWS + 1)
    except Exception as exc:
        raise ValidationError(csv_error_message(exc)) from exc

    if len(df) > MAX_ROWS:
        raise ValidationError(
            f"Satır sayısı sınırı aşıldı: dosya {MAX_ROWS} satırdan fazla içeriyor (en fazla {MAX_ROWS})."
        )

    if len(df) < MIN_ROWS:
        raise ValidationError(f"Yetersiz satır sayısı: {len(df)} < {MIN_ROWS}.")

    if len(df.columns) < MIN_COLS:
        raise ValidationError(f"Yetersiz sütun sayısı: {len(df.columns)} < {MIN_COLS}.")

    return replace_infinite(df)


def store_dataframe(df: pd.DataFrame, storage_dir: str, source: str, source_id: str, name: str) -> tuple[str, str]:
    """
    Tabloyu depoya CSV olarak atomik yazar.

    Dosya adı içerik hash'ini taşır: kaynağın sonradan değişen sürümü, kayıtlı
    bir veri setinin dosyasının üzerine yazamaz.

    Returns: (file_path, sha256_hex)
    """
    os.makedirs(storage_dir, exist_ok=True)
    fd, tmp_path = tempfile.mkstemp(dir=storage_dir, suffix=".part")
    os.close(fd)
    try:
        df.to_csv(tmp_path, index=False)
        digest = compute_file_hash(tmp_path)
        safe_name = "".join(c if c.isalnum() or c in "-_." else "_" for c in name)[:80]
        file_path = os.path.join(storage_dir, f"{source}_{source_id}_{safe_name}_{digest[:12]}.csv")
        os.replace(tmp_path, file_path)
    except BaseException:
        os.unlink(tmp_path)
        raise
    return file_path, digest


def find_dataset_by_hash(conn, file_hash: str) -> Optional[int]:
    """Aynı içerikle daha önce kaydedilmiş veri setinin kimliği (yoksa None)."""
    row = conn.execute("SELECT id FROM datasets WHERE file_hash = ?", (file_hash,)).fetchone()
    return row["id"] if row else None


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
        "license":           candidate.license,
        "license_source":    candidate.license_source,
        "source_url":        candidate.source_url,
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
