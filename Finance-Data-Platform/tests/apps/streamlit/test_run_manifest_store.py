"""Tests for Lambda run manifest flattening and classification."""

from __future__ import annotations

import json
from datetime import date, timezone
from pathlib import Path

import pandas as pd
import pytest

from services.mailback.manifest.dashboard_store import (
    LATEST_ALIAS,
    build_email_review_df,
    build_emails_df,
    build_files_df,
    build_run_history_df,
    build_run_select_options,
    build_runs_df,
    default_run_file,
    run_select_label,
    email_category,
    filter_email_review_tab,
    format_manifest_datetime,
    format_run_date_time,
    format_search_window_display,
    funnel_display_stages,
    historical_run_stacks,
    historical_run_stacks_by_period,
    load_runs_directory,
    order_runs_chronological,
    order_runs_for_history,
    reason_counts,
)
from services.mailback.aws.run_summary import EmailRunRow, FileRunRow, RunSummary
from services.mailback.config import FILE_ORIGIN_CAMS, FILE_ORIGIN_KFINTECH
from services.mailback.use_cases.get_lambda_run_history import apply_registrar_filter


@pytest.fixture(autouse=True)
def _pin_manifest_display_tz_utc(monkeypatch: pytest.MonkeyPatch) -> None:
    """Keep time assertions stable in CI (Streamlit UI uses real local tz)."""
    monkeypatch.setattr(
        "services.mailback.manifest.dashboard_store._display_tzinfo",
        lambda: timezone.utc,
    )


def _sample_summary() -> RunSummary:
    return RunSummary(
        gmail_fetched=5,
        emails_with_files=2,
        files_matched=3,
        downloaded_new=1,
        skipped_s3=1,
        failed=0,
        started_at="2026-05-24T04:53:00Z",
        finished_at="2026-05-24T04:53:15Z",
        search_window="2026/05/24",
        emails=[
            EmailRunRow(
                message_id="msg-1",
                subject="CAMS report",
                mail_received_at="2026-05-24T04:00:00Z",
                eligible=True,
                reason="has_downloadable",
                files_queued=1,
                downloaded_new=1,
            ),
            EmailRunRow(
                message_id="msg-2",
                subject="Subscribed Master",
                mail_received_at="2026-05-24T04:10:00Z",
                eligible=True,
                reason="no_content",
                files_queued=0,
            ),
            EmailRunRow(
                message_id="msg-3",
                subject="Old file",
                mail_received_at="2026-05-24T04:20:00Z",
                eligible=True,
                reason="cams_metadata",
                files_queued=0,
                skipped_s3=1,
            ),
        ],
        files=[
            FileRunRow(
                message_id="msg-1",
                subject="CAMS report",
                source_name="report.zip",
                s3_key="delivered_reports/CAMS/x_report.zip",
                outcome="downloaded",
            ),
            FileRunRow(
                message_id="msg-3",
                subject="Old file",
                source_name="old.zip",
                s3_key="delivered_reports/KFINTECH/y_old.zip",
                outcome="skipped_s3",
            ),
        ],
    )


def test_flatten_sample_into_three_frames() -> None:
    summary = _sample_summary()
    summaries = [("20260524T045315Z.json", summary)]
    runs_df = build_runs_df(summaries)
    emails_df = build_emails_df(summaries)
    files_df = build_files_df(summaries)

    assert len(runs_df) == 1
    assert runs_df.iloc[0]["gmail_fetched"] == 5
    assert runs_df.iloc[0]["downloaded_new"] == 1

    assert len(emails_df) == 3
    assert set(emails_df["message_id"]) == {"msg-1", "msg-2", "msg-3"}
    assert emails_df.loc[emails_df["message_id"] == "msg-1", "category"].iloc[0] == "Downloaded"
    assert emails_df.loc[emails_df["message_id"] == "msg-2", "category"].iloc[0] == "No Content"

    assert len(files_df) == 2
    cams = files_df[files_df["registrar"] == FILE_ORIGIN_CAMS]
    kf = files_df[files_df["registrar"] == FILE_ORIGIN_KFINTECH]
    assert len(cams) == 1
    assert len(kf) == 1


def test_email_category_cases() -> None:
    assert (
        email_category(
            reason="no_content",
            eligible=True,
            files_queued=0,
            downloaded_new=0,
            skipped_s3=0,
            failed=0,
        )
        == "No Content"
    )
    assert (
        email_category(
            reason="cams_metadata",
            eligible=True,
            files_queued=0,
            downloaded_new=0,
            skipped_s3=2,
            failed=0,
        )
        == "Already in S3"
    )
    assert (
        email_category(
            reason="cams_metadata",
            eligible=True,
            files_queued=0,
            downloaded_new=0,
            skipped_s3=0,
            failed=1,
        )
        == "Failed"
    )


def test_latest_json_ignored(tmp_path: Path) -> None:
    summary = _sample_summary()
    payload = summary.to_dict()
    (tmp_path / "20260524T045315Z.json").write_text(json.dumps(payload), encoding="utf-8")
    (tmp_path / LATEST_ALIAS).write_text(json.dumps(payload), encoding="utf-8")

    runs_df, emails_df, _files_df = load_runs_directory(tmp_path)
    assert len(runs_df) == 1
    assert runs_df.iloc[0]["run_file"] == "20260524T045315Z.json"
    assert len(emails_df) == 3


def test_run_select_label_and_options() -> None:
    summary = _sample_summary()
    runs_df = build_runs_df([("20260524T045315Z.json", summary)])
    row = runs_df.iloc[0]
    label = run_select_label(row)
    assert "May 24, 2026" in label
    assert "04:53" in label
    options = build_run_select_options(runs_df)
    assert len(options) == 1
    assert options[0][1] == "20260524T045315Z.json"


def test_build_run_history_newest_first_and_default() -> None:
    summary = _sample_summary()
    older = RunSummary(
        gmail_fetched=1,
        started_at="2026-05-23T04:53:00Z",
        finished_at="2026-05-23T04:53:15Z",
    )
    runs_df = build_runs_df(
        [
            ("20260523T045315Z.json", older),
            ("20260524T045315Z.json", summary),
        ]
    )
    history = build_run_history_df(runs_df)
    assert list(history["File"]) == ["20260524T045315Z.json", "20260523T045315Z.json"]
    assert history.iloc[0]["Fetched"] == 5
    assert history.iloc[0]["New"] == 1
    assert "Started" in history.columns
    assert "Finished" in history.columns
    assert "May 24, 2026" in history.iloc[0]["Started"]
    assert "04:53" in history.iloc[0]["Started"]
    assert default_run_file(runs_df) == "20260524T045315Z.json"
    assert format_search_window_display("2026/05/01 - 2026/05/24") == "2026-05-01 -> 2026-05-24"
    assert "UTC" in format_manifest_datetime("2026-05-24T04:53:00Z")


def test_format_manifest_datetime_converts_utc_to_local_tz(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from zoneinfo import ZoneInfo

    monkeypatch.setattr(
        "services.mailback.manifest.dashboard_store._display_tzinfo",
        lambda: ZoneInfo("Asia/Kolkata"),
    )
    result = format_manifest_datetime("2026-05-24T04:53:00Z")
    assert "May 24, 2026" in result
    assert "10:23:00" in result
    assert "IST" in result


def test_format_run_date_time() -> None:
    a = format_manifest_datetime("2026-05-24T04:53:00Z")
    b = format_manifest_datetime("2026-05-24T04:53:15Z")
    assert format_run_date_time(a, b) == f"{a} – {b}"
    assert format_run_date_time("—", b) == b
    assert format_run_date_time(a, a) == a


def test_order_runs_for_history_newest_first() -> None:
    summary = _sample_summary()
    older = RunSummary(finished_at="2026-05-23T04:53:15Z")
    runs_df = build_runs_df(
        [
            ("20260523T045315Z.json", older),
            ("20260524T045315Z.json", summary),
        ]
    )
    ordered = order_runs_for_history(runs_df)
    assert ordered.iloc[0]["run_file"] == "20260524T045315Z.json"


def test_reason_counts() -> None:
    summary = _sample_summary()
    emails_df = build_emails_df([("run.json", summary)])
    reasons = reason_counts(emails_df)
    assert reasons.get("no_content", 0) >= 1


def test_historical_run_stacks_oldest_to_newest() -> None:
    summary = _sample_summary()
    older = RunSummary(
        gmail_fetched=1,
        finished_at="2026-05-23T04:53:15Z",
    )
    newer = RunSummary(
        gmail_fetched=5,
        finished_at="2026-05-24T04:53:15Z",
        downloaded_new=1,
    )
    runs_df = build_runs_df(
        [
            ("20260523T045315Z.json", older),
            ("20260524T045315Z.json", newer),
        ]
    )
    emails_df = build_emails_df([("20260524T045315Z.json", summary)])
    stacks = historical_run_stacks(runs_df, emails_df)
    assert len(stacks) == 2
    assert stacks.iloc[0]["downloaded"] == older.downloaded_new
    assert stacks.iloc[1]["downloaded"] == newer.downloaded_new
    chrono = order_runs_chronological(runs_df)
    assert list(chrono["run_file"]) == ["20260523T045315Z.json", "20260524T045315Z.json"]


def test_build_email_review_df_and_tabs() -> None:
    summary = _sample_summary()
    emails_df = build_emails_df([("run.json", summary)])
    files_df = build_files_df([("run.json", summary)])
    review = build_email_review_df(emails_df, files_df)
    assert "Category" in review.columns
    assert "Message ID" in review.columns
    assert "msg-1" in review["Message ID"].values
    assert "S3 / reason" in review.columns
    nc = filter_email_review_tab(review, "No Content")
    assert all(nc["Category"] == "No Content")


def test_funnel_display_stages_sums() -> None:
    summary = _sample_summary()
    runs_df = build_runs_df([("run.json", summary)])
    stages = funnel_display_stages(runs_df)
    assert len(stages) == 4
    labels = [s[0] for s in stages]
    assert labels == [
        "Emails fetched",
        "Emails with files",
        "Files matched",
        "Downloaded to S3",
    ]
    assert stages[0][1] == summary.gmail_fetched
    assert stages[1][1] == summary.emails_with_files
    assert stages[2][1] == summary.files_matched
    assert stages[3][1] == summary.downloaded_new
    assert all(css.startswith("funnel-") for _, _, css in stages)


def test_default_run_file_prefers_successful_run_with_data() -> None:
    success = _sample_summary()
    failed_raw = {
        "status": "failed",
        "source": "local",
        "started_at": "2026-05-25T06:00:00Z",
        "finished_at": "2026-05-25T07:00:00Z",
        "gmail_fetched": 0,
        "emails": [],
        "files": [],
    }
    runs_df = build_runs_df(
        [
            (
                "20260525T070000Z.json",
                RunSummary(finished_at="2026-05-25T07:00:00Z"),
                failed_raw,
            ),
            ("20260524T045315Z.json", success, {}),
        ]
    )
    assert default_run_file(runs_df) == "20260524T045315Z.json"


def test_apply_registrar_filter_empty_means_all() -> None:
    summary = _sample_summary()
    emails_df = build_emails_df([("run.json", summary)])
    files_df = build_files_df([("run.json", summary)])
    fe, ff = apply_registrar_filter(emails_df, files_df, [])
    assert len(fe) == len(emails_df)
    assert len(ff) == len(files_df)


_HISTORICAL_ANCHOR = date(2026, 5, 24)


def _runs_and_emails_for_period_tests(
    specs: list[tuple[str, RunSummary]],
) -> tuple[pd.DataFrame, pd.DataFrame]:
    runs_df = build_runs_df(specs)
    emails_df = build_emails_df(specs)
    return runs_df, emails_df


def test_historical_run_stacks_by_period_daily_aggregates_two_days() -> None:
    runs_df, emails_df = _runs_and_emails_for_period_tests(
        [
            (
                "run_may23_a.json",
                RunSummary(
                    finished_at="2026-05-23T10:00:00Z",
                    downloaded_new=2,
                    skipped_s3=1,
                ),
            ),
            (
                "run_may23_b.json",
                RunSummary(
                    finished_at="2026-05-23T18:00:00Z",
                    downloaded_new=3,
                    failed=1,
                ),
            ),
            (
                "run_may24.json",
                RunSummary(
                    finished_at="2026-05-24T04:53:15Z",
                    downloaded_new=1,
                    skipped_s3=2,
                ),
            ),
        ]
    )
    emails_df = pd.concat(
        [
            emails_df,
            pd.DataFrame(
                [
                    {
                        "run_file": "run_may24.json",
                        "reason": "no_content",
                        "message_id": "nc-1",
                    },
                    {
                        "run_file": "run_may24.json",
                        "reason": "no_content",
                        "message_id": "nc-2",
                    },
                ]
            ),
        ],
        ignore_index=True,
    )

    stacks = historical_run_stacks_by_period(
        runs_df,
        emails_df,
        "daily",
        anchor=_HISTORICAL_ANCHOR,
    )
    assert len(stacks) == 7
    by_label = stacks.set_index("label")
    assert by_label.loc["May 23", "downloaded"] == 5
    assert by_label.loc["May 23", "skipped"] == 1
    assert by_label.loc["May 23", "failed"] == 1
    assert by_label.loc["May 24", "downloaded"] == 1
    assert by_label.loc["May 24", "skipped"] == 2
    assert by_label.loc["May 24", "no_content"] == 2


def test_historical_run_stacks_by_period_daily_excludes_old_runs() -> None:
    runs_df, emails_df = _runs_and_emails_for_period_tests(
        [
            (
                "run_old.json",
                RunSummary(
                    finished_at="2026-05-16T10:00:00Z",
                    downloaded_new=9,
                ),
            ),
            (
                "run_recent.json",
                RunSummary(
                    finished_at="2026-05-24T04:53:15Z",
                    downloaded_new=1,
                ),
            ),
        ]
    )

    stacks = historical_run_stacks_by_period(
        runs_df,
        emails_df,
        "daily",
        anchor=_HISTORICAL_ANCHOR,
    )
    assert stacks["downloaded"].sum() == 1
    assert stacks.loc[stacks["label"] == "May 24", "downloaded"].iloc[0] == 1


def test_historical_run_stacks_by_period_daily_fills_empty_buckets() -> None:
    runs_df, emails_df = _runs_and_emails_for_period_tests(
        [
            (
                "run_may24.json",
                RunSummary(
                    finished_at="2026-05-24T12:00:00Z",
                    downloaded_new=4,
                ),
            ),
        ]
    )

    stacks = historical_run_stacks_by_period(
        runs_df,
        emails_df,
        "daily",
        anchor=_HISTORICAL_ANCHOR,
    )
    assert len(stacks) == 7
    assert stacks.loc[stacks["label"] == "May 24", "downloaded"].iloc[0] == 4
    zero_rows = stacks[stacks["label"] != "May 24"]
    assert (zero_rows[["downloaded", "skipped", "no_content", "failed"]] == 0).all().all()


def test_historical_run_stacks_by_period_weekly_aggregates_same_week() -> None:
    runs_df, emails_df = _runs_and_emails_for_period_tests(
        [
            (
                "run_mon.json",
                RunSummary(
                    finished_at="2026-05-19T10:00:00Z",
                    downloaded_new=2,
                ),
            ),
            (
                "run_sun.json",
                RunSummary(
                    finished_at="2026-05-24T10:00:00Z",
                    downloaded_new=3,
                ),
            ),
        ]
    )

    stacks = historical_run_stacks_by_period(
        runs_df,
        emails_df,
        "weekly",
        anchor=_HISTORICAL_ANCHOR,
    )
    assert len(stacks) == 4
    assert stacks.iloc[-1]["label"] == "Week of May 19"
    assert stacks.iloc[-1]["downloaded"] == 5
    assert stacks.iloc[:-1]["downloaded"].sum() == 0


def test_historical_run_stacks_by_period_monthly_and_yearly_bucket_counts() -> None:
    runs_df, emails_df = _runs_and_emails_for_period_tests(
        [
            (
                "run_may24.json",
                RunSummary(
                    finished_at="2026-05-24T04:53:15Z",
                    downloaded_new=1,
                ),
            ),
        ]
    )

    monthly = historical_run_stacks_by_period(
        runs_df,
        emails_df,
        "monthly",
        anchor=_HISTORICAL_ANCHOR,
    )
    assert len(monthly) == 12
    assert monthly.iloc[-1]["label"] == "May 2026"
    assert monthly.iloc[-1]["downloaded"] == 1

    yearly = historical_run_stacks_by_period(
        runs_df,
        emails_df,
        "yearly",
        anchor=_HISTORICAL_ANCHOR,
    )
    assert len(yearly) == 10
    assert yearly.iloc[-1]["label"] == "2026"
    assert yearly.iloc[-1]["downloaded"] == 1


def test_historical_run_stacks_labels_include_run_id_suffix() -> None:
    summary = _sample_summary()
    runs_df = build_runs_df([("20260524T045315Z.json", summary)])
    emails_df = build_emails_df([("20260524T045315Z.json", summary)])
    stacks = historical_run_stacks(runs_df, emails_df)
    assert "(" in stacks.iloc[0]["label"]
    assert "045315Z" in stacks.iloc[0]["label"]
