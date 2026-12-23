"""
SQLite bağlantı yönetimi ve veritabanı başlatma.

Hiçbir domain modülüne bağımlı değildir; yalnızca standart kütüphane kullanır.
"""

import json
import sqlite3
from contextlib import contextmanager
from pathlib import Path

_SCHEMA_PATH = (
    Path(__file__).parent.parent.parent / "docs" / "database" / "schema.sql"
)

_SYSTEM_USER_ID = 1
_SYSTEM_USER_EMAIL = "system@local"

# PRAGMA user_version: dataset_access geriye dönük doldurması yapıldı.
_ACCESS_SCHEMA_VERSION = 1
# datasets.source_url geriye dönük doldurması yapıldı (lisans 'unknown' kalır).
_LICENSE_SCHEMA_VERSION = 2


_COLUMN_MIGRATIONS = [
    # AI-03: LLM bütçe sütunları
    ("analysis_runs",    "max_llm_calls",        "INTEGER NOT NULL DEFAULT 15"),
    ("analysis_reports", "total_provider_calls", "INTEGER NOT NULL DEFAULT 0"),
    ("analysis_reports", "termination_reason",   "TEXT"),
    # Workflow / ajan entegrasyonu (demo hazırlığı) — mevcut veriler korunur.
    ("evaluation_attempts", "decision_source",   "TEXT"),
    ("evaluation_attempts", "rationale",         "TEXT"),
    ("evaluation_attempts", "feedback_json",     "TEXT"),
    ("evaluation_attempts", "metrics_json",      "TEXT"),
    ("analysis_runs",    "job_id",               "TEXT"),
    ("analysis_runs",    "target_column",        "TEXT"),
    ("analysis_runs",    "task_type",            "TEXT"),
    ("analysis_runs",    "extended_profile",     "TEXT"),
    ("analysis_runs",    "llm_mode",             "TEXT"),
    ("analysis_runs",    "protocol_json",        "TEXT"),
    ("analysis_runs",    "termination_reason",   "TEXT"),
    ("datasets",         "default_target",       "TEXT"),
    ("datasets",         "license",              "TEXT"),
    ("datasets",         "license_status",
     "TEXT NOT NULL DEFAULT 'unknown' CHECK (license_status IN ('known', 'unknown'))"),
    ("datasets",         "license_source",       "TEXT"),
    ("datasets",         "source_url",           "TEXT"),
]

# Birleşik iş akışı alanları (async_jobs genişletmesi).
_JOB_COLUMNS = [
    ("job_type",       "TEXT NOT NULL DEFAULT 'analysis'"),
    ("current_agent",  "TEXT"),
    ("experiment_mode", "TEXT"),
    ("dataset_id",     "INTEGER"),
    ("request_json",   "TEXT"),
    ("research_json",  "TEXT"),
    ("result_json",    "TEXT"),
    ("llm_calls_used", "INTEGER NOT NULL DEFAULT 0"),
    ("attempt_count",  "INTEGER NOT NULL DEFAULT 0"),
    ("updated_at",     "TEXT"),
]


def _missing_columns(conn: sqlite3.Connection) -> list[tuple[str, str, str]]:
    """Şemada olması gereken ancak veritabanında bulunmayan sütunlar."""
    wanted = _COLUMN_MIGRATIONS + [("async_jobs", c, d) for c, d in _JOB_COLUMNS]
    existing = {
        table: {row[1] for row in conn.execute(f"PRAGMA table_info({table})")}
        for table in {w[0] for w in wanted}
    }
    return [w for w in wanted if w[1] not in existing[w[0]]]


def _run_migrations(conn: sqlite3.Connection) -> None:
    """
    Mevcut veritabanına gerekli sütunları ekler (backward compat).
    PRAGMA table_info ile varlık kontrolü yapar; yoksa ALTER TABLE uygular.
    Eşzamanlı ilk açılışlarda sütun iki kez eklenmesin diye yazma kilidi alınır.
    """
    if not _missing_columns(conn):
        return

    conn.execute("BEGIN IMMEDIATE")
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

    for table, column, definition in _missing_columns(conn):
        conn.execute(f"ALTER TABLE {table} ADD COLUMN {column} {definition}")

    conn.commit()


def _backfill_dataset_access(conn: sqlite3.Connection) -> None:
    """
    Eski yüklemelerin erişim kayıtlarını BİR KEZ doldurur (user_version 0 → 1).

    Erişim analysis_runs.user_id ve async_jobs.user_id üzerinden belirlenir.
    Hiçbir çalıştırması olmayan yüklemelerin sahibi bilinemez; kapalı kalırlar.
    Hiçbir satır silinmez veya değiştirilmez.
    """
    if conn.execute("PRAGMA user_version").fetchone()[0] >= _ACCESS_SCHEMA_VERSION:
        return

    conn.execute("BEGIN IMMEDIATE")
    try:
        # Kilidi beklerken başka bir bağlantı tamamlamış olabilir.
        if conn.execute("PRAGMA user_version").fetchone()[0] >= _ACCESS_SCHEMA_VERSION:
            conn.rollback()
            return
        upload_names: dict[tuple, str] = {}
        for job in conn.execute(
            "SELECT dataset_id, user_id, request_json FROM async_jobs "
            "WHERE job_type = 'upload_analysis' AND dataset_id IS NOT NULL ORDER BY created_at"
        ):
            try:
                name = json.loads(job[2] or "{}").get("upload_name")
            except (json.JSONDecodeError, AttributeError):
                name = None
            if name:
                upload_names.setdefault((job[0], job[1]), name)
        rows = conn.execute(
            """
            SELECT d.id, x.user_id, d.name, MIN(x.used_at)
            FROM (
                SELECT dataset_id, user_id, started_at AS used_at FROM analysis_runs
                UNION ALL
                SELECT dataset_id, user_id, created_at FROM async_jobs WHERE dataset_id IS NOT NULL
            ) x
            JOIN datasets d ON d.id = x.dataset_id
            WHERE d.source NOT IN ('openml', 'uci')
            GROUP BY d.id, x.user_id
            """
        ).fetchall()
        conn.executemany(
            "INSERT OR IGNORE INTO dataset_access (dataset_id, user_id, display_name, created_at) "
            "VALUES (?, ?, ?, ?)",
            [(r[0], r[1], upload_names.get((r[0], r[1]), r[2]), r[3]) for r in rows],
        )
        conn.execute(f"PRAGMA user_version = {_ACCESS_SCHEMA_VERSION}")
        conn.commit()
    except Exception:
        conn.rollback()
        raise


def _backfill_source_urls(conn: sqlite3.Connection) -> None:
    """
    Eski OpenML/UCI kayıtlarının kaynak sayfası adresini BİR KEZ doldurur (user_version 1 → 2).

    Adres kayıtlı kaynak kimliğinden türetilir. Lisans kaynağa sorulmadan
    bilinemeyeceği için 'unknown' bırakılır.
    """
    if conn.execute("PRAGMA user_version").fetchone()[0] >= _LICENSE_SCHEMA_VERSION:
        return

    conn.execute("BEGIN IMMEDIATE")
    try:
        # Kilidi beklerken başka bir bağlantı tamamlamış olabilir.
        if conn.execute("PRAGMA user_version").fetchone()[0] < _LICENSE_SCHEMA_VERSION:
            conn.execute(
                """
                UPDATE datasets SET source_url =
                    CASE source WHEN 'openml' THEN 'https://www.openml.org/d/'
                                ELSE 'https://archive.ics.uci.edu/dataset/' END || source_dataset_id
                WHERE source IN ('openml', 'uci') AND source_url IS NULL
                  AND source_dataset_id <> '' AND source_dataset_id NOT GLOB '*[^0-9]*'
                """
            )
            conn.execute(f"PRAGMA user_version = {_LICENSE_SCHEMA_VERSION}")
        conn.commit()
    except Exception:
        conn.rollback()
        raise


def init_db(db_path: str) -> sqlite3.Connection:
    """
    Veritabanı bağlantısı açar, şemayı uygular ve bağlantıyı döndürür.

    İdempotent: CREATE TABLE IF NOT EXISTS kullanıldığından
    mevcut veritabanına tekrar çağrılmak güvenlidir.
    """
    conn = sqlite3.connect(db_path, check_same_thread=False, timeout=30)
    conn.row_factory = sqlite3.Row
    # Arka plan iş akışı ve API istekleri aynı DB'ye eşzamanlı erişir.
    conn.execute("PRAGMA busy_timeout = 30000")

    # foreign_keys: bağlantı başına ayarlanmalıdır.
    conn.execute("PRAGMA foreign_keys = ON")

    schema_sql = _SCHEMA_PATH.read_text(encoding="utf-8")
    conn.executescript(schema_sql)

    # executescript implicit COMMIT yapar; foreign_keys'i yenile.
    conn.execute("PRAGMA foreign_keys = ON")

    # Mevcut veritabanlarına AI-03 sütunlarını ekle.
    _run_migrations(conn)
    _backfill_dataset_access(conn)
    _backfill_source_urls(conn)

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
