"""Tests for post-sync local extract DB helpers."""

from __future__ import annotations

from services.mailback.storage import status as dl_status
from services.mailback.storage.report_database import ReportDB


def test_find_message_id_and_finalize_local_extract(tmp_path):
    db_path = str(tmp_path / "reports.db")
    with ReportDB(db_path) as db:
        db.upsert_message_metadata(
            "msg1",
            subject="Test",
            metadata={"report_no": "R1"},
        )
        db.append_downloaded_path("msg1", "CAMS/abc123_report.zip")

        mid = db.find_message_id_for_zip_rel("CAMS/abc123_report.zip")
        assert mid == "msg1"

        db.finalize_local_extract(
            "msg1",
            "CAMS/abc123_report.zip",
            ["CAMS/extracted/report.dbf"],
        )
        state = db.get_message_download_state("msg1")

    assert state is not None
    assert state["download_status"] == dl_status.EXTRACTED
    assert "report.dbf" in (state["extracted_path"] or "")
    assert "abc123_report.zip" not in (state["downloaded_paths"] or "")
    assert "report.dbf" in (state["downloaded_paths"] or "")
