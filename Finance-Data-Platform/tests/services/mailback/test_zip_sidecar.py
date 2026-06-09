"""Tests for ZIP sidecar read/write and DB ingest."""

from __future__ import annotations

import sqlite3

from services.mailback.gmail.downloadables import DownloadableSpec
from services.mailback.storage.delivery_paths import relative_zip_path
from services.mailback.storage.report_database import ReportDB
from services.mailback.storage.sidecar_ingest import ingest_sidecar_to_db
from services.mailback.storage.zip_sidecar import (
    build_sidecar_payload,
    read_sidecar,
    write_sidecar,
)


def test_sidecar_round_trip(tmp_path) -> None:
    zip_path = tmp_path / "CAMS" / "abc12345_report.zip"
    zip_path.parent.mkdir(parents=True)
    zip_path.write_bytes(b"PK")

    spec = DownloadableSpec(
        file_key="k1",
        source_name="report.zip",
        kind="link",
        link_url="https://example.com/x",
    )
    rel = relative_zip_path("CAMS", "abc123456789", spec)
    payload = build_sidecar_payload(
        message_id="msg1",
        subject="Test subject",
        mail_received_at="2025-01-01T00:00:00Z",
        file_origin="CAMS",
        zip_rel_path=rel,
        file_key=spec.file_key,
        source_name=spec.source_name,
        kind=spec.kind,
        metadata={"report_no": "R1"},
    )
    write_sidecar(zip_path, payload)
    loaded = read_sidecar(zip_path)
    assert loaded is not None
    assert loaded["message_id"] == "msg1"
    assert loaded["zip_rel_path"] == rel
    assert loaded["metadata"]["report_no"] == "R1"


def test_sidecar_round_trip_with_gmail_metadata(tmp_path) -> None:
    zip_path = tmp_path / "CAMS" / "abc12345_report.zip"
    zip_path.parent.mkdir(parents=True)
    zip_path.write_bytes(b"PK")

    spec = DownloadableSpec(
        file_key="k1",
        source_name="report.zip",
        kind="link",
        link_url="https://example.com/x",
    )
    rel = relative_zip_path("CAMS", "abc123456789", spec)
    payload = build_sidecar_payload(
        message_id="msg1",
        subject="Test subject",
        mail_received_at="2025-01-01T00:00:00Z",
        file_origin="CAMS",
        zip_rel_path=rel,
        file_key=spec.file_key,
        source_name=spec.source_name,
        kind=spec.kind,
        metadata={"report_no": "R1"},
        gmail_message_id="msg1",
        gmail_thread_id="thread-1",
        rfc822_message_id="<abc@example.com>",
        gmail_sender="donotreply@camsonline.com",
        snippet="Preview snippet",
    )
    write_sidecar(zip_path, payload)
    loaded = read_sidecar(zip_path)
    assert loaded is not None
    assert loaded["gmail_thread_id"] == "thread-1"
    assert loaded["gmail_sender"] == "donotreply@camsonline.com"
    assert loaded["snippet"] == "Preview snippet"


def test_ingest_sidecar_to_db_persists_gmail_metadata(tmp_path) -> None:
    db_path = str(tmp_path / "reports.db")
    zip_rel = "CAMS/abc12345_report.zip"
    sidecar = build_sidecar_payload(
        message_id="msg-ingest",
        subject="Ingest test",
        mail_received_at="2025-02-01T12:00:00Z",
        file_origin="CAMS",
        zip_rel_path=zip_rel,
        file_key="fk",
        source_name="report.zip",
        kind="attachment",
        metadata={"report_title": "Monthly"},
        gmail_message_id="msg-ingest",
        gmail_thread_id="thread-ingest",
        gmail_sender="donotreply@camsonline.com",
        snippet="Sidecar preview",
    )
    with ReportDB(db_path) as db:
        mid = ingest_sidecar_to_db(db, sidecar)
        assert mid == "msg-ingest"

    conn = sqlite3.connect(db_path)
    try:
        row = conn.execute(
            """
            SELECT gmail_thread_id, gmail_sender, snippet
            FROM reports
            WHERE message_id = ?
            """,
            ("msg-ingest",),
        ).fetchone()
    finally:
        conn.close()
    assert row == ("thread-ingest", "donotreply@camsonline.com", "Sidecar preview")


def test_ingest_sidecar_to_db(tmp_path) -> None:
    db_path = str(tmp_path / "reports.db")
    zip_rel = "CAMS/abc12345_report.zip"
    sidecar = build_sidecar_payload(
        message_id="msg-ingest",
        subject="Ingest test",
        mail_received_at="2025-02-01T12:00:00Z",
        file_origin="CAMS",
        zip_rel_path=zip_rel,
        file_key="fk",
        source_name="report.zip",
        kind="attachment",
        metadata={"report_title": "Monthly"},
    )
    with ReportDB(db_path) as db:
        mid = ingest_sidecar_to_db(db, sidecar)
        assert mid == "msg-ingest"
        row = db.get_message_download_state("msg-ingest")
        assert row is not None
        assert row["subject"] == "Ingest test"
        assert row["zip_path"] == zip_rel
        assert row["download_status"] == "downloaded"
