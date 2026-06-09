"""Tests for single-table report path updates."""

from __future__ import annotations

from services.mailback.config import FILE_ORIGIN_KFINTECH
from services.mailback.storage import status as dl_status
from services.mailback.storage.report_database import ReportDB


def test_kfintech_report_no_backfill_from_extracted_filename(tmp_path) -> None:
    db_path = str(tmp_path / "reports.db")
    with ReportDB(db_path) as db:
        db.upsert_message_metadata(
            "msg_kf",
            subject="KFintech report",
            metadata={},
            file_origin=FILE_ORIGIN_KFINTECH,
        )
        db.finalize_local_extract(
            "msg_kf",
            "KFINTECH/report.zip",
            ["KFINTECH/extracted/MFSD203_WBCUM12614352_400962_0.csv"],
        )
        state = db.get_message_download_state("msg_kf")
        assert state is not None
        assert state["report_no"] == "MFSD203"


def test_download_paths_and_skip(tmp_path) -> None:
    db_path = str(tmp_path / "reports.db")
    with ReportDB(db_path) as db:
        db.ensure_message("msg1", "Subject", mail_received_at="2026-05-19T10:00:00Z")
        db.upsert_message_metadata(
            "msg1",
            subject="Subject",
            mail_received_at="2026-05-19T10:00:00Z",
            metadata={"report_no": "R1"},
        )
        db.append_downloaded_path("msg1", "/tmp/report.zip")
        db.merge_extracted_paths("msg1", "/tmp/extracted/a.dbf")
        db.set_download_status("msg1", dl_status.DOWNLOADED, clear_error=True)

        state = db.get_message_download_state("msg1")
        assert state is not None
        assert state["mail_received_at"] == "2026-05-19T10:00:00Z"
        assert state["report_no"] == "R1"
        assert "report.zip" in (state["zip_path"] or "")
        assert "a.dbf" in (state["extracted_path"] or "")

        skip = db.get_pipeline_skip_message_ids()
        assert "msg1" in skip
