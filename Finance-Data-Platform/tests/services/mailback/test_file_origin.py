"""Tests for file_origin detection and DB migration."""

from __future__ import annotations

from services.mailback.config import FILE_ORIGIN_CAMS, FILE_ORIGIN_KFINTECH
from services.mailback.gmail.origin import detect_file_origin, message_from_address
from services.mailback.storage.report_database import ReportDB


def _msg(*, from_addr: str = "donotreply@camsonline.com"):
    return {
        "id": "msg1",
        "payload": {
            "headers": [
                {"name": "From", "value": from_addr},
                {"name": "Subject", "value": "Test"},
            ],
        },
    }


def test_message_from_address():
    msg = _msg(from_addr="KFintech <distributorcare@kfintech.com>")
    assert message_from_address(msg) == "distributorcare@kfintech.com"


def test_detect_file_origin_cams():
    assert detect_file_origin(_msg()) == FILE_ORIGIN_CAMS


def test_detect_file_origin_kfintech():
    msg = _msg(from_addr="distributorcare@kfintech.com")
    assert detect_file_origin(msg) == FILE_ORIGIN_KFINTECH


def test_report_db_file_origin_column(tmp_path):
    db_path = str(tmp_path / "reports.db")
    with ReportDB(db_path) as db:
        db.ensure_message("mid1", "Subj", file_origin=FILE_ORIGIN_KFINTECH)
        rows = db.list_all()
    assert rows[0]["file_origin"] == FILE_ORIGIN_KFINTECH
