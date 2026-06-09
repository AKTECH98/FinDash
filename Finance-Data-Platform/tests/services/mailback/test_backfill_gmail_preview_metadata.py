"""Tests for Gmail preview metadata backfill script."""

from __future__ import annotations

import sqlite3
from unittest.mock import MagicMock, patch

import pytest

from scripts.backfill_gmail_preview_metadata import backfill_gmail_preview_metadata
from services.mailback.storage.report_database import ReportDB


@pytest.fixture
def reports_db(tmp_path) -> str:
    db_path = str(tmp_path / "reports.db")
    with ReportDB(db_path) as db:
        db.ensure_message(
            "msg-1",
            "Monthly report",
            mail_received_at="2026-05-16T05:00:00Z",
        )
        db.ensure_message(
            "msg-2",
            "Already filled",
            mail_received_at="2026-05-17T05:00:00Z",
            gmail_thread_id="existing-thread",
            gmail_sender="filled@example.com",
            gmail_to="filled@example.com",
            snippet="existing snippet",
            rfc822_message_id="<filled@example.com>",
            gmail_message_id="msg-2",
        )
    return db_path


def test_backfill_dry_run_counts_candidates(reports_db: str) -> None:
    summary = backfill_gmail_preview_metadata(db_path=reports_db, dry_run=True)
    assert summary == {"candidates": 1, "updated": 0, "failed": 0}


def test_backfill_updates_missing_metadata(reports_db: str) -> None:
    mock_client = MagicMock()
    mock_client.fetch_message.return_value = {
        "id": "msg-1",
        "threadId": "thread-backfill",
        "snippet": "Backfill snippet",
        "payload": {
            "headers": [
                {"name": "From", "value": "CAMS <donotreply@camsonline.com>"},
                {"name": "Message-ID", "value": "<abc@example.com>"},
            ]
        },
    }

    with patch(
        "scripts.backfill_gmail_preview_metadata.authenticate_local",
        return_value=MagicMock(),
    ), patch(
        "scripts.backfill_gmail_preview_metadata.GmailClient",
        return_value=mock_client,
    ):
        summary = backfill_gmail_preview_metadata(db_path=reports_db, limit=1)

    assert summary == {"candidates": 1, "updated": 1, "failed": 0}

    conn = sqlite3.connect(reports_db)
    try:
        row = conn.execute(
            """
            SELECT gmail_thread_id, gmail_sender, snippet, subject
            FROM reports
            WHERE message_id = ?
            """,
            ("msg-1",),
        ).fetchone()
    finally:
        conn.close()
    assert row == (
        "thread-backfill",
        "donotreply@camsonline.com",
        "Backfill snippet",
        "Monthly report",
    )
