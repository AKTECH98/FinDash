"""Tests for unified Email Preview row builders."""

from __future__ import annotations

import pytest

from services.mailback.config import FILE_ORIGIN_CAMS, FILE_ORIGIN_KFINTECH
from services.mailback.manifest.dashboard_store import build_emails_df, build_files_df
from services.mailback.storage import status as dl_status
from services.mailback.storage.report_database import ReportDB
from services.mailback.use_cases.get_email_preview_rows import (
    LAMBDA_NO_CONTENT_METADATA_TAB,
    NEEDS_VERIFICATION_TAB,
    PREVIEW_DISPLAY_COLUMNS,
    PREVIEW_HIDDEN_COLUMNS,
    apply_registrar_to_preview,
    attach_failure_reason_column,
    count_needs_verification_items,
    enrich_preview_rows_from_db,
    failure_reason_for_row,
    filter_lambda_preview_by_tab,
    filter_local_preview_by_tab,
    get_lambda_email_preview_rows,
    get_local_email_preview_rows,
)
from tests.apps.streamlit.test_run_manifest_store import _sample_summary


@pytest.fixture
def reports_db(tmp_path) -> str:
    db_path = str(tmp_path / "reports.db")
    with ReportDB(db_path) as db:
        db.ensure_message("msg-cams", "CAMS report", mail_received_at="2026-05-16T05:00:00Z", gmail_to="dist@example.com")
        db.ensure_message(
            "msg-cams",
            "",
            gmail_sender="donotreply@camsonline.com",
            gmail_thread_id="thread-cams",
            snippet="CAMS preview",
            gmail_to="dist@example.com",
        )
        db.upsert_message_metadata(
            "msg-cams",
            metadata={
                "report_no": "WBR39",
                "report_title": "WBR39. Scheme details",
                "from_date": "01/05/2026",
                "to_date": "16/05/2026",
            },
            file_origin=FILE_ORIGIN_CAMS,
        )
        db.set_download_status("msg-cams", dl_status.DOWNLOADED, zip_path="/tmp/a.zip")
        db.set_broker_code("msg-cams", "ARN-111")

        db.ensure_message("msg-fail", "Failed report", mail_received_at="2026-05-18T05:00:00Z")
        db.upsert_message_metadata(
            "msg-fail",
            metadata={"report_no": "WBR39"},
            file_origin=FILE_ORIGIN_CAMS,
        )
        db.set_download_status(
            "msg-fail",
            dl_status.FAILED,
            error="network",
            increment_attempts=True,
        )
    return db_path


def test_get_lambda_email_preview_rows_includes_gmail_url() -> None:
    summary = _sample_summary()
    emails_df = build_emails_df([("run.json", summary)])
    files_df = build_files_df([("run.json", summary)])
    preview = get_lambda_email_preview_rows(emails_df, files_df)

    assert not preview.empty
    assert set(PREVIEW_DISPLAY_COLUMNS).issubset(preview.columns)
    assert "_gmail_url" in preview.columns
    assert preview["_gmail_url"].str.startswith("https://mail.google.com/mail/u/").all()
    assert "msg-1" in preview["_message_id"].values


def test_enrich_preview_rows_from_db(tmp_path) -> None:
    db_path = str(tmp_path / "reports.db")
    with ReportDB(db_path) as db:
        db.ensure_message("msg-1", "Test report", mail_received_at="2026-05-16T05:00:00Z", gmail_to="dist@example.com")
        db.upsert_message_metadata(
            "msg-1",
            metadata={
                "report_no": "WBR39",
                "report_title": "WBR39. Scheme details",
            },
            file_origin=FILE_ORIGIN_CAMS,
        )
        db.set_broker_code("msg-1", "ARN-999")

    summary = _sample_summary()
    emails_df = build_emails_df([("run.json", summary)])
    files_df = build_files_df([("run.json", summary)])
    preview = enrich_preview_rows_from_db(
        get_lambda_email_preview_rows(emails_df, files_df),
        db_path=db_path,
    )

    row = preview[preview["_message_id"] == "msg-1"].iloc[0]
    assert row["Report No"] == "WBR39"
    assert row["Broker code"] == "ARN-999"
    assert row["_report_title"] == "WBR39. Scheme details"


def test_apply_registrar_to_preview_filters_cams() -> None:
    summary = _sample_summary()
    emails_df = build_emails_df([("run.json", summary)])
    files_df = build_files_df([("run.json", summary)])
    preview = get_lambda_email_preview_rows(emails_df, files_df)
    filtered = apply_registrar_to_preview(preview, [FILE_ORIGIN_CAMS])
    assert all(filtered["Registrar"] == FILE_ORIGIN_CAMS)


def test_get_local_email_preview_rows(reports_db: str) -> None:
    preview = get_local_email_preview_rows(db_path=reports_db)
    assert not preview.empty
    assert "_gmail_url" in preview.columns
    assert set(PREVIEW_DISPLAY_COLUMNS).issubset(preview.columns)
    assert "Sender" in preview.columns
    cams = preview[preview["_message_id"] == "msg-cams"].iloc[0]
    assert cams["Sender"] == "donotreply@camsonline.com"
    assert cams["Report No"] == "WBR39"
    assert cams["Broker code"] == "ARN-111"
    assert "Failed" in preview["Category"].values
    assert cams["_gmail_url"].endswith("#all/thread-cams")
    assert cams["_snippet"] == "CAMS preview"
    assert cams["_zip_path"] == "/tmp/a.zip"
    assert cams["_broker_code"] == "ARN-111"
    assert cams["_distributor_email"] == "ARN-111"
    assert cams["_gmail_to"] == "dist@example.com"


def test_lambda_preview_includes_hidden_inspector_columns() -> None:
    summary = _sample_summary()
    emails_df = build_emails_df([("run.json", summary)])
    files_df = build_files_df([("run.json", summary)])
    preview = get_lambda_email_preview_rows(emails_df, files_df)

    assert set(PREVIEW_HIDDEN_COLUMNS).issubset(preview.columns)
    downloaded = preview[preview["_message_id"] == "msg-1"].iloc[0]
    assert downloaded["_files_queued"] == 1
    assert downloaded["_downloaded_new"] == 1
    assert "delivered_reports/" in str(downloaded["_s3_key"])


def test_filter_lambda_no_content_metadata_tab() -> None:
    summary = _sample_summary()
    emails_df = build_emails_df([("run.json", summary)])
    files_df = build_files_df([("run.json", summary)])
    preview = get_lambda_email_preview_rows(emails_df, files_df)
    combined = filter_lambda_preview_by_tab(preview, LAMBDA_NO_CONTENT_METADATA_TAB)

    assert not combined.empty
    assert set(combined["Category"]) <= {"No Content", "Metadata Only"}
    assert "msg-2" in combined["_message_id"].values


def test_filter_local_preview_by_tab(reports_db: str) -> None:
    preview = get_local_email_preview_rows(db_path=reports_db)
    failed = filter_local_preview_by_tab(preview, "Failed")
    assert not failed.empty
    assert all(failed["Category"] == "Failed")

    kfintech = apply_registrar_to_preview(
        preview,
        [FILE_ORIGIN_KFINTECH],
    )
    assert all(kfintech["Registrar"] == FILE_ORIGIN_KFINTECH)

def test_count_needs_verification_items(reports_db: str) -> None:
    preview = get_local_email_preview_rows(db_path=reports_db)
    needs = filter_local_preview_by_tab(preview, NEEDS_VERIFICATION_TAB)
    assert count_needs_verification_items(needs) == len(needs)
    assert count_needs_verification_items(needs) >= 1


def test_failure_reason_local_download_error(reports_db: str) -> None:
    preview = get_local_email_preview_rows(db_path=reports_db)
    failed = filter_local_preview_by_tab(preview, "Failed")
    row = failed[failed["_message_id"] == "msg-fail"].iloc[0]

    assert failure_reason_for_row(row, source="Local reports") == "network"


def test_failure_reason_lambda_reason() -> None:
    summary = _sample_summary()
    emails_df = build_emails_df([("run.json", summary)])
    files_df = build_files_df([("run.json", summary)])
    preview = get_lambda_email_preview_rows(emails_df, files_df)
    row = preview[preview["_message_id"] == "msg-2"].iloc[0]

    assert failure_reason_for_row(row, source="Lambda runs") == (
        "Email had no usable download content"
    )


def test_failure_reason_missing() -> None:
    row = {"_download_error": "", "_reason": ""}
    assert failure_reason_for_row(row, source="Lambda runs") == "—"


def test_attach_failure_reason_column_local(reports_db: str) -> None:
    preview = get_local_email_preview_rows(db_path=reports_db)
    failed = filter_local_preview_by_tab(preview, "Failed")
    with_reason = attach_failure_reason_column(failed, source="Local reports")

    assert "Failure reason" in with_reason.columns
    row = with_reason[with_reason["_message_id"] == "msg-fail"].iloc[0]
    assert row["Failure reason"] == "network"
