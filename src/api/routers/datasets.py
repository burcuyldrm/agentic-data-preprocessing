"""
Veri seti okuma endpoint'leri.

GET /datasets           — Sistemdeki veri setlerini listeler.
GET /datasets/{id}      — Tek veri seti meta verisi.
GET /datasets/{id}/profile — Veri seti profil istatistikleri.
"""

from __future__ import annotations

import json
import sqlite3
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel

from src.api.dependencies import get_current_user, get_db

router = APIRouter(prefix="/datasets", tags=["datasets"])


# ---------------------------------------------------------------------------
# Pydantic modelleri
# ---------------------------------------------------------------------------

class DatasetSummary(BaseModel):
    id:              int
    name:            str
    source:          str
    row_count:       Optional[int] = None
    column_count:    Optional[int] = None
    file_size_bytes: Optional[int] = None
    download_status: str
    created_at:      str


class DatasetProfile(BaseModel):
    dataset_id:               int
    numeric_column_count:     int
    categorical_column_count: int
    total_missing_pct:        float
    missing_value_detail:     Optional[dict] = None
    target_column:            str
    problem_type:             str
    class_count:              Optional[int]  = None
    class_balance_detail:     Optional[dict] = None
    train_row_count:          Optional[int]  = None
    test_row_count:           Optional[int]  = None
    numeric_stats:            Optional[dict] = None
    categorical_stats:        Optional[dict] = None
    skewness_detail:          Optional[dict] = None
    profile_hash:             str
    profiled_at:              str


# ---------------------------------------------------------------------------
# Endpoint'ler
# ---------------------------------------------------------------------------

@router.get("", response_model=list[DatasetSummary])
def list_datasets(
    limit:  int = Query(20, ge=1, le=100),
    offset: int = Query(0,  ge=0),
    current_user: dict           = Depends(get_current_user),
    conn: sqlite3.Connection     = Depends(get_db),
):
    """
    Sistemdeki tüm veri setlerini listeler (en yeni önce).
    Veri setleri kullanıcılar arasında paylaşımlıdır;
    kendi çalıştırmalarının veri setlerini görmek için
    `GET /analysis/runs` ile filtreleme yapılabilir.
    """
    rows = conn.execute(
        """
        SELECT id, name, source, row_count, column_count,
               file_size_bytes, download_status, created_at
        FROM datasets
        ORDER BY created_at DESC
        LIMIT ? OFFSET ?
        """,
        (limit, offset),
    ).fetchall()

    return [
        DatasetSummary(
            id=r["id"],
            name=r["name"],
            source=r["source"],
            row_count=r["row_count"],
            column_count=r["column_count"],
            file_size_bytes=r["file_size_bytes"],
            download_status=r["download_status"],
            created_at=r["created_at"],
        )
        for r in rows
    ]


@router.get("/{dataset_id}", response_model=DatasetSummary)
def get_dataset(
    dataset_id: int,
    current_user: dict           = Depends(get_current_user),
    conn: sqlite3.Connection     = Depends(get_db),
):
    """
    Tek veri seti meta verisini döndürür.
    Bulunamazsa HTTP 404 döner.
    """
    row = conn.execute(
        """
        SELECT id, name, source, row_count, column_count,
               file_size_bytes, download_status, created_at
        FROM datasets
        WHERE id = ?
        """,
        (dataset_id,),
    ).fetchone()

    if row is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Veri seti bulunamadı: id={dataset_id}",
        )

    return DatasetSummary(
        id=row["id"],
        name=row["name"],
        source=row["source"],
        row_count=row["row_count"],
        column_count=row["column_count"],
        file_size_bytes=row["file_size_bytes"],
        download_status=row["download_status"],
        created_at=row["created_at"],
    )


def _parse_json_field(value: Optional[str]) -> Optional[dict]:
    if not value:
        return None
    try:
        return json.loads(value)
    except (json.JSONDecodeError, TypeError):
        return None


@router.get("/{dataset_id}/profile", response_model=DatasetProfile)
def get_dataset_profile(
    dataset_id: int,
    current_user: dict           = Depends(get_current_user),
    conn: sqlite3.Connection     = Depends(get_db),
):
    """
    Veri setinin profil istatistiklerini döndürür.
    Profil henüz oluşturulmamışsa HTTP 404 döner.
    """
    row = conn.execute(
        """
        SELECT
            dataset_id, numeric_column_count, categorical_column_count,
            total_missing_pct, missing_value_detail,
            target_column, problem_type,
            class_count, class_balance_detail,
            train_row_count, test_row_count,
            numeric_stats, categorical_stats, skewness_detail,
            profile_hash, profiled_at
        FROM dataset_profiles
        WHERE dataset_id = ?
        """,
        (dataset_id,),
    ).fetchone()

    if row is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Profil bulunamadı: dataset_id={dataset_id}",
        )

    return DatasetProfile(
        dataset_id=row["dataset_id"],
        numeric_column_count=row["numeric_column_count"],
        categorical_column_count=row["categorical_column_count"],
        total_missing_pct=row["total_missing_pct"],
        missing_value_detail=_parse_json_field(row["missing_value_detail"]),
        target_column=row["target_column"],
        problem_type=row["problem_type"],
        class_count=row["class_count"],
        class_balance_detail=_parse_json_field(row["class_balance_detail"]),
        train_row_count=row["train_row_count"],
        test_row_count=row["test_row_count"],
        numeric_stats=_parse_json_field(row["numeric_stats"]),
        categorical_stats=_parse_json_field(row["categorical_stats"]),
        skewness_detail=_parse_json_field(row["skewness_detail"]),
        profile_hash=row["profile_hash"],
        profiled_at=row["profiled_at"],
    )
