"""Tests for pipeline skip when download is complete (no inline extract)."""

from __future__ import annotations

from services.mailback.storage import status as dl_status
from services.mailback.storage.report_database import ReportDB


def test_skip_message_when_downloaded_zip_without_extract(tmp_path) -> None:
    db_path = str(tmp_path / "reports.db")
    with ReportDB(db_path) as db:
        db.ensure_message("msg-zip", "ZIP only")
        db.set_download_status(
            "msg-zip",
            dl_status.DOWNLOADED,
            zip_path="reports/foo.zip",
        )
        assert "msg-zip" in db.get_pipeline_skip_message_ids()
