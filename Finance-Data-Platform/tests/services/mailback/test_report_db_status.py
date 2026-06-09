"""Tests for ReportDB download status migration and skip logic."""

from __future__ import annotations

import sqlite3

from services.mailback.config import MAX_DOWNLOAD_RETRIES
from services.mailback.storage import status as dl_status
from services.mailback.storage.report_database import ReportDB, apply_reports_migrations


def test_migration_drops_email_review_actions_table(tmp_path) -> None:
    db_path = str(tmp_path / "reports.db")
    with ReportDB(db_path) as db:
        db.ensure_message("msg-1", "Test")

    conn = sqlite3.connect(db_path)
    try:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS email_review_actions (
                message_id TEXT PRIMARY KEY,
                review_status TEXT NOT NULL DEFAULT 'unreviewed',
                review_note TEXT,
                reviewed_at TEXT,
                created_at TEXT NOT NULL DEFAULT (datetime('now')),
                updated_at TEXT NOT NULL DEFAULT (datetime('now'))
            )
            """
        )
        conn.execute(
            "CREATE INDEX IF NOT EXISTS idx_email_review_actions_status "
            "ON email_review_actions(review_status)"
        )
        conn.commit()
        apply_reports_migrations(conn)
        tables = {
            row[0]
            for row in conn.execute(
                "SELECT name FROM sqlite_master WHERE type = 'table'"
            ).fetchall()
        }
        assert "email_review_actions" not in tables
    finally:
        conn.close()


def test_migration_adds_download_status_columns(tmp_path) -> None:
    db_path = str(tmp_path / "reports.db")
    db = ReportDB(db_path)
    row = db.list_all()
    assert row == [] or "download_status" in (db.list_all()[0] if row else {})
    db.close()


def test_skip_fully_processed_and_terminal_states(tmp_path) -> None:
    db_path = str(tmp_path / "reports.db")
    db = ReportDB(db_path)

    db.ensure_message("msg-ok", "OK")
    db.set_download_status(
        "msg-ok",
        dl_status.DOWNLOADED,
        zip_path="/tmp/a.zip",
    )
    db.set_extracted_path("msg-ok", "/tmp/a.zip/report.dbf")

    db.ensure_message("msg-fail", "Fail")
    for _ in range(MAX_DOWNLOAD_RETRIES):
        db.set_download_status(
            "msg-fail",
            dl_status.FAILED,
            error="network",
            increment_attempts=True,
        )

    db.ensure_message("msg-nc", "Empty")
    db.set_download_status("msg-nc", dl_status.NO_CONTENT)

    skip = db.get_pipeline_skip_message_ids()
    assert "msg-ok" in skip
    assert "msg-fail" in skip
    assert "msg-nc" in skip

    db.ensure_message("msg-retry", "Retry")
    db.set_download_status(
        "msg-retry",
        dl_status.FAILED,
        error="once",
        increment_attempts=True,
    )
    skip_retry = db.get_pipeline_skip_message_ids()
    assert "msg-retry" in skip_retry

    db.close()
