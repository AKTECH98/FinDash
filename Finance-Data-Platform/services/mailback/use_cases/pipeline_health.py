"""Aggregate pipeline health metrics for the Command Center."""

from __future__ import annotations

from typing import Any

import pandas as pd

from services.mailback.storage import status as dl_status

_LAMBDA_DOWNLOADED = "downloaded"
_LAMBDA_FAILED = "failed"
_LAMBDA_SKIPPED_S3 = "skipped_s3"


def lambda_pipeline_file_counts(files_df: pd.DataFrame) -> dict[str, int]:
    """Aggregate file outcome counts across all Lambda run manifests."""
    empty = {"total_files": 0, "downloaded": 0, "skipped_s3": 0, "failed": 0}
    if files_df is None or files_df.empty or "outcome" not in files_df.columns:
        return empty

    outcomes = files_df["outcome"].astype(str)
    return {
        "total_files": int(len(files_df)),
        "downloaded": int((outcomes == _LAMBDA_DOWNLOADED).sum()),
        "skipped_s3": int((outcomes == _LAMBDA_SKIPPED_S3).sum()),
        "failed": int((outcomes == _LAMBDA_FAILED).sum()),
    }


def lambda_download_success_pct(
    files_df: pd.DataFrame,
) -> tuple[int, int, float | None]:
    """Return (downloaded, failed, success_pct) from all Lambda run file rows."""
    if files_df is None or files_df.empty or "outcome" not in files_df.columns:
        return 0, 0, None

    outcomes = files_df["outcome"].astype(str)
    downloaded = int((outcomes == _LAMBDA_DOWNLOADED).sum())
    failed = int((outcomes == _LAMBDA_FAILED).sum())
    total = downloaded + failed
    if total == 0:
        return downloaded, failed, None
    return downloaded, failed, round(100.0 * downloaded / total, 1)


def latest_run_email_metrics(
    run_row: pd.Series | dict[str, object],
    emails_df: pd.DataFrame | None = None,
) -> dict[str, int]:
    """Per-run email outcome counts for the Command Center latest-run panel."""
    run_file = str(run_row.get("run_file") or "")
    emails_sel = pd.DataFrame()
    if emails_df is not None and not emails_df.empty and run_file:
        emails_sel = emails_df[emails_df["run_file"].astype(str) == run_file]

    no_content = 0
    if not emails_sel.empty and "reason" in emails_sel.columns:
        no_content = int((emails_sel["reason"].astype(str) == "no_content").sum())

    return {
        "emails_scanned": int(run_row.get("gmail_fetched") or 0),
        "downloaded": int(run_row.get("downloaded_new") or 0),
        "failed": int(run_row.get("failed") or 0),
        "already_in_s3": int(run_row.get("skipped_s3") or 0),
        "no_content": no_content,
    }


def latest_run_download_success_pct(
    run_row: pd.Series | dict[str, object],
    files_df: pd.DataFrame | None = None,
) -> tuple[int, int, float | None]:
    """Success % for a single Lambda run (file rows when available, else run counters)."""
    run_file = str(run_row.get("run_file") or "")
    if files_df is not None and not files_df.empty and run_file:
        subset = files_df[files_df["run_file"].astype(str) == run_file]
        if not subset.empty:
            return lambda_download_success_pct(subset)

    downloaded = int(run_row.get("downloaded_new") or 0)
    failed = int(run_row.get("failed") or 0)
    total = downloaded + failed
    if total == 0:
        return downloaded, failed, None
    return downloaded, failed, round(100.0 * downloaded / total, 1)


def local_extraction_success_pct(
    status_counts: dict[str, int] | Any,
) -> tuple[int, int, float | None]:
    """Return (extracted, failed, success_pct) from local catalog status counts."""
    extracted = int(status_counts.get(dl_status.EXTRACTED, 0) or 0)
    failed = int(status_counts.get(dl_status.FAILED, 0) or 0)
    total = extracted + failed
    if total == 0:
        return extracted, failed, None
    return extracted, failed, round(100.0 * extracted / total, 1)
