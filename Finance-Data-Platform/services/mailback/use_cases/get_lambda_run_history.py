"""Lambda run manifest reads and dashboard aggregations."""

from __future__ import annotations

from pathlib import Path

import pandas as pd

from services.mailback.manifest.dashboard_store import (
    folder_cache_key,
    load_runs_directory,
)


def load_lambda_runs_data(
    directory: str | Path | None = None,
) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    """Load all run manifests under directory into runs, emails, and files DataFrames."""
    return load_runs_directory(directory)


def get_runs_cache_key(directory: Path) -> str:
    """Cache-busting key from manifest directory mtime."""
    return folder_cache_key(directory)


def filter_to_run(
    runs_df: pd.DataFrame,
    emails_df: pd.DataFrame,
    files_df: pd.DataFrame,
    run_file: str,
) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    if not run_file:
        return runs_df.iloc[0:0], emails_df.iloc[0:0], files_df.iloc[0:0]
    fr = runs_df[runs_df["run_file"] == run_file]
    fe = emails_df[emails_df["run_file"] == run_file].copy()
    ff = files_df[files_df["run_file"] == run_file].copy()
    return fr, fe, ff


def apply_registrar_filter(
    emails_df: pd.DataFrame,
    files_df: pd.DataFrame,
    registrars: list[str] | None,
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """When no registrar pills are selected, show all rows (do not empty the view)."""
    if not registrars:
        return emails_df, files_df
    fe = emails_df[emails_df["registrar"].isin(registrars)].copy()
    ff = files_df[files_df["registrar"].isin(registrars)].copy()
    return fe, ff


def compute_lambda_run_kpis(
    runs_sel: pd.DataFrame,
    emails_sel: pd.DataFrame,
) -> list[tuple[str, int | str, str]]:
    if runs_sel.empty:
        return [
            ("Emails scanned", 0, "Gmail messages searched"),
            ("New", 0, "New files this run"),
            ("Already in S3", 0, "Deduped safely"),
            ("No content", 0, "Skipped email category"),
            ("Failures", 0, "No action needed"),
        ]

    row = runs_sel.iloc[0]
    gmail_fetched = int(row.get("gmail_fetched") or 0)
    downloaded_new = int(row.get("downloaded_new") or 0)
    skipped_s3 = int(row.get("skipped_s3") or 0)
    failed = int(row.get("failed") or 0)

    no_content = 0
    if not emails_sel.empty and "reason" in emails_sel.columns:
        no_content = int((emails_sel["reason"] == "no_content").sum())

    failure_sub = "No action needed" if failed == 0 else f"{failed} need review"

    return [
        ("Emails scanned", gmail_fetched, "Gmail messages searched"),
        ("New", downloaded_new, "New files this run"),
        ("Already in S3", skipped_s3, "Deduped safely"),
        ("No content", no_content, "Skipped email category"),
        ("Failures", failed, failure_sub),
    ]
