"""Tests for KFintech metadata parsing and DB persistence."""

from __future__ import annotations

from services.mailback.config import FILE_ORIGIN_CAMS, FILE_ORIGIN_KFINTECH
from services.mailback.gmail.kfintech import (
    find_click_here_url,
    find_kfintech_click_here_url,
    parse_kfintech_metadata,
    resolve_download_url,
)
from services.mailback.storage.metadata_normalize import (
    normalize_metadata_for_db,
    report_no_from_filename,
)
from services.mailback.storage.report_database import ReportDB

KFINTECH_HTML = """
<html><body>
<p>Click <a href="https://scdelivery.kfintech.com/c/?u=test">Click Here</a> to download.</p>
<table>
<tr><th colspan="2">Parameters Selected For Requested Report</th></tr>
<tr><td>From Date</td><td>19/05/2026</td></tr>
<tr><td>To Date</td><td>22/05/2026</td></tr>
<tr><td>Funds</td><td>ALL</td></tr>
<tr><td>File Type</td><td>CSV</td></tr>
<tr><td>Report No</td><td>MFSD311</td></tr>
<tr><td>Dispatch Date/Time</td><td>22/05/2026 06:35:26</td></tr>
</table>
<p>To download Product codes, please <a href="https://example.com/products">click here</a>.</p>
</body></html>
"""


def test_find_click_here_url_strict():
    url = find_click_here_url(KFINTECH_HTML)
    assert url is not None
    assert "scdelivery.kfintech.com" in url


def test_find_kfintech_click_here_prefers_delivery_host():
    html = """
    <a href="https://example.com/products">Click Here</a>
    <a href="https://scdelivery.kfintech.com/c/?u=real">Click Here</a>
    """
    url = find_kfintech_click_here_url(html)
    assert url == "https://scdelivery.kfintech.com/c/?u=real"


def test_parse_kfintech_metadata_fields():
    meta = parse_kfintech_metadata(KFINTECH_HTML)
    assert meta.get("from_date") == "19/05/2026"
    assert meta.get("to_date") == "22/05/2026"
    assert meta.get("funds") == "ALL"
    assert meta.get("file_type") == "CSV"
    assert meta.get("report_no") == "MFSD311"
    assert meta.get("dispatch_date_time") == "22/05/2026 06:35:26"


def test_normalize_metadata_report_request_no_from_subject():
    raw = parse_kfintech_metadata(KFINTECH_HTML)
    norm = normalize_metadata_for_db(
        FILE_ORIGIN_KFINTECH,
        raw,
        "Subscribed Report for Ref. No. : WBMST8792016",
    )
    assert norm.get("report_request_no") == "WBMST8792016"
    assert "email" not in norm
    assert "distributor_email" not in norm or norm.get("distributor_email") is None


def test_normalize_metadata_strips_broker_and_email_fields():
    raw = {"broker_name": "dist@example.com", "email": "dist@example.com", "report_no": "MFSD311"}
    norm = normalize_metadata_for_db(FILE_ORIGIN_KFINTECH, raw)
    assert "broker_name" not in norm
    assert "email" not in norm
    assert "distributor_email" not in norm
    assert norm.get("report_no") == "MFSD311"


def test_normalize_metadata_strips_cams_email_field():
    raw = {"email": "dist@example.com", "report_no": "WBR39"}
    norm = normalize_metadata_for_db(FILE_ORIGIN_CAMS, raw)
    assert "email" not in norm
    assert "distributor_email" not in norm
    assert norm.get("report_no") == "WBR39"


def test_resolve_download_url():
    meta = parse_kfintech_metadata(KFINTECH_HTML)
    url = resolve_download_url(KFINTECH_HTML, meta)
    assert url and "scdelivery.kfintech.com" in url


def test_report_no_from_filename_mfsd_prefix():
    assert report_no_from_filename("MFSD201_WBTRN28209477_374999.csv") == "MFSD201"
    assert report_no_from_filename("KFINTECH/extracted/MFSD313_WSREG7773683_681747.csv") == "MFSD313"
    assert report_no_from_filename("0150018398766UM2804182067.csv") is None
    assert report_no_from_filename("0546208488766ST879201677.csv") is None


def test_upsert_kfintech_metadata_round_trip(tmp_path):
    db_path = str(tmp_path / "reports.db")
    meta = parse_kfintech_metadata(KFINTECH_HTML)
    norm = normalize_metadata_for_db(
        FILE_ORIGIN_KFINTECH,
        meta,
        "Ref WBMST8792016",
    )
    norm["downloadurl"] = resolve_download_url(KFINTECH_HTML, meta) or ""

    with ReportDB(db_path) as db:
        db.upsert_message_metadata(
            "msg_kf1",
            subject="Ref WBMST8792016",
            metadata=norm,
            file_origin=FILE_ORIGIN_KFINTECH,
        )
        rows = db.list_all()

    row = rows[0]
    assert row["file_origin"] == FILE_ORIGIN_KFINTECH
    assert row["report_no"] == "MFSD311"
    assert row["from_date"] == "19/05/2026"
    assert row["download_url"] and "scdelivery.kfintech.com" in row["download_url"]
    assert row["report_request_no"] == "WBMST8792016"
