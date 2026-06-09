"""Tests for aggregate pipeline health metrics."""

from __future__ import annotations

import pandas as pd

from services.mailback.storage import status as dl_status
from services.mailback.use_cases.pipeline_health import (
    lambda_download_success_pct,
    lambda_pipeline_file_counts,
    latest_run_download_success_pct,
    latest_run_email_metrics,
    local_extraction_success_pct,
)


def test_lambda_pipeline_file_counts() -> None:
    files_df = pd.DataFrame(
        {
            "outcome": [
                "downloaded",
                "downloaded",
                "skipped_s3",
                "failed",
            ]
        }
    )
    counts = lambda_pipeline_file_counts(files_df)
    assert counts == {
        "total_files": 4,
        "downloaded": 2,
        "skipped_s3": 1,
        "failed": 1,
    }


def test_lambda_download_success_pct_empty() -> None:
    downloaded, failed, pct = lambda_download_success_pct(pd.DataFrame())
    assert downloaded == 0
    assert failed == 0
    assert pct is None


def test_lambda_download_success_pct_counts() -> None:
    files_df = pd.DataFrame(
        {
            "outcome": [
                "downloaded",
                "downloaded",
                "downloaded",
                "failed",
                "skipped_s3",
            ]
        }
    )
    downloaded, failed, pct = lambda_download_success_pct(files_df)
    assert downloaded == 3
    assert failed == 1
    assert pct == 75.0


def test_lambda_download_success_pct_only_skipped() -> None:
    files_df = pd.DataFrame({"outcome": ["skipped_s3", "skipped_s3"]})
    downloaded, failed, pct = lambda_download_success_pct(files_df)
    assert downloaded == 0
    assert failed == 0
    assert pct is None


def test_local_extraction_success_pct_empty() -> None:
    extracted, failed, pct = local_extraction_success_pct({})
    assert extracted == 0
    assert failed == 0
    assert pct is None


def test_latest_run_email_metrics() -> None:
    run_row = {
        "run_file": "run_a.json",
        "gmail_fetched": 10,
        "downloaded_new": 3,
        "failed": 1,
        "skipped_s3": 2,
    }
    emails_df = pd.DataFrame(
        {
            "run_file": ["run_a.json", "run_a.json", "run_a.json"],
            "reason": ["no_content", "has_downloadable", "no_content"],
        }
    )
    metrics = latest_run_email_metrics(run_row, emails_df)
    assert metrics == {
        "emails_scanned": 10,
        "downloaded": 3,
        "failed": 1,
        "already_in_s3": 2,
        "no_content": 2,
    }


def test_latest_run_download_success_pct_from_files() -> None:
    run_row = {"run_file": "run_a.json", "downloaded_new": 9, "failed": 1}
    files_df = pd.DataFrame(
        {
            "run_file": ["run_a.json", "run_a.json", "run_b.json"],
            "outcome": ["downloaded", "failed", "downloaded"],
        }
    )
    downloaded, failed, pct = latest_run_download_success_pct(run_row, files_df)
    assert downloaded == 1
    assert failed == 1
    assert pct == 50.0


def test_latest_run_download_success_pct_fallback_to_run_row() -> None:
    run_row = {"run_file": "run_a.json", "downloaded_new": 3, "failed": 1}
    downloaded, failed, pct = latest_run_download_success_pct(run_row, pd.DataFrame())
    assert downloaded == 3
    assert failed == 1
    assert pct == 75.0


def test_local_extraction_success_pct_counts() -> None:
    status_counts = {
        dl_status.EXTRACTED: 8,
        dl_status.FAILED: 2,
        dl_status.DOWNLOADED: 5,
        dl_status.PENDING: 3,
    }
    extracted, failed, pct = local_extraction_success_pct(status_counts)
    assert extracted == 8
    assert failed == 2
    assert pct == 80.0
