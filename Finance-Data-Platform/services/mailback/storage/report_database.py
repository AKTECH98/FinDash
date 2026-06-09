"""SQLite store for CAMS/KFintech report metadata (normalized tables + reports VIEW)."""

from __future__ import annotations

import os
import sqlite3
import threading
from types import TracebackType

from services.mailback.config import FILE_ORIGIN_KFINTECH, MAX_DOWNLOAD_RETRIES, SCHEMA_PATH
from services.mailback.storage import status as dl_status
from services.mailback.storage.metadata_normalize import report_no_from_filename

REPORTS_VIEW_SQL = """
CREATE VIEW reports AS
SELECT
    m.id,
    m.message_id,
    m.subject,
    rm.broker_code AS distributor_email,
    rm.broker_code,
    rm.download_url,
    rm.file_size,
    rm.request_status,
    rm.from_date,
    rm.to_date,
    rm.funds,
    rm.file_type,
    rm.report_no,
    rm.report_title,
    rm.report_request_no,
    rm.dispatch_date_time,
    m.file_origin,
    m.download_status,
    m.download_error,
    m.download_attempts,
    m.downloaded_at,
    (SELECT mf.local_path FROM message_files mf
     WHERE mf.message_id = m.message_id AND mf.file_role = 'zip'
     LIMIT 1) AS zip_path,
    (SELECT GROUP_CONCAT(mf.local_path, ',')
     FROM message_files mf
     WHERE mf.message_id = m.message_id AND mf.file_role = 'extracted'
     ORDER BY mf.filename) AS extracted_path,
    (SELECT GROUP_CONCAT(mf.local_path, ',')
     FROM message_files mf
     WHERE mf.message_id = m.message_id
     ORDER BY mf.file_role, mf.filename) AS downloaded_paths,
    m.mail_received_at,
    m.gmail_message_id,
    m.gmail_thread_id,
    m.rfc822_message_id,
    m.gmail_sender,
    m.gmail_to,
    m.snippet,
    m.deleted,
    m.created_at,
    m.updated_at
FROM messages m
LEFT JOIN report_metadata rm ON rm.message_id = m.message_id
"""

V_LOCAL_EMAIL_FILES_VIEW_SQL = """
CREATE VIEW v_local_email_files AS
SELECT
    r.message_id,
    r.subject,
    r.mail_received_at,
    r.distributor_email,
    r.gmail_sender,
    r.gmail_to,
    r.file_origin,
    r.download_status,
    r.deleted,
    r.report_no,
    mf.filename,
    mf.local_path AS file_local_path,
    CASE WHEN mf.file_role = 'extracted' THEN mf.local_path ELSE NULL END AS file_extracted_path,
    r.download_status AS file_download_status
FROM reports r
JOIN message_files mf ON mf.message_id = r.message_id
WHERE r.deleted = 0
  AND mf.local_path IS NOT NULL
  AND mf.local_path != ''
"""

V_RUN_MESSAGE_DETAIL_VIEW_SQL = """
CREATE VIEW v_run_message_detail AS
SELECT
    rm.run_id,
    rm.message_id,
    rm.eligible,
    rm.reason,
    rm.files_queued,
    rm.downloaded_new,
    rm.skipped_s3,
    rm.failed,
    m.subject,
    m.mail_received_at,
    m.gmail_sender,
    m.gmail_to,
    m.file_origin,
    m.download_status,
    meta.broker_code AS distributor_email,
    meta.broker_code,
    meta.report_no
FROM run_messages rm
JOIN messages m ON m.message_id = rm.message_id
LEFT JOIN report_metadata meta ON meta.message_id = rm.message_id
"""

PHASE3_TABLES_SQL = """
CREATE TABLE IF NOT EXISTS pipeline_runs (
    run_id TEXT PRIMARY KEY,
    source TEXT,
    started_at TEXT,
    finished_at TEXT,
    status TEXT,
    search_window TEXT,
    total_scanned INTEGER DEFAULT 0,
    total_downloaded INTEGER DEFAULT 0,
    total_skipped INTEGER DEFAULT 0,
    total_failed INTEGER DEFAULT 0,
    error_type TEXT,
    error_message TEXT,
    created_at TEXT DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS run_messages (
    run_id TEXT NOT NULL,
    message_id TEXT NOT NULL,
    eligible INTEGER NOT NULL DEFAULT 0,
    reason TEXT,
    files_queued INTEGER NOT NULL DEFAULT 0,
    downloaded_new INTEGER NOT NULL DEFAULT 0,
    skipped_s3 INTEGER NOT NULL DEFAULT 0,
    failed INTEGER NOT NULL DEFAULT 0,
    PRIMARY KEY (run_id, message_id),
    FOREIGN KEY (run_id) REFERENCES pipeline_runs(run_id),
    FOREIGN KEY (message_id) REFERENCES messages(message_id)
);

CREATE TABLE IF NOT EXISTS run_files (
    run_id TEXT NOT NULL,
    message_id TEXT NOT NULL,
    source_name TEXT NOT NULL,
    outcome TEXT NOT NULL,
    PRIMARY KEY (run_id, message_id, source_name),
    FOREIGN KEY (run_id) REFERENCES pipeline_runs(run_id),
    FOREIGN KEY (message_id) REFERENCES messages(message_id)
);
"""

PHASE2_TABLES_SQL = """
CREATE TABLE IF NOT EXISTS messages (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    message_id TEXT NOT NULL UNIQUE,
    subject TEXT,
    mail_received_at TEXT,
    gmail_message_id TEXT,
    gmail_thread_id TEXT,
    rfc822_message_id TEXT,
    gmail_sender TEXT,
    gmail_to TEXT,
    snippet TEXT,
    file_origin TEXT,
    download_status TEXT NOT NULL DEFAULT 'pending',
    download_error TEXT,
    download_attempts INTEGER NOT NULL DEFAULT 0,
    downloaded_at TEXT,
    deleted INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL DEFAULT (datetime('now')),
    updated_at TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS report_metadata (
    message_id TEXT PRIMARY KEY,
    download_url TEXT,
    file_size TEXT,
    request_status TEXT,
    from_date TEXT,
    to_date TEXT,
    funds TEXT,
    file_type TEXT,
    report_no TEXT,
    report_title TEXT,
    report_request_no TEXT,
    dispatch_date_time TEXT,
    broker_code TEXT,
    created_at TEXT NOT NULL DEFAULT (datetime('now')),
    updated_at TEXT NOT NULL DEFAULT (datetime('now')),
    FOREIGN KEY (message_id) REFERENCES messages(message_id)
);

CREATE TABLE IF NOT EXISTS message_files (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    message_id TEXT NOT NULL,
    filename TEXT NOT NULL,
    local_path TEXT NOT NULL,
    file_role TEXT NOT NULL,
    created_at TEXT NOT NULL DEFAULT (datetime('now')),
    updated_at TEXT NOT NULL DEFAULT (datetime('now')),
    UNIQUE(message_id, filename),
    FOREIGN KEY (message_id) REFERENCES messages(message_id)
);
"""


def _load_schema() -> str:
    if not os.path.exists(SCHEMA_PATH):
        raise FileNotFoundError(f"Schema file not found: {SCHEMA_PATH}")
    with open(SCHEMA_PATH, encoding="utf-8") as f:
        return f.read()


def _sqlite_object_type(conn: sqlite3.Connection, name: str) -> str | None:
    row = conn.execute(
        "SELECT type FROM sqlite_master WHERE name = ?",
        (name,),
    ).fetchone()
    return row[0] if row else None


def _tables(conn: sqlite3.Connection) -> set[str]:
    return {
        row[0]
        for row in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")
    }


def _normalize_rel_path(path: str | None) -> str:
    return (path or "").strip().replace("\\", "/")


def _split_csv_paths(value: str | None) -> list[str]:
    out: list[str] = []
    for part in (value or "").split(","):
        p = _normalize_rel_path(part)
        if p and p not in out:
            out.append(p)
    return out


def _ensure_phase2_tables(conn: sqlite3.Connection) -> None:
    conn.executescript(PHASE2_TABLES_SQL)


def _ensure_phase3_tables(conn: sqlite3.Connection) -> None:
    conn.executescript(PHASE3_TABLES_SQL)


def _ensure_report_metadata_broker_code(conn: sqlite3.Connection) -> None:
    """Add report_metadata.broker_code for post-extract broker/agent identity."""
    if "report_metadata" not in _tables(conn):
        return
    columns = {row[1] for row in conn.execute("PRAGMA table_info(report_metadata)")}
    if "broker_code" not in columns:
        conn.execute("ALTER TABLE report_metadata ADD COLUMN broker_code TEXT")
    conn.execute(
        "CREATE INDEX IF NOT EXISTS idx_report_metadata_broker_code "
        "ON report_metadata(broker_code)"
    )


def _drop_report_metadata_distributor_email(conn: sqlite3.Connection) -> None:
    """Remove legacy report_metadata.distributor_email; distributor identity is messages.gmail_to."""
    if "report_metadata" not in _tables(conn):
        return
    columns = {row[1] for row in conn.execute("PRAGMA table_info(report_metadata)")}
    if "distributor_email" not in columns:
        return

    conn.execute("DROP VIEW IF EXISTS v_run_message_detail")
    conn.execute("DROP VIEW IF EXISTS v_local_email_files")
    conn.execute("DROP VIEW IF EXISTS reports")
    conn.execute("DROP TABLE IF EXISTS report_metadata_new")

    conn.execute(
        """
        CREATE TABLE report_metadata_new (
            message_id TEXT PRIMARY KEY,
            download_url TEXT,
            file_size TEXT,
            request_status TEXT,
            from_date TEXT,
            to_date TEXT,
            funds TEXT,
            file_type TEXT,
            report_no TEXT,
            report_title TEXT,
            report_request_no TEXT,
            dispatch_date_time TEXT,
            created_at TEXT NOT NULL DEFAULT (datetime('now')),
            updated_at TEXT NOT NULL DEFAULT (datetime('now')),
            FOREIGN KEY (message_id) REFERENCES messages(message_id)
        )
        """
    )
    conn.execute(
        """
        INSERT INTO report_metadata_new (
            message_id, download_url, file_size, request_status,
            from_date, to_date, funds, file_type, report_no, report_title,
            report_request_no, dispatch_date_time, created_at, updated_at
        )
        SELECT
            message_id, download_url, file_size, request_status,
            from_date, to_date, funds, file_type, report_no, report_title,
            report_request_no, dispatch_date_time, created_at, updated_at
        FROM report_metadata
        """
    )
    conn.execute("DROP TABLE report_metadata")
    conn.execute("ALTER TABLE report_metadata_new RENAME TO report_metadata")


def _refresh_reports_views(conn: sqlite3.Connection) -> None:
    conn.execute("DROP VIEW IF EXISTS v_run_message_detail")
    conn.execute("DROP VIEW IF EXISTS v_local_email_files")
    if "messages" not in _tables(conn):
        return
    conn.execute("DROP VIEW IF EXISTS reports")
    conn.execute(REPORTS_VIEW_SQL)
    conn.execute(V_LOCAL_EMAIL_FILES_VIEW_SQL)
    if "run_messages" in _tables(conn):
        conn.execute(V_RUN_MESSAGE_DETAIL_VIEW_SQL)


def apply_reports_migrations(conn: sqlite3.Connection) -> None:
    """Apply incremental migrations to an open reports.db connection."""
    prior_factory = conn.row_factory
    conn.row_factory = sqlite3.Row
    try:
        _apply_reports_migrations(conn)
    finally:
        conn.row_factory = prior_factory


def _backfill_kfintech_report_no_conn(conn: sqlite3.Connection) -> int:
    """Fill empty KFintech report_no from MFSD### prefix in extracted filenames."""
    rows = conn.execute(
        """
        SELECT rm.message_id, mf.filename
        FROM report_metadata rm
        JOIN messages m ON m.message_id = rm.message_id
        JOIN message_files mf ON mf.message_id = rm.message_id
        WHERE m.file_origin = ?
          AND mf.file_role = 'extracted'
          AND (rm.report_no IS NULL OR TRIM(rm.report_no) = '')
        ORDER BY rm.message_id, mf.filename
        """,
        (FILE_ORIGIN_KFINTECH,),
    ).fetchall()
    updated = 0
    seen: set[str] = set()
    for row in rows:
        message_id = row["message_id"]
        if message_id in seen:
            continue
        report_no = report_no_from_filename(row["filename"])
        if not report_no:
            continue
        conn.execute(
            """
            UPDATE report_metadata
            SET report_no = ?, updated_at = datetime('now')
            WHERE message_id = ?
            """,
            (report_no, message_id),
        )
        seen.add(message_id)
        updated += 1
    return updated


def _migrate_mailback_mirror_to_phase3(conn: sqlite3.Connection) -> None:
    """One-time migration from mailback_* mirror tables to Phase 3 junction tables."""
    tables = _tables(conn)
    if "mailback_runs" not in tables:
        return

    _ensure_phase3_tables(conn)

    conn.execute(
        """
        INSERT OR IGNORE INTO pipeline_runs (
            run_id, source, started_at, finished_at, status, search_window,
            total_scanned, total_downloaded, total_skipped, total_failed,
            error_type, error_message, created_at
        )
        SELECT
            run_id, source, started_at, finished_at, status, '',
            total_scanned, total_downloaded, total_skipped, total_failed,
            error_type, error_message, created_at
        FROM mailback_runs
        WHERE run_id != 'local_reports'
        """
    )

    if "mailback_emails" in tables:
        conn.execute(
            """
            INSERT OR IGNORE INTO run_messages (
                run_id, message_id, eligible, reason,
                files_queued, downloaded_new, skipped_s3, failed
            )
            SELECT
                run_id,
                message_id,
                CASE WHEN LOWER(COALESCE(status, '')) = 'no_content' THEN 0 ELSE 1 END,
                COALESCE(NULLIF(TRIM(skip_reason), ''), NULLIF(TRIM(classification), ''), 'unknown'),
                0, 0, 0, 0
            FROM mailback_emails
            WHERE run_id != 'local_reports'
              AND message_id IS NOT NULL AND TRIM(message_id) != ''
              AND message_id IN (SELECT message_id FROM messages)
            """
        )

    if "mailback_files" in tables:
        conn.execute(
            """
            INSERT OR IGNORE INTO run_files (run_id, message_id, source_name, outcome)
            SELECT
                run_id,
                message_id,
                filename,
                CASE LOWER(COALESCE(download_status, ''))
                    WHEN 'downloaded' THEN 'downloaded'
                    WHEN 'extracted' THEN 'downloaded'
                    WHEN 'skipped' THEN 'skipped_s3'
                    WHEN 'failed' THEN 'failed'
                    ELSE 'pending'
                END
            FROM mailback_files
            WHERE run_id != 'local_reports'
              AND message_id IS NOT NULL AND TRIM(message_id) != ''
              AND filename IS NOT NULL AND TRIM(filename) != ''
              AND message_id IN (SELECT message_id FROM messages)
            """
        )

    conn.execute("DROP TABLE IF EXISTS mailback_files")
    conn.execute("DROP TABLE IF EXISTS mailback_emails")
    conn.execute("DROP TABLE IF EXISTS mailback_runs")


def _apply_reports_migrations(conn: sqlite3.Connection) -> None:
    tables = _tables(conn)

    conn.execute("DROP INDEX IF EXISTS idx_email_review_actions_status")
    conn.execute("DROP TABLE IF EXISTS email_review_actions")

    if "report_files" in tables:
        conn.execute("DROP TABLE IF EXISTS report_files")

    if "messages" in tables:
        message_columns = {
            row[1] for row in conn.execute("PRAGMA table_info(messages)")
        }
        if "gmail_to" not in message_columns:
            conn.execute("ALTER TABLE messages ADD COLUMN gmail_to TEXT")

    conn.execute("DROP TABLE IF EXISTS reports_legacy")
    _ensure_phase2_tables(conn)
    _migrate_mailback_mirror_to_phase3(conn)
    _ensure_phase3_tables(conn)

    conn.execute(
        "CREATE INDEX IF NOT EXISTS idx_messages_deleted_status "
        "ON messages(deleted, download_status)"
    )
    conn.execute(
        "CREATE INDEX IF NOT EXISTS idx_messages_file_origin "
        "ON messages(file_origin)"
    )
    conn.execute(
        "CREATE INDEX IF NOT EXISTS idx_messages_mail_received_at "
        "ON messages(mail_received_at)"
    )
    conn.execute(
        "CREATE INDEX IF NOT EXISTS idx_messages_gmail_to "
        "ON messages(gmail_to)"
    )
    conn.execute(
        "CREATE INDEX IF NOT EXISTS idx_message_files_message_id "
        "ON message_files(message_id)"
    )
    conn.execute(
        "CREATE INDEX IF NOT EXISTS idx_message_files_local_path "
        "ON message_files(local_path)"
    )
    conn.execute(
        "CREATE INDEX IF NOT EXISTS idx_pipeline_runs_source "
        "ON pipeline_runs(source)"
    )
    conn.execute(
        "CREATE INDEX IF NOT EXISTS idx_run_messages_run_id "
        "ON run_messages(run_id)"
    )
    conn.execute(
        "CREATE INDEX IF NOT EXISTS idx_run_messages_message_id "
        "ON run_messages(message_id)"
    )
    conn.execute(
        "CREATE INDEX IF NOT EXISTS idx_run_files_run_id "
        "ON run_files(run_id)"
    )
    conn.execute(
        "CREATE INDEX IF NOT EXISTS idx_run_files_message_id "
        "ON run_files(message_id)"
    )

    _drop_report_metadata_distributor_email(conn)
    _ensure_report_metadata_broker_code(conn)
    _refresh_reports_views(conn)
    if "messages" in _tables(conn) and "message_files" in _tables(conn):
        _backfill_kfintech_report_no_conn(conn)
    conn.commit()

    if "messages" in _tables(conn):
        conn.execute(
            """
            UPDATE messages
            SET download_status = ?,
                downloaded_at = COALESCE(downloaded_at, updated_at)
            WHERE deleted = 0
              AND download_status = ?
              AND message_id IN (
                  SELECT message_id FROM message_files
                  WHERE file_role = 'zip'
                    AND local_path IS NOT NULL AND TRIM(local_path) != ''
              )
              AND message_id IN (
                  SELECT message_id FROM message_files
                  WHERE file_role = 'extracted'
                    AND local_path IS NOT NULL AND TRIM(local_path) != ''
              )
            """,
            (dl_status.DOWNLOADED, dl_status.PENDING),
        )
        conn.commit()


def ensure_reports_schema(db_path: str | os.PathLike[str] | None = None) -> None:
    """Ensure reports.db has current columns (safe for dashboard read paths)."""
    from services.mailback.config import DB_PATH

    path = os.fspath(db_path or DB_PATH)
    if not os.path.isfile(path):
        return
    conn = sqlite3.connect(path, check_same_thread=False)
    try:
        apply_reports_migrations(conn)
    finally:
        conn.close()


class ReportDB:
    """Thread-safe SQLite store for one row per Gmail message."""

    def __init__(self, db_path: str):
        self.db_path = db_path
        self._lock = threading.Lock()
        os.makedirs(os.path.dirname(db_path) or ".", exist_ok=True)
        self._conn = sqlite3.connect(db_path, check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        self._conn.execute("PRAGMA journal_mode=WAL")
        with self._lock:
            self._conn.executescript(_load_schema())
            self._conn.commit()
            self._migrate()

    def __enter__(self) -> ReportDB:
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        tb: TracebackType | None,
    ) -> None:
        self.close()

    def _migrate(self) -> None:
        apply_reports_migrations(self._conn)

    def _backfill_kfintech_report_no_from_files(self, message_id: str) -> None:
        """Fill missing report_no from MFSD### prefix in extracted filenames."""
        row = self._conn.execute(
            """
            SELECT rm.report_no, m.file_origin
            FROM report_metadata rm
            JOIN messages m ON m.message_id = rm.message_id
            WHERE rm.message_id = ?
            """,
            (message_id,),
        ).fetchone()
        if not row or row["file_origin"] != FILE_ORIGIN_KFINTECH:
            return
        if row["report_no"] and str(row["report_no"]).strip():
            return

        file_row = self._conn.execute(
            """
            SELECT filename FROM message_files
            WHERE message_id = ? AND file_role = 'extracted'
            ORDER BY filename
            LIMIT 1
            """,
            (message_id,),
        ).fetchone()
        if not file_row:
            return

        report_no = report_no_from_filename(file_row["filename"])
        if not report_no:
            return

        self._conn.execute(
            """
            UPDATE report_metadata
            SET report_no = ?, updated_at = datetime('now')
            WHERE message_id = ?
            """,
            (report_no, message_id),
        )

    def _upsert_message_file(
        self,
        message_id: str,
        local_path: str,
        file_role: str,
    ) -> None:
        rel = _normalize_rel_path(local_path)
        if not rel:
            return
        filename = os.path.basename(rel)
        if not filename:
            return
        self._conn.execute(
            """
            INSERT INTO message_files (message_id, filename, local_path, file_role)
            VALUES (?, ?, ?, ?)
            ON CONFLICT(message_id, filename) DO UPDATE SET
                local_path = excluded.local_path,
                file_role = excluded.file_role,
                updated_at = datetime('now')
            """,
            (message_id, filename, rel, file_role),
        )
        if file_role == "extracted":
            self._backfill_kfintech_report_no_from_files(message_id)

    def _delete_message_files(
        self,
        message_id: str,
        *,
        file_role: str | None = None,
        local_path: str | None = None,
    ) -> None:
        clauses = ["message_id = ?"]
        params: list[object] = [message_id]
        if file_role is not None:
            clauses.append("file_role = ?")
            params.append(file_role)
        if local_path is not None:
            clauses.append("local_path = ?")
            params.append(_normalize_rel_path(local_path))
        self._conn.execute(
            f"DELETE FROM message_files WHERE {' AND '.join(clauses)}",
            params,
        )

    def ensure_message(
        self,
        message_id: str,
        subject: str = "",
        *,
        mail_received_at: str | None = None,
        file_origin: str | None = None,
        gmail_thread_id: str | None = None,
        rfc822_message_id: str | None = None,
        gmail_message_id: str | None = None,
        gmail_sender: str | None = None,
        gmail_to: str | None = None,
        snippet: str | None = None,
    ) -> None:
        with self._lock:
            self._conn.execute(
                """
                INSERT OR IGNORE INTO messages (message_id, subject, download_status)
                VALUES (?, ?, ?)
                """,
                (message_id, subject or None, dl_status.PENDING),
            )
            sets = ["updated_at = datetime('now')"]
            params: list[object] = []
            if subject:
                sets.append("subject = COALESCE(NULLIF(subject, ''), ?)")
                params.append(subject)
            if mail_received_at:
                sets.append("mail_received_at = COALESCE(mail_received_at, ?)")
                params.append(mail_received_at)
            if file_origin:
                sets.append("file_origin = COALESCE(file_origin, ?)")
                params.append(file_origin)
            if gmail_thread_id:
                sets.append("gmail_thread_id = COALESCE(gmail_thread_id, ?)")
                params.append(gmail_thread_id)
            if rfc822_message_id:
                sets.append("rfc822_message_id = COALESCE(rfc822_message_id, ?)")
                params.append(rfc822_message_id)
            if gmail_message_id:
                sets.append("gmail_message_id = COALESCE(gmail_message_id, ?)")
                params.append(gmail_message_id)
            elif message_id:
                sets.append("gmail_message_id = COALESCE(gmail_message_id, ?)")
                params.append(message_id)
            if gmail_sender:
                sets.append("gmail_sender = COALESCE(gmail_sender, ?)")
                params.append(gmail_sender)
            if gmail_to:
                sets.append("gmail_to = COALESCE(gmail_to, ?)")
                params.append(gmail_to)
            if snippet:
                sets.append("snippet = COALESCE(snippet, ?)")
                params.append(snippet)
            if params:
                params.append(message_id)
                self._conn.execute(
                    f"UPDATE messages SET {', '.join(sets)} WHERE message_id = ?",
                    params,
                )
            self._conn.commit()

    def upsert_message_metadata(
        self,
        message_id: str,
        *,
        subject: str = "",
        mail_received_at: str | None = None,
        metadata: dict | None = None,
        zip_path: str | None = None,
        extracted_path: str | None = None,
        file_origin: str | None = None,
    ) -> None:
        meta = metadata or {}
        with self._lock:
            self._conn.execute(
                """
                INSERT OR IGNORE INTO messages (message_id, subject, download_status)
                VALUES (?, ?, ?)
                """,
                (message_id, subject or None, dl_status.PENDING),
            )
            self._conn.execute(
                """
                UPDATE messages SET
                    subject = COALESCE(?, subject),
                    mail_received_at = COALESCE(?, mail_received_at),
                    file_origin = COALESCE(?, file_origin),
                    updated_at = datetime('now')
                WHERE message_id = ?
                """,
                (subject or None, mail_received_at, file_origin, message_id),
            )
            self._conn.execute(
                """
                INSERT OR IGNORE INTO report_metadata (message_id)
                VALUES (?)
                """,
                (message_id,),
            )
            self._conn.execute(
                """
                UPDATE report_metadata SET
                    download_url       = COALESCE(?, download_url),
                    file_size          = COALESCE(?, file_size),
                    request_status     = COALESCE(?, request_status),
                    from_date          = COALESCE(?, from_date),
                    to_date            = COALESCE(?, to_date),
                    funds              = COALESCE(?, funds),
                    file_type          = COALESCE(?, file_type),
                    report_no          = COALESCE(?, report_no),
                    report_title       = COALESCE(?, report_title),
                    report_request_no  = COALESCE(?, report_request_no),
                    dispatch_date_time = COALESCE(?, dispatch_date_time),
                    updated_at         = datetime('now')
                WHERE message_id = ?
                """,
                (
                    meta.get("downloadurl"),
                    meta.get("file_size"),
                    meta.get("request_status"),
                    meta.get("from_date"),
                    meta.get("to_date"),
                    meta.get("funds"),
                    meta.get("file_type"),
                    meta.get("report_no"),
                    meta.get("report_title"),
                    meta.get("report_request_no"),
                    meta.get("dispatch_date_time"),
                    message_id,
                ),
            )
            if zip_path:
                self._upsert_message_file(message_id, zip_path, "zip")
            if extracted_path:
                for part in _split_csv_paths(extracted_path):
                    self._upsert_message_file(message_id, part, "extracted")
            self._conn.commit()

    def append_downloaded_path(self, message_id: str, path: str) -> None:
        """Append a saved file path; set zip_path when path is a ZIP."""
        role = "zip" if path.lower().endswith(".zip") else "download"
        with self._lock:
            self._upsert_message_file(message_id, path, role)
            self._conn.execute(
                """
                UPDATE messages SET updated_at = datetime('now')
                WHERE message_id = ?
                """,
                (message_id,),
            )
            self._conn.commit()

    def merge_extracted_paths(self, message_id: str, new_paths: str) -> None:
        """Merge comma-separated extracted member paths into extracted_path."""
        with self._lock:
            for part in _split_csv_paths(new_paths):
                self._upsert_message_file(message_id, part, "extracted")
            self._conn.execute(
                """
                UPDATE messages SET updated_at = datetime('now')
                WHERE message_id = ?
                """,
                (message_id,),
            )
            self._conn.commit()

    def find_message_id_for_zip_rel(self, zip_rel: str) -> str | None:
        """Find a report row whose zip_path or downloaded_paths references zip_rel."""
        zip_rel = _normalize_rel_path(zip_rel)
        if not zip_rel:
            return None
        with self._lock:
            row = self._conn.execute(
                """
                SELECT m.message_id
                FROM messages m
                JOIN message_files mf ON mf.message_id = m.message_id
                WHERE m.deleted = 0
                  AND (
                    mf.local_path = ?
                    OR mf.local_path LIKE ?
                    OR mf.local_path LIKE ?
                    OR mf.local_path LIKE ?
                  )
                LIMIT 1
                """,
                (
                    zip_rel,
                    f"{zip_rel},%",
                    f"%, {zip_rel}",
                    f"%, {zip_rel},%",
                ),
            ).fetchone()
            return row["message_id"] if row else None

    def finalize_local_extract(
        self,
        message_id: str,
        zip_rel_path: str,
        extracted_rel_paths: list[str],
    ) -> None:
        """
        After local ZIP extract: merge extracted paths, drop ZIP from tracked paths,
        clear zip_path, mark status extracted.
        """
        zip_rel_path = _normalize_rel_path(zip_rel_path)
        with self._lock:
            for rel in extracted_rel_paths:
                self._upsert_message_file(message_id, rel, "extracted")
            if zip_rel_path:
                self._delete_message_files(
                    message_id, file_role="zip", local_path=zip_rel_path
                )
                self._delete_message_files(message_id, local_path=zip_rel_path)
            self._conn.execute(
                """
                UPDATE messages
                SET download_status = ?,
                    download_error = NULL,
                    updated_at = datetime('now')
                WHERE message_id = ?
                """,
                (dl_status.EXTRACTED, message_id),
            )
            self._conn.commit()

    def get_report_no(self, message_id: str) -> str | None:
        """Return report_metadata.report_no for a message, if set."""
        with self._lock:
            row = self._conn.execute(
                "SELECT report_no FROM report_metadata WHERE message_id = ?",
                (message_id,),
            ).fetchone()
        if not row or row[0] is None:
            return None
        text = str(row[0]).strip()
        return text or None

    def get_report_dates(self, message_id: str) -> tuple[str | None, str | None]:
        """Return report_metadata.from_date and to_date for a message."""
        with self._lock:
            row = self._conn.execute(
                """
                SELECT from_date, to_date FROM report_metadata WHERE message_id = ?
                """,
                (message_id,),
            ).fetchone()
        if not row:
            return None, None
        from_date = str(row[0]).strip() if row[0] is not None else None
        to_date = str(row[1]).strip() if row[1] is not None else None
        return from_date or None, to_date or None

    def set_report_dates(
        self,
        message_id: str,
        from_date: str | None = None,
        to_date: str | None = None,
    ) -> None:
        """COALESCE-fill from_date / to_date on report_metadata (post-extract only)."""
        from_text = str(from_date or "").strip()
        to_text = str(to_date or "").strip()
        if not from_text and not to_text:
            return
        with self._lock:
            self._conn.execute(
                "INSERT OR IGNORE INTO report_metadata (message_id) VALUES (?)",
                (message_id,),
            )
            self._conn.execute(
                """
                UPDATE report_metadata
                SET
                    from_date = CASE
                        WHEN ? != '' AND (from_date IS NULL OR TRIM(from_date) = '')
                        THEN ?
                        ELSE from_date
                    END,
                    to_date = CASE
                        WHEN ? != '' AND (to_date IS NULL OR TRIM(to_date) = '')
                        THEN ?
                        ELSE to_date
                    END,
                    updated_at = datetime('now')
                WHERE message_id = ?
                """,
                (from_text, from_text, to_text, to_text, message_id),
            )
            self._conn.commit()

    def set_broker_code(self, message_id: str, broker_code: str | None) -> None:
        """Persist broker/agent code on report_metadata (post-extract only)."""
        text = str(broker_code or "").strip()
        if not text:
            return
        with self._lock:
            self._conn.execute(
                "INSERT OR IGNORE INTO report_metadata (message_id) VALUES (?)",
                (message_id,),
            )
            self._conn.execute(
                """
                UPDATE report_metadata
                SET broker_code = ?, updated_at = datetime('now')
                WHERE message_id = ?
                """,
                (text, message_id),
            )
            self._conn.commit()

    def list_extracted_paths_for_message(self, message_id: str) -> list[str]:
        """Absolute paths for extracted member files."""
        from services.mailback.storage.paths import resolve_download_path

        with self._lock:
            rows = self._conn.execute(
                """
                SELECT local_path FROM message_files
                WHERE message_id = ? AND file_role = 'extracted'
                ORDER BY filename
                """,
                (message_id,),
            ).fetchall()
        return [resolve_download_path(str(row[0])) for row in rows if row[0]]

    def set_download_status(
        self,
        message_id: str,
        download_status: str,
        *,
        subject: str | None = None,
        zip_path: str | None = None,
        error: str | None = None,
        increment_attempts: bool = False,
        clear_error: bool = False,
    ) -> None:
        if download_status not in dl_status.ALL_STATUSES:
            raise ValueError(f"Invalid download_status: {download_status}")

        with self._lock:
            sets = ["download_status = ?", "updated_at = datetime('now')"]
            params: list[object] = [download_status]

            if subject is not None:
                sets.append("subject = ?")
                params.append(subject)
            if error is not None:
                sets.append("download_error = ?")
                params.append(error)
            elif clear_error:
                sets.append("download_error = NULL")
            if increment_attempts:
                sets.append("download_attempts = download_attempts + 1")
            if download_status == dl_status.DOWNLOADED:
                sets.append("downloaded_at = datetime('now')")

            params.append(message_id)
            self._conn.execute(
                f"UPDATE messages SET {', '.join(sets)} WHERE message_id = ?",
                params,
            )
            if zip_path is not None:
                self._upsert_message_file(message_id, zip_path, "zip")
            self._conn.commit()

    def get_message_download_state(self, message_id: str) -> dict | None:
        with self._lock:
            cursor = self._conn.execute(
                """
                SELECT message_id, subject, download_status, download_error,
                       download_attempts, downloaded_at, zip_path, extracted_path,
                       downloaded_paths, mail_received_at, report_no, report_request_no, deleted
                FROM reports WHERE message_id = ?
                """,
                (message_id,),
            )
            row = cursor.fetchone()
            return dict(row) if row else None

    def set_extracted_path(self, message_id: str, extracted_path: str) -> None:
        with self._lock:
            self._delete_message_files(message_id, file_role="extracted")
            for part in _split_csv_paths(extracted_path):
                self._upsert_message_file(message_id, part, "extracted")
            self._conn.execute(
                """
                UPDATE messages SET updated_at = datetime('now')
                WHERE message_id = ?
                """,
                (message_id,),
            )
            self._conn.commit()

    def get_fully_processed_message_ids(self) -> set[str]:
        """Skip re-download when download is complete (extract is local-only)."""
        with self._lock:
            cursor = self._conn.execute(
                """
                SELECT message_id FROM reports
                WHERE deleted = 0
                  AND download_status IN (?, ?)
                  AND downloaded_at IS NOT NULL
                """,
                (dl_status.DOWNLOADED, dl_status.EXTRACTED),
            )
            return {row[0] for row in cursor.fetchall()}

    def get_deleted_message_ids(self) -> set[str]:
        with self._lock:
            cursor = self._conn.execute(
                "SELECT message_id FROM reports WHERE deleted = 1"
            )
            return {row[0] for row in cursor.fetchall()}

    def get_terminal_skip_message_ids(self) -> set[str]:
        with self._lock:
            cursor = self._conn.execute(
                """
                SELECT message_id FROM reports
                WHERE deleted = 0
                  AND (
                    download_status IN (?, ?)
                    OR (
                        download_status = ?
                        AND download_attempts >= ?
                    )
                  )
                """,
                (
                    dl_status.NO_CONTENT,
                    dl_status.SKIPPED,
                    dl_status.FAILED,
                    MAX_DOWNLOAD_RETRIES,
                ),
            )
            return {row[0] for row in cursor.fetchall()}

    def get_pipeline_skip_message_ids(self) -> set[str]:
        return (
            self.get_fully_processed_message_ids()
            | self.get_deleted_message_ids()
            | self.get_terminal_skip_message_ids()
        )

    def list_all(self, include_deleted: bool = False) -> list[dict]:
        with self._lock:
            if include_deleted:
                cursor = self._conn.execute(
                    "SELECT * FROM reports ORDER BY created_at DESC"
                )
            else:
                cursor = self._conn.execute(
                    "SELECT * FROM reports WHERE deleted = 0 ORDER BY created_at DESC"
                )
            return [dict(row) for row in cursor.fetchall()]

    def get_by_id(self, report_id: int) -> dict | None:
        with self._lock:
            cursor = self._conn.execute(
                "SELECT * FROM reports WHERE id = ?",
                (report_id,),
            )
            row = cursor.fetchone()
            return dict(row) if row else None

    def mark_deleted(self, report_ids: list[int]) -> int:
        if not report_ids:
            return 0
        placeholders = ",".join("?" * len(report_ids))
        with self._lock:
            message_rows = self._conn.execute(
                f"""
                SELECT message_id FROM messages
                WHERE id IN ({placeholders}) AND deleted = 0
                """,
                report_ids,
            ).fetchall()
            message_ids = [row["message_id"] for row in message_rows]
            if not message_ids:
                return 0

            cursor = self._conn.execute(
                f"""
                UPDATE messages
                SET deleted = 1,
                    download_status = ?,
                    download_error = NULL,
                    updated_at = datetime('now')
                WHERE id IN ({placeholders}) AND deleted = 0
                """,
                [dl_status.SKIPPED, *report_ids],
            )
            mid_placeholders = ",".join("?" * len(message_ids))
            self._conn.execute(
                f"DELETE FROM message_files WHERE message_id IN ({mid_placeholders})",
                message_ids,
            )
            self._conn.commit()
            return cursor.rowcount

    def close(self) -> None:
        self._conn.close()
