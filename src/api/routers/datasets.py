"""
Veri seti okuma endpoint'leri.

GET /datasets           — Sistemdeki veri setlerini listeler.
GET /datasets/{id}      — Tek veri seti meta verisi.
GET /datasets/{id}/profile — Profil istatistikleri (kullanıcının kendi son analizinden).
GET /datasets/{id}/preview — Sütunlar, türler, önerilen hedef ve sınırlı önizleme.
GET /datasets/{id}/profile/full — Tüm veri üzerinde genişletilmiş deterministik profil.
POST /datasets/upload       — CSV yükler, doğrular ve kaydeder.

Not (veri paylaşım politikası): OpenML/UCI kaynaklı veri setleri herkese
açıktır. Yüklenen CSV'ler yalnızca erişim kaydı olan kullanıcıya açıktır
(src/datasets/access.py); erişim yoksa var olmayan kayıtla aynı 404 döner.
"""

from __future__ import annotations

import json
import sqlite3
from typing import Optional

import os

from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile, status
from pydantic import BaseModel

from src.api.dependencies import get_current_user, get_db
from src.api.licensing import LICENSE_COLUMNS_SQL, LicenseInfo, license_fields
from src.api.params import DbInt, Offset
from src.datasets.access import (
    ACCESS_JOIN_SQL,
    ACCESSIBLE_SQL,
    VISIBLE_NAME_SQL,
    can_access_dataset,
    grant_dataset_access,
)

router = APIRouter(prefix="/datasets", tags=["datasets"])


# ---------------------------------------------------------------------------
# Pydantic modelleri
# ---------------------------------------------------------------------------

class DatasetSummary(LicenseInfo):
    id:              int
    name:            str
    source:          str
    row_count:       Optional[int] = None
    column_count:    Optional[int] = None
    file_size_bytes: Optional[int] = None
    download_status: str
    created_at:      str
    source_dataset_id: Optional[str] = None
    default_target:    Optional[str] = None
    file_available:    bool = True
    analysis_count:    int = 0


class DatasetUploadResponse(DatasetSummary):
    # Yalnızca kullanıcının zaten erişebildiği aynı içerik için True olur.
    duplicate: bool = False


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
# Erişim denetimli okuma
# ---------------------------------------------------------------------------

# Ad ve tarih kullanıcıya özeldir: aynı içeriği yükleyen ikinci kullanıcı,
# ilk yükleyenin dosya adını veya yükleme zamanını görmez.
_DATASET_SELECT = f"""
    SELECT d.id, {VISIBLE_NAME_SQL} AS name, d.source, d.row_count, d.column_count,
           d.file_size_bytes, d.download_status,
           CASE WHEN d.source IN ('openml', 'uci') THEN d.created_at
                ELSE da.created_at END AS visible_created_at,
           d.source_dataset_id, d.default_target, d.file_path, {LICENSE_COLUMNS_SQL},
           (SELECT COUNT(*) FROM analysis_runs ar
             WHERE ar.dataset_id = d.id AND ar.user_id = ?) AS analysis_count
    FROM datasets d {ACCESS_JOIN_SQL}
    WHERE {ACCESSIBLE_SQL}
"""


def _get_accessible_dataset(conn: sqlite3.Connection, user_id: int, dataset_id: int) -> sqlite3.Row:
    row = conn.execute(
        _DATASET_SELECT + " AND d.id = ?", (user_id, user_id, dataset_id)
    ).fetchone()
    if row is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Veri seti bulunamadı: id={dataset_id}",
        )
    return row


# ---------------------------------------------------------------------------
# Endpoint'ler
# ---------------------------------------------------------------------------

@router.get("", response_model=list[DatasetSummary])
def list_datasets(
    limit:  int = Query(20, ge=1, le=100),
    offset: Offset = 0,
    current_user: dict           = Depends(get_current_user),
    conn: sqlite3.Connection     = Depends(get_db),
):
    """
    Kullanıcının erişebildiği veri setlerini listeler (en yeni önce):
    açık kaynaklı (OpenML/UCI) veri setleri ve kendi yüklemeleri.
    """
    rows = conn.execute(
        _DATASET_SELECT + " ORDER BY visible_created_at DESC, d.id DESC LIMIT ? OFFSET ?",
        (current_user["id"], current_user["id"], limit, offset),
    ).fetchall()

    return [_summary(r) for r in rows]


def _summary(r) -> DatasetSummary:
    from src.workflow.runner import resolve_dataset_path
    return DatasetSummary(
        id=r["id"],
        name=r["name"],
        source=r["source"],
        row_count=r["row_count"],
        column_count=r["column_count"],
        file_size_bytes=r["file_size_bytes"],
        download_status=r["download_status"],
        created_at=r["visible_created_at"],
        source_dataset_id=r["source_dataset_id"],
        default_target=r["default_target"],
        file_available=os.path.isfile(resolve_dataset_path(r["file_path"])),
        analysis_count=r["analysis_count"],
        **license_fields(r),
    )


def _load_dataset_frame(conn: sqlite3.Connection, user_id: int, dataset_id: int):
    import pandas as pd
    from src.profiling.loader import csv_error_message, replace_infinite
    from src.workflow.runner import resolve_dataset_path
    row = _get_accessible_dataset(conn, user_id, dataset_id)
    path = resolve_dataset_path(row["file_path"])
    if not os.path.isfile(path):
        raise HTTPException(status_code=410, detail="Veri seti dosyası artık mevcut değil (geçici dosya).")
    try:
        df = pd.read_csv(path)
    except ValueError as exc:  # ParserError, EmptyDataError, UnicodeDecodeError
        raise HTTPException(status_code=422, detail=csv_error_message(exc))
    return row, replace_infinite(df)


@router.post("/upload", response_model=DatasetUploadResponse, status_code=status.HTTP_201_CREATED)
def upload_dataset(
    file: UploadFile = File(...),
    current_user: dict       = Depends(get_current_user),
    conn: sqlite3.Connection = Depends(get_db),
):
    """
    CSV dosyasını kalıcı olarak saklar, yapısal doğrulamadan geçirir ve kaydeder.

    Aynı içerik daha önce kaydedilmişse ve kullanıcı ona zaten erişebiliyorsa
    `duplicate: true` döner. Erişimi yoksa bildirilmez: başka bir kullanıcının
    aynı dosyayı yüklediği anlaşılmamalıdır.
    """
    from src.agents.validator import ValidationError, validate_csv
    from src.api.routers.analysis import persist_upload
    from src.datasets.repository import save_dataset

    path, digest, original = persist_upload(file)
    try:
        df = validate_csv(path)
    except ValidationError as exc:
        raise HTTPException(status_code=422, detail=f"CSV doğrulama hatası: {exc}")
    existing = conn.execute("SELECT id FROM datasets WHERE file_hash = ?", (digest,)).fetchone()
    duplicate = existing is not None and can_access_dataset(conn, current_user["id"], existing["id"])
    dataset_id = save_dataset(conn, {
        "source": "upload", "name": original, "file_path": path, "file_hash": digest,
        "row_count": len(df), "column_count": len(df.columns),
        "file_size_bytes": os.path.getsize(path), "download_status": "ready",
    })
    grant_dataset_access(conn, current_user["id"], dataset_id, original)
    summary = _summary(_get_accessible_dataset(conn, current_user["id"], dataset_id))
    return DatasetUploadResponse(**summary.model_dump(), duplicate=duplicate)


@router.get("/{dataset_id}/preview")
def preview_dataset(
    dataset_id: DbInt,
    current_user: dict       = Depends(get_current_user),
    conn: sqlite3.Connection = Depends(get_db),
):
    """
    Sütun adları/türleri, eksik oranları, önerilen hedef ve en fazla 10 satır
    önizleme (uzun değerler kısaltılır). Hedef seçimi ve Veri Profili ekranı için.
    """
    row, df = _load_dataset_frame(conn, current_user["id"], dataset_id)
    from src.profiling.extended import _preview
    columns = []
    n = max(len(df), 1)
    for col in df.columns:
        series = df[col]
        columns.append({
            "name": str(col),
            "dtype": str(series.dtype),
            "missing_ratio": round(float(series.isna().mean()), 6),
            "unique_count": int(series.nunique(dropna=True)),
            "numeric": bool(__import__("pandas").api.types.is_numeric_dtype(series)),
            "suggested_task_type": _suggest_task(series) if series.notna().any() else None,
        })
    return {
        "dataset_id": dataset_id,
        "name": row["name"],
        "rows": int(len(df)),
        "columns": columns,
        "default_target": row["default_target"],
        "preview": _preview(df),
        "preview_rows_limit": 10,
        "total_rows": n,
    }


def _suggest_task(series) -> str:
    import pandas as pd
    s = series.dropna()
    if not pd.api.types.is_numeric_dtype(s):
        return "classification"
    return "classification" if s.nunique() <= 2 else "regression"


@router.get("/{dataset_id}/profile/full")
def full_profile(
    dataset_id: DbInt,
    target: Optional[str] = Query(None, max_length=200),
    task_type: Optional[str] = Query(None, pattern="^(classification|regression)$"),
    current_user: dict       = Depends(get_current_user),
    conn: sqlite3.Connection = Depends(get_db),
):
    """
    TÜM veri üzerinde deterministik genişletilmiş profil (yalnızca görüntüleme).
    Model seçiminde kullanılan profil, analiz sırasında yalnızca eğitim
    bölümünden ayrıca hesaplanır (sızıntı önleme).
    """
    from src.agents.analysis_agent import AnalysisAgent, AnalysisError
    from src.profiling.extended import build_extended_profile

    row, df = _load_dataset_frame(conn, current_user["id"], dataset_id)
    target = target or row["default_target"]
    if not target:
        raise HTTPException(status_code=422, detail="Hedef sütun belirtilmeli (target).")
    try:
        resolved, source = AnalysisAgent().resolve_task_type(df, target, task_type)
    except AnalysisError as exc:
        raise HTTPException(status_code=422, detail=str(exc))
    profile = build_extended_profile(df, target, resolved, scope="full_dataset")
    profile["task_type_source"] = source
    profile["dataset"] = {"id": dataset_id, "name": row["name"]}
    return profile


@router.get("/{dataset_id}", response_model=DatasetSummary)
def get_dataset(
    dataset_id: DbInt,
    current_user: dict           = Depends(get_current_user),
    conn: sqlite3.Connection     = Depends(get_db),
):
    """
    Tek veri seti meta verisini döndürür.
    Bulunamazsa HTTP 404 döner.
    """
    return _summary(_get_accessible_dataset(conn, current_user["id"], dataset_id))


def _profile_from_run(dataset_id: int, run: sqlite3.Row) -> DatasetProfile:
    """Çalıştırmada saklanan genişletilmiş profilden (eğitim bölümü) özet profil üretir."""
    from src.core.hashing import compute_profile_hash
    from src.datasets.repository import build_profile_summary

    extended = json.loads(run["extended_profile"])
    details  = extended["column_details"]
    target   = extended["target"]
    rows     = extended["rows"]
    # dtype'ı bool olan sütun kategoriktir; 0/1 sayısal sütun sayısaldır ama istatistiği saklanmaz.
    numeric = [c for c, d in details.items()
               if d["kind"] == "numeric" or (d["kind"] == "boolean" and d["dtype"] != "bool")]
    with_stats = [c for c in numeric if details[c]["kind"] == "numeric"]
    categorical = [c for c, d in details.items() if c not in numeric and not d["dtype"].startswith("datetime")]
    missing = {c: d["missing_count"] / rows * 100 for c, d in details.items()}
    missing[target["name"]] = target["missing_count"] / rows * 100
    summary = build_profile_summary(
        {"column_types": {"numeric": numeric, "categorical": categorical},
         "missing_values": {c: {"missing_percent": p} for c, p in missing.items()}},
        run["task_type"],
    )
    return DatasetProfile(
        dataset_id=dataset_id,
        numeric_column_count=summary["numeric_column_count"],
        categorical_column_count=summary["categorical_column_count"],
        total_missing_pct=summary["total_missing_pct"],
        missing_value_detail=missing,
        target_column=target["name"],
        problem_type=run["task_type"],
        class_count=target.get("class_count"),
        train_row_count=rows,
        test_row_count=(extended.get("preparation") or {}).get("test_rows"),
        numeric_stats={c: {k: details[c].get(k) for k in ("mean", "std", "skewness")} for c in with_stats},
        skewness_detail={c: details[c].get("skewness") for c in with_stats},
        profile_hash=compute_profile_hash(summary),
        profiled_at=run["started_at"],
    )


@router.get("/{dataset_id}/profile", response_model=DatasetProfile)
def get_dataset_profile(
    dataset_id: DbInt,
    current_user: dict           = Depends(get_current_user),
    conn: sqlite3.Connection     = Depends(get_db),
):
    """
    Kullanıcının bu veri setindeki son analizinin profil istatistiklerini döndürür.

    dataset_profiles veri seti başına tektir ve ilk analizin hedefini taşır; aynı
    içeriği yükleyen başka kullanıcıya gösterilmemesi için burada okunmaz.
    Kullanıcının profillenmiş analizi yoksa HTTP 404 döner.
    """
    _get_accessible_dataset(conn, current_user["id"], dataset_id)
    run = conn.execute(
        """
        SELECT task_type, extended_profile, started_at FROM analysis_runs
        WHERE dataset_id = ? AND user_id = ?
          AND extended_profile IS NOT NULL AND task_type IS NOT NULL
        ORDER BY id DESC LIMIT 1
        """,
        (dataset_id, current_user["id"]),
    ).fetchone()
    if run is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Profil bulunamadı: dataset_id={dataset_id}",
        )
    return _profile_from_run(dataset_id, run)
