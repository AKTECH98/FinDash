"""Command Center tab — operations overview for the Mailback dashboard."""

from __future__ import annotations

from pathlib import Path

import pandas as pd
import streamlit as st

from apps.streamlit.mailback_dashboard import components
from apps.streamlit.mailback_dashboard.mailback.lambda_dashboard import _cached_load
from apps.streamlit.mailback_dashboard.mailback.local_reports_tab import _load_local_overview
from apps.streamlit.mailback_dashboard.styles import inject_main_css
from services.mailback.aws.run_summary import local_runs_dir
from services.mailback.manifest.dashboard_store import (
    format_manifest_datetime,
    order_runs_for_history,
    run_select_label,
)
from services.mailback.queries.dashboard_queries import (
    ReportFilters,
    catalog_filters,
    get_report_status_counts,
)
from services.mailback.storage import status as dl_status
from services.mailback.use_cases.get_lambda_run_history import get_runs_cache_key
from services.mailback.use_cases.pipeline_health import (
    lambda_download_success_pct,
    lambda_pipeline_file_counts,
    latest_run_email_metrics,
    local_extraction_success_pct,
)


def _broker_filters(broker_key: tuple[str, ...], *, exclude_no_content: bool) -> ReportFilters:
    return catalog_filters(broker_key, exclude_no_content=exclude_no_content)


@st.cache_data(ttl=30)
def _load_catalog_failed_count(broker_key: tuple[str, ...]) -> int:
    status_counts = get_report_status_counts(_broker_filters(broker_key, exclude_no_content=False))
    return int(status_counts.get(dl_status.FAILED, 0) or 0)


def clear_command_center_cache() -> None:
    """Invalidate cached Command Center metrics (e.g. after Refresh)."""
    _load_catalog_failed_count.clear()


def _load_latest_lambda_run() -> pd.Series | None:
    folder = str(local_runs_dir())
    root = Path(folder)
    if not root.is_dir():
        return None

    cache_key = get_runs_cache_key(root)
    runs_df, _, _ = _cached_load(folder, cache_key)
    if runs_df.empty:
        return None

    ordered = order_runs_for_history(runs_df)
    return ordered.iloc[0]


def _load_lambda_manifest_frames() -> tuple[pd.DataFrame, pd.DataFrame]:
    folder = str(local_runs_dir())
    root = Path(folder)
    if not root.is_dir():
        return pd.DataFrame(), pd.DataFrame()
    cache_key = get_runs_cache_key(root)
    _, emails_df, files_df = _cached_load(folder, cache_key)
    return emails_df, files_df


def _lambda_pipeline_health_metrics() -> tuple[dict[str, int], int, int, float | None]:
    _, files_df = _load_lambda_manifest_frames()
    kpis = lambda_pipeline_file_counts(files_df)
    downloaded, failed, pct = lambda_download_success_pct(files_df)
    return kpis, downloaded, failed, pct


def _local_catalog_health_metrics(
    broker_key: tuple[str, ...],
) -> tuple[int, int, float | None]:
    status_counts = get_report_status_counts(_broker_filters(broker_key, exclude_no_content=False))
    return local_extraction_success_pct(status_counts)


def _render_metric_cards(cards: list[tuple[str, int, str]], *, columns: int) -> None:
    metric_cols = st.columns(columns, gap="small")
    for col, (title, val, icon) in zip(metric_cols, cards, strict=True):
        with col:
            components.render_metric_card(title, val, icon, flat=True)


def _render_latest_lambda_run() -> None:
    folder = str(local_runs_dir())
    root = Path(folder)
    latest = _load_latest_lambda_run() if root.is_dir() else None
    emails_df, _files_df = _load_lambda_manifest_frames()
    run_metrics: dict[str, int] = {}
    if latest is not None:
        run_metrics = latest_run_email_metrics(latest, emails_df)

    with st.container(border=True):
        left_col, right_col = st.columns([2, 1], gap="small")

        with left_col:
            components.render_chart_header("Latest Lambda run")
            components.render_section_caption("Newest run manifest by finish time")

            if not root.is_dir():
                st.warning(f"Run manifests folder not found: `{folder}`.")
            elif latest is None:
                st.info(f"No `.json` run manifests in `{folder}`.")
            else:
                run_status = str(latest.get("run_status") or "success")
                started_at = format_manifest_datetime(latest.get("started_at"))
                finished_at = format_manifest_datetime(latest.get("finished_at"))
                label = run_select_label(latest)

                status_col, started_col, finished_col = st.columns(3)
                with status_col:
                    if run_status == "failed":
                        st.warning("Status: **Failed**")
                    else:
                        st.success(f"Status: **{run_status.title()}**")
                with started_col:
                    st.metric("Started", started_at)
                with finished_col:
                    st.metric("Finished", finished_at)

                components.render_section_caption(label)

                _render_metric_cards(
                    [
                        ("Emails scanned", run_metrics["emails_scanned"], "📨"),
                        ("Downloaded", run_metrics["downloaded"], "⬇️"),
                        ("Failed", run_metrics["failed"], "⚠️"),
                        ("Already in S3", run_metrics["already_in_s3"], "☁️"),
                        ("No content", run_metrics["no_content"], "📭"),
                    ],
                    columns=5,
                )

        with right_col:
            components.render_chart_column_header("Outcomes", "Latest run breakdown")
            components.render_lambda_run_outcome_chart(
                downloaded=run_metrics.get("downloaded", 0),
                failed=run_metrics.get("failed", 0),
                already_in_s3=run_metrics.get("already_in_s3", 0),
                no_content=run_metrics.get("no_content", 0),
            )


def _render_lambda_pipeline_health() -> None:
    kpis, downloaded, failed, pct = _lambda_pipeline_health_metrics()

    with st.container(border=True):
        left_col, right_col = st.columns([2, 1], gap="small")

        with left_col:
            components.render_chart_header("Lambda pipeline health")
            components.render_section_caption("Aggregate file outcomes across all Lambda run manifests")
            _render_metric_cards(
                [
                    ("Total files", kpis["total_files"], "📁"),
                    ("Downloaded", kpis["downloaded"], "⬇️"),
                    ("Skipped S3", kpis["skipped_s3"], "☁️"),
                    ("Failed", kpis["failed"], "⚠️"),
                ],
                columns=4,
            )

        with right_col:
            components.render_chart_column_header("Health", "Download success")
            components.render_pipeline_health_ring(
                success_count=downloaded,
                failure_count=failed,
                success_pct=pct,
                center_label="Downloaded",
            )


def _render_local_catalog_health(
    kpis: dict[str, int],
    failed: int,
    broker_key: tuple[str, ...],
) -> None:
    local_extracted, local_failed, local_pct = _local_catalog_health_metrics(broker_key)

    with st.container(border=True):
        left_col, right_col = st.columns([2, 1], gap="small")

        with left_col:
            components.render_chart_header("Local catalog health")
            components.render_section_caption(
                "Summary of cataloged report files (excludes no-content rows)"
            )
            _render_metric_cards(
                [
                    ("Total files", kpis["total_files"], "📁"),
                    ("CAMS files", kpis["cams_files"], "📄"),
                    ("KFintech files", kpis["kfintech_files"], "📄"),
                    ("Failed", failed, "⚠️"),
                ],
                columns=4,
            )

        with right_col:
            components.render_chart_column_header("Health", "Extraction success")
            components.render_pipeline_health_ring(
                success_count=local_extracted,
                failure_count=local_failed,
                success_pct=local_pct,
                center_label="Extracted",
            )


def render_command_center_tab() -> None:
    inject_main_css()

    broker_key = components.get_broker_code_filter_key()
    kpis, _, _, _, _ = _load_local_overview(broker_key)
    failed = _load_catalog_failed_count(broker_key)

    _render_latest_lambda_run()
    _render_lambda_pipeline_health()
    _render_local_catalog_health(kpis, failed, broker_key)
