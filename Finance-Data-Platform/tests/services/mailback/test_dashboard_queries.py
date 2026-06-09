"""Tests for mailback dashboard SQLite queries."""

from __future__ import annotations

import pandas as pd
import pytest

from services.mailback.config import FILE_ORIGIN_CAMS, FILE_ORIGIN_KFINTECH
from services.mailback.queries.dashboard_queries import (
    ReportFilters,
    get_distinct_distributor_emails,
    get_distinct_to_emails,
    get_failed_reports,
    get_historical_run_metrics,
    get_recent_reports,
    get_registrar_counts,
    get_report_distributor_counts,
    get_report_kpis,
    get_report_mail_received_frequency,
    get_report_no_counts,
    get_report_status_counts,
    query_local_message_files,
)
from services.mailback.storage import status as dl_status
from services.mailback.storage.report_database import ReportDB


@pytest.fixture
def reports_db(tmp_path) -> str:
    db_path = str(tmp_path / "reports.db")
    with ReportDB(db_path) as db:
        db.ensure_message("msg-nc", "No content")
        db.set_download_status("msg-nc", dl_status.NO_CONTENT)

        db.ensure_message("msg-cams", "CAMS report", mail_received_at="2026-05-16T05:00:00Z", gmail_to="dist@example.com")
        db.upsert_message_metadata(
            "msg-cams",
            metadata={"report_no": "WBR39", "distributor_email": "dist@example.com"},
            file_origin=FILE_ORIGIN_CAMS,
        )
        db.set_download_status("msg-cams", dl_status.DOWNLOADED, zip_path="/tmp/a.zip")
        db.set_broker_code("msg-cams", "ARN-111")

        db.ensure_message("msg-kfin", "KFintech report", mail_received_at="2026-05-17T05:00:00Z", gmail_to="other@example.com")
        db.upsert_message_metadata(
            "msg-kfin",
            metadata={"report_no": "WBR9", "distributor_email": "other@example.com"},
            file_origin=FILE_ORIGIN_KFINTECH,
        )
        db.set_download_status("msg-kfin", dl_status.EXTRACTED, zip_path="/tmp/b.zip")
        db.set_broker_code("msg-kfin", "ARN-222")

        db.ensure_message("msg-empty", "Empty origin", mail_received_at="2026-05-16T06:00:00Z")
        db.upsert_message_metadata(
            "msg-empty",
            metadata={"report_no": "WBR2"},
            file_origin="",
        )
        db.set_download_status("msg-empty", dl_status.DOWNLOADED)

        db.ensure_message("msg-fail", "Failed", mail_received_at="2026-05-18T05:00:00Z", gmail_to="dist@example.com")
        db.upsert_message_metadata(
            "msg-fail",
            metadata={"report_no": "WBR39", "distributor_email": "dist@example.com"},
            file_origin=FILE_ORIGIN_CAMS,
        )
        db.set_download_status(
            "msg-fail",
            dl_status.FAILED,
            error="network",
            increment_attempts=True,
        )
        db.set_broker_code("msg-fail", "ARN-111")

        db.ensure_message("msg-del", "Deleted", mail_received_at="2026-05-19T05:00:00Z")
        db.set_download_status("msg-del", dl_status.DOWNLOADED)
        row = db.list_all(include_deleted=False)
        del_id = next(r["id"] for r in row if r["message_id"] == "msg-del")
        db.mark_deleted([del_id])

    return db_path


def test_download_status_filter_on_kpis(reports_db: str) -> None:
    f = ReportFilters(download_status=dl_status.EXTRACTED, exclude_no_content=True)
    kpis = get_report_kpis(f, db_path=reports_db)
    assert kpis["total_files"] == 1
    assert kpis["cams_files"] == 0
    assert kpis["kfintech_files"] == 1


def test_download_status_filter_on_status_counts(reports_db: str) -> None:
    f = ReportFilters(download_status=dl_status.EXTRACTED, exclude_no_content=True)
    counts = get_report_status_counts(f, db_path=reports_db)
    assert counts == {dl_status.EXTRACTED: 1}


def test_get_report_kpis(reports_db: str) -> None:
    kpis = get_report_kpis(db_path=reports_db)
    assert kpis["total_files"] == 4
    assert kpis["cams_files"] == 3
    assert kpis["kfintech_files"] == 1
    assert kpis["failed_files"] == 1


def test_get_report_status_counts(reports_db: str) -> None:
    counts = get_report_status_counts(db_path=reports_db)
    assert counts[dl_status.DOWNLOADED] == 2
    assert counts[dl_status.EXTRACTED] == 1
    assert counts[dl_status.FAILED] == 1
    assert dl_status.NO_CONTENT not in counts


def test_get_registrar_counts(reports_db: str) -> None:
    counts = get_registrar_counts(db_path=reports_db)
    assert counts[FILE_ORIGIN_CAMS] == 3
    assert counts[FILE_ORIGIN_KFINTECH] == 1


def test_registrar_filter_cams(reports_db: str) -> None:
    f = ReportFilters(registrar=FILE_ORIGIN_CAMS, exclude_no_content=True)
    kpis = get_report_kpis(f, db_path=reports_db)
    assert kpis["total_files"] == 3
    assert kpis["kfintech_files"] == 0

    mix = get_report_no_counts(f, db_path=reports_db)
    assert set(mix["report_no"]) == {"WBR39", "WBR2"}
    assert int(mix.loc[mix["report_no"] == "WBR39", "count"].iloc[0]) == 2


def test_get_failed_reports(reports_db: str) -> None:
    failed = get_failed_reports(db_path=reports_db)
    assert len(failed) == 1
    assert failed.iloc[0]["message_id"] == "msg-fail"
    assert failed.iloc[0]["download_status"] == dl_status.FAILED


def test_get_recent_reports_limit_and_order(reports_db: str) -> None:
    recent = get_recent_reports(limit=2, db_path=reports_db)
    assert len(recent) == 2
    assert "message_id" in recent.columns


def test_get_report_no_counts_kfintech(reports_db: str) -> None:
    f = ReportFilters(registrar=FILE_ORIGIN_KFINTECH, exclude_no_content=True)
    mix = get_report_no_counts(f, db_path=reports_db)
    assert len(mix) == 1
    assert mix.iloc[0]["report_no"] == "WBR9"
    assert int(mix.iloc[0]["count"]) == 1


def test_get_historical_run_metrics(reports_db: str) -> None:
    hist = get_historical_run_metrics(db_path=reports_db)
    assert not hist.empty
    assert set(hist.columns) == {"bucket_date", "download_status", "count"}
    assert int(hist["count"].sum()) == 4


def test_get_report_mail_received_frequency(reports_db: str) -> None:
    freq = get_report_mail_received_frequency(db_path=reports_db)
    assert not freq.empty
    assert set(freq.columns) == {"bucket_date", "report_no", "count"}
    assert int(freq["count"].sum()) == 4
    assert freq.loc[freq["report_no"] == "WBR39", "count"].sum() == 2
    assert freq.loc[freq["report_no"] == "WBR2", "count"].sum() == 1
    assert freq.loc[freq["report_no"] == "WBR9", "count"].sum() == 1


def test_get_report_mail_received_frequency_kfintech(reports_db: str) -> None:
    f = ReportFilters(registrar=FILE_ORIGIN_KFINTECH, exclude_no_content=True)
    freq = get_report_mail_received_frequency(f, db_path=reports_db)
    assert len(freq) == 1
    assert freq.iloc[0]["report_no"] == "WBR9"
    assert freq.iloc[0]["bucket_date"] == "2026-05-17"
    assert int(freq.iloc[0]["count"]) == 1


def test_missing_db_returns_empty(tmp_path) -> None:
    missing = str(tmp_path / "missing.db")
    assert get_report_kpis(db_path=missing) == {
        "total_files": 0,
        "cams_files": 0,
        "kfintech_files": 0,
        "failed_files": 0,
    }
    assert get_recent_reports(db_path=missing).empty
    assert get_report_status_counts(db_path=missing) == {}
    assert get_report_mail_received_frequency(db_path=missing).empty
    assert get_distinct_distributor_emails(db_path=missing) == []
    assert get_distinct_to_emails(db_path=missing) == []
    assert get_report_distributor_counts(db_path=missing).empty
    from services.mailback.queries.dashboard_queries import query_local_email_preview_rows

    assert query_local_email_preview_rows(db_path=missing).empty


def test_query_local_email_preview_rows(reports_db: str) -> None:
    from services.mailback.queries.dashboard_queries import query_local_email_preview_rows

    rows = query_local_email_preview_rows(db_path=reports_db)
    assert not rows.empty
    assert set(rows.columns) == {
        "message_id",
        "received_at",
        "subject",
        "registrar",
        "download_status",
        "gmail_message_id",
        "gmail_thread_id",
        "rfc822_message_id",
        "gmail_sender",
        "gmail_to",
        "snippet",
        "report_no",
        "distributor_email",
        "broker_name",
        "report_title",
        "from_date",
        "to_date",
        "funds",
        "file_type",
        "report_request_no",
        "dispatch_date_time",
        "request_status",
        "file_size",
        "download_url",
        "zip_path",
        "extracted_path",
        "download_error",
    }
    assert len(rows) == 4
    assert set(rows["registrar"]) <= {FILE_ORIGIN_CAMS, FILE_ORIGIN_KFINTECH}


def test_query_report_metadata_for_messages(reports_db: str) -> None:
    from services.mailback.queries.dashboard_queries import query_report_metadata_for_messages

    rows = query_report_metadata_for_messages(["msg-cams", "missing"], db_path=reports_db)
    assert len(rows) == 1
    assert rows.iloc[0]["message_id"] == "msg-cams"
    assert rows.iloc[0]["report_no"] == "WBR39"


def test_query_local_email_preview_rows_kfintech_filter(reports_db: str) -> None:
    from services.mailback.queries.dashboard_queries import query_local_email_preview_rows

    f = ReportFilters(registrar=FILE_ORIGIN_KFINTECH, exclude_no_content=True)
    rows = query_local_email_preview_rows(f, db_path=reports_db)
    assert len(rows) == 1
    assert rows.iloc[0]["registrar"] == FILE_ORIGIN_KFINTECH
    assert rows.iloc[0]["message_id"] == "msg-kfin"


def test_parity_with_pandas_overview_helpers(reports_db: str) -> None:
    from services.mailback.use_cases.get_reports_overview import (
        reports_for_origin,
        reports_with_data,
    )

    df = get_recent_reports(ReportFilters(), limit=None, db_path=reports_db)
    data_df = reports_with_data(df)
    sql_kpis = get_report_kpis(db_path=reports_db)
    assert sql_kpis["total_files"] == len(data_df)
    assert sql_kpis["cams_files"] == len(reports_for_origin(data_df, FILE_ORIGIN_CAMS))
    assert sql_kpis["kfintech_files"] == len(
        reports_for_origin(data_df, FILE_ORIGIN_KFINTECH)
    )

    cams_sql = get_report_no_counts(
        ReportFilters(registrar=FILE_ORIGIN_CAMS, exclude_no_content=True),
        db_path=reports_db,
    )
    assert set(cams_sql["report_no"]) == {"WBR39", "WBR2"}


def test_lambda_manifest_only_does_not_switch_aggregates(
    reports_db: str, tmp_path
) -> None:
    import json

    from services.mailback.storage.normalized_store import sync_manifest_path

    manifest_path = tmp_path / "lambda001.json"
    manifest_path.write_text(
        json.dumps(
            {
                "run_id": "lambda001",
                "source": "lambda",
                "emails": [
                    {
                        "message_id": "cloud-1",
                        "subject": "Cloud",
                        "mail_received_at": "",
                        "eligible": False,
                        "reason": "no_content",
                    }
                ],
                "files": [],
            }
        ),
        encoding="utf-8",
    )

    with ReportDB(reports_db) as db:
        sync_manifest_path(db._conn, manifest_path)
        db._conn.commit()

    kpis = get_report_kpis(db_path=reports_db)
    assert kpis["total_files"] == 4
    assert kpis["cams_files"] == 3


def test_get_distinct_to_emails(reports_db: str) -> None:
    labels = get_distinct_to_emails(db_path=reports_db)
    assert labels == ["ARN-111", "ARN-222", "Unknown"]


def test_to_filter_on_kpis(reports_db: str) -> None:
    f = ReportFilters(
        broker_codes=["ARN-111"],
        exclude_no_content=True,
    )
    kpis = get_report_kpis(f, db_path=reports_db)
    assert kpis["total_files"] == 2
    assert kpis["cams_files"] == 2
    assert kpis["kfintech_files"] == 0


def test_to_filter_unknown(reports_db: str) -> None:
    f = ReportFilters(to_emails=["Unknown"], exclude_no_content=True)
    kpis = get_report_kpis(f, db_path=reports_db)
    assert kpis["total_files"] == 1
    mix = get_report_no_counts(f, db_path=reports_db)
    assert mix.iloc[0]["report_no"] == "WBR2"
    freq = get_report_mail_received_frequency(f, db_path=reports_db)
    assert int(freq["count"].sum()) == 1


def test_to_filter_on_report_no_counts(reports_db: str) -> None:
    f = ReportFilters(
        broker_codes=["ARN-222"],
        exclude_no_content=True,
    )
    mix = get_report_no_counts(f, db_path=reports_db)
    assert len(mix) == 1
    assert mix.iloc[0]["report_no"] == "WBR9"


def test_get_distinct_distributor_emails(reports_db: str) -> None:
    labels = get_distinct_distributor_emails(db_path=reports_db)
    assert labels == ["ARN-111", "ARN-222", "Unknown"]


def test_get_report_distributor_counts(reports_db: str) -> None:
    counts = get_report_distributor_counts(db_path=reports_db)
    assert set(counts.columns) == {"broker_code", "report_no", "count"}
    assert int(counts["count"].sum()) == 4
    dist_rows = counts[counts["broker_code"] == "ARN-111"]
    assert int(dist_rows["count"].sum()) == 2


def test_get_broker_codes_for_messages(reports_db: str) -> None:
    from services.mailback.queries.dashboard_queries import get_broker_codes_for_messages

    mapping = get_broker_codes_for_messages(
        ["msg-cams", "msg-kfin", "missing"],
        db_path=reports_db,
    )
    assert mapping["msg-cams"] == "ARN-111"
    assert mapping["msg-kfin"] == "ARN-222"
    assert "missing" not in mapping


def test_query_local_message_files_uses_view(reports_db: str) -> None:
    with ReportDB(reports_db) as db:
        db._delete_message_files("msg-cams", file_role="zip")
        db.set_extracted_path("msg-cams", "/tmp/report.dbf")

    df = query_local_message_files(db_path=reports_db)

    assert "distributor_email" in df.columns
    assert "file_local_path" in df.columns
    cams_rows = df[df["message_id"] == "msg-cams"]
    assert len(cams_rows) == 1
    assert cams_rows.iloc[0]["filename"] == "report.dbf"
    assert cams_rows.iloc[0]["file_extracted_path"] == "/tmp/report.dbf"
