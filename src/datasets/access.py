"""
Veri seti erişim kuralları (NFR-04 — kullanıcı izolasyonu).

datasets.file_hash UNIQUE olduğundan aynı içeriği yükleyen kullanıcılar aynı
satırı paylaşır; sahiplik bu yüzden dataset_access tablosunda tutulur.

  - Kaynağı openml/uci olan veri setleri herkese açıktır.
  - Diğer tüm kaynaklar (upload) yalnızca erişim kaydı olan kullanıcıya açıktır.
  - Dosya adı kullanıcıya özeldir (dataset_access.display_name); başka bir
    kullanıcının verdiği ad (datasets.name) gösterilmez.
"""

import sqlite3
from typing import Optional

from src.core.utils import utc_now as _utc_now

PRIVATE_DATASET_LABEL = "Özel veri seti"

# Aşağıdaki SQL parçaları sabittir; kullanıcı girdisi içermez.
# Kullanım: FROM datasets d + ACCESS_JOIN_SQL (tek parametre: user_id).
ACCESS_JOIN_SQL = "LEFT JOIN dataset_access da ON da.dataset_id = d.id AND da.user_id = ?"
ACCESSIBLE_SQL = "(d.source IN ('openml', 'uci') OR da.user_id IS NOT NULL)"
VISIBLE_NAME_SQL = (
    "CASE WHEN d.id IS NULL THEN NULL"
    " WHEN da.display_name IS NOT NULL THEN da.display_name"
    " WHEN d.source IN ('openml', 'uci') THEN d.name"
    " WHEN da.user_id IS NOT NULL THEN 'Veri seti #' || d.id"
    f" ELSE '{PRIVATE_DATASET_LABEL}' END"
)


def can_access_dataset(conn: sqlite3.Connection, user_id: int, dataset_id: int) -> bool:
    """Kullanıcı veri setini görebilir/kullanabilir mi? Kayıt yoksa da False döner."""
    row = conn.execute(
        """
        SELECT 1 FROM datasets d
        WHERE d.id = ?
          AND (d.source IN ('openml', 'uci')
               OR EXISTS (SELECT 1 FROM dataset_access da
                           WHERE da.dataset_id = d.id AND da.user_id = ?))
        """,
        (dataset_id, user_id),
    ).fetchone()
    return row is not None


def grant_dataset_access(
    conn: sqlite3.Connection,
    user_id: int,
    dataset_id: int,
    display_name: Optional[str] = None,
) -> None:
    """
    Kullanıcıya erişim verir (idempotent).

    Yalnızca kullanıcının içeriğe sahip olduğu kanıtlandığında (dosyayı
    kendisi yüklediğinde veya açık kaynaktan indirttiğinde) çağrılmalıdır.
    display_name kullanıcının kendi dosya adıdır; ilk verilen ad korunur.
    """
    conn.execute(
        """
        INSERT INTO dataset_access (dataset_id, user_id, display_name, created_at)
        VALUES (?, ?, ?, ?)
        ON CONFLICT (dataset_id, user_id) DO UPDATE
        SET display_name = COALESCE(dataset_access.display_name, excluded.display_name)
        """,
        (dataset_id, user_id, display_name, _utc_now()),
    )
    conn.commit()


def visible_dataset_name(
    conn: sqlite3.Connection, user_id: int, dataset_id: Optional[int]
) -> Optional[str]:
    """Veri setinin bu kullanıcıya gösterilebilecek adı; kayıt yoksa None."""
    row = conn.execute(
        f"SELECT {VISIBLE_NAME_SQL} AS name FROM datasets d {ACCESS_JOIN_SQL} WHERE d.id = ?",
        (user_id, dataset_id),
    ).fetchone()
    return row["name"] if row else None


def redact_retrieval_names(conn: sqlite3.Connection, user_id: int, result: dict) -> dict:
    """
    Saklanan geri çağırma sonucundaki kaynak adlarını bu kullanıcının
    görebileceği adla değiştirir (kayıt anında gerçek ad yazılmış olabilir).
    """
    for exp in result.get("experiences") or []:
        if "source_dataset_name" in exp:
            exp["source_dataset_name"] = (
                visible_dataset_name(conn, user_id, exp.get("source_dataset_id"))
                or PRIVATE_DATASET_LABEL
            )
    nearest = result.get("nearest_below_threshold")
    if nearest and "source_dataset_name" in nearest:
        run = conn.execute(
            "SELECT dataset_id FROM analysis_runs WHERE id = ?", (nearest.get("source_run_id"),)
        ).fetchone()
        nearest["source_dataset_name"] = (
            visible_dataset_name(conn, user_id, run["dataset_id"]) if run else None
        ) or PRIVATE_DATASET_LABEL
    return result
