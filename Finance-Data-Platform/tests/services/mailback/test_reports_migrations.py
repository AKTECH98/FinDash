"""Tests for reports.db schema (Phase 2 Full: normalized tables + reports VIEW)."""

from __future__ import annotations

import sqlite3

from services.mailback.storage.report_database import (
    ReportDB,
    apply_reports_migrations,
)


def _sqlite_object_type_conn(conn: sqlite3.Connection, name: str) -> str | None:
    row = conn.execute(
        "SELECT type FROM sqlite_master WHERE name = ?",
        (name,),
    ).fetchone()
    return row[0] if row else None


def test_fresh_db_uses_reports_view(tmp_path) -> None:
    db_path = str(tmp_path / "fresh.db")
    with ReportDB(db_path) as db:
        db.ensure_message("msg-new", "Fresh", gmail_to="fresh@example.com")
        db.upsert_message_metadata(
            "msg-new",
            metadata={"report_no": "WBR39"},
        )
        db.set_broker_code("msg-new", "ARN-999")

    conn = sqlite3.connect(db_path)
    assert _sqlite_object_type_conn(conn, "reports") == "view"
    assert _sqlite_object_type_conn(conn, "reports_legacy") is None
    row = conn.execute(
        "SELECT distributor_email FROM reports WHERE message_id = 'msg-new'"
    ).fetchone()
    assert row[0] == "ARN-999"
    conn.close()


def test_migrations_create_indexes_and_views(tmp_path) -> None:
    db_path = str(tmp_path / "reports.db")
    with ReportDB(db_path):
        pass

    conn = sqlite3.connect(db_path)
    apply_reports_migrations(conn)
    indexes = {
        row[0]
        for row in conn.execute(
            "SELECT name FROM sqlite_master WHERE type = 'index'"
        )
    }
    assert "idx_messages_deleted_status" in indexes
    assert "idx_message_files_message_id" in indexes

    view = conn.execute(
        "SELECT name FROM sqlite_master WHERE type = 'view' AND name = ?",
        ("v_local_email_files",),
    ).fetchone()
    assert view is not None
    conn.execute("SELECT * FROM v_local_email_files LIMIT 1")
    meta_cols = {row[1] for row in conn.execute("PRAGMA table_info(report_metadata)")}
    assert "distributor_email" not in meta_cols
    assert "broker_code" in meta_cols
    assert "idx_report_metadata_broker_code" in indexes
    conn.close()


def test_migrations_drop_reports_legacy(tmp_path) -> None:
    db_path = str(tmp_path / "reports.db")
    conn = sqlite3.connect(db_path)
    conn.execute(
        "CREATE TABLE reports_legacy (message_id TEXT PRIMARY KEY)"
    )
    conn.commit()
    conn.close()

    apply_reports_migrations(sqlite3.connect(db_path))
    conn = sqlite3.connect(db_path)
    assert _sqlite_object_type_conn(conn, "reports_legacy") is None
    conn.close()
