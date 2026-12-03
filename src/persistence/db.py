"""
SQLite bağlantı yönetimi ve veritabanı başlatma.

Hiçbir domain modülüne bağımlı değildir; yalnızca standart kütüphane kullanır.
"""

import sqlite3
from contextlib import contextmanager
from pathlib import Path

_SCHEMA_PATH = (
    Path(__file__).parent.parent.parent / "docs" / "database" / "schema.sql"
)

_SYSTEM_USER_ID = 1
_SYSTEM_USER_EMAIL = "system@local"


def _run_migrations(conn: sqlite3.Connection) -> None:
    """
    Mevcut veritabanına gerekli sütunları ekler (backward compat).
    PRAGMA table_info ile varlık kontrolü yapar; yoksa ALTER TABLE uygular.
    """
    column_migrations = [
        # AI-03: LLM bütçe sütunları
        ("analysis_runs",    "max_llm_calls",        "INTEGER NOT NULL DEFAULT 15"),
        ("analysis_reports", "total_provider_calls", "INTEGER NOT NULL DEFAULT 0"),
        ("analysis_reports", "termination_reason",   "TEXT"),
    ]
    for table, column, definition in column_migrations:
        existing = {row[1] for row in conn.execute(f"PRAGMA table_info({table})")}
        if column not in existing:
            conn.execute(f"ALTER TABLE {table} ADD COLUMN {column} {definition}")

    # BE-02: async_jobs tablosu — schema.sql'de CREATE IF NOT EXISTS ile yönetilir.
    # Eski veritabanları için tablo yoksa elle oluştur.
    tables = {row[0] for row in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    if "async_jobs" not in tables:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS async_jobs (
                job_id          TEXT    PRIMARY KEY,
                user_id         INTEGER NOT NULL REFERENCES users (id),
                run_id          INTEGER REFERENCES analysis_runs (id),
                status          TEXT    NOT NULL DEFAULT 'running'
                                CHECK (status IN ('running','completed','failed','interrupted')),
                current_stage   TEXT,
                error_message   TEXT,
                termination_reason TEXT,
                created_at      TEXT    NOT NULL DEFAULT (datetime('now')),
                started_at      TEXT,
                completed_at    TEXT
            )
        """)
        conn.execute("CREATE INDEX IF NOT EXISTS idx_async_jobs_user   ON async_jobs (user_id)")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_async_jobs_status ON async_jobs (status)")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_async_jobs_run    ON async_jobs (run_id)")

    conn.commit()


def init_db(db_path: str) -> sqlite3.Connection:
    """
    Veritabanı bağlantısı açar, şemayı uygular ve bağlantıyı döndürür.

    İdempotent: CREATE TABLE IF NOT EXISTS kullanıldığından
    mevcut veritabanına tekrar çağrılmak güvenlidir.
    """
    conn = sqlite3.connect(db_path, check_same_thread=False)
    conn.row_factory = sqlite3.Row

    # foreign_keys: bağlantı başına ayarlanmalıdır.
    conn.execute("PRAGMA foreign_keys = ON")

    schema_sql = _SCHEMA_PATH.read_text(encoding="utf-8")
    conn.executescript(schema_sql)

    # executescript implicit COMMIT yapar; foreign_keys'i yenile.
    conn.execute("PRAGMA foreign_keys = ON")

    # Mevcut veritabanlarına AI-03 sütunlarını ekle.
    _run_migrations(conn)

    # FR-01 tamamlanana kadar sistem kullanıcısını hazır tut.
    conn.execute(
        "INSERT OR IGNORE INTO users (id, email, password_hash)"
        " VALUES (?, ?, ?)",
        (_SYSTEM_USER_ID, _SYSTEM_USER_EMAIL, "N/A"),
    )
    conn.commit()
    return conn


@contextmanager
def get_connection(db_path: str):
    """
    Bağlam yöneticisi: hata durumunda rollback, normal çıkışta commit yapar.
    """
    conn = init_db(db_path)
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()
