"""Lambda run analytics tab — S3 download dashboard from `_runs` manifests."""

from __future__ import annotations

from pathlib import Path

import pandas as pd
import streamlit as st

from apps.streamlit.mailback_dashboard import components
from apps.streamlit.mailback_dashboard.mailback.filters import (
    attach_broker_codes,
    filter_emails_by_broker_code,
    render_registrar_filter,
)
from apps.streamlit.mailback_dashboard.styles import HIDE_SIDEBAR_CSS, inject_main_css
from services.mailback.aws.run_summary import local_runs_dir
from services.mailback.manifest.dashboard_store import (
    default_run_file,
    format_manifest_datetime,
    format_search_window_display,
    funnel_display_stages,
    historical_run_stacks_by_period,
    reason_counts,
)
from services.mailback.use_cases.get_lambda_run_history import (
    apply_registrar_filter,
    compute_lambda_run_kpis,
    filter_to_run,
    get_runs_cache_key,
    load_lambda_runs_data,
)


def ensure_selected_run(runs_df: pd.DataFrame) -> str:
    """Keep session selection valid; default to the newest run on first load."""
    valid = set(runs_df["run_file"].astype(str).tolist())
    if "lambda_selected_run_file" not in st.session_state:
        st.session_state.lambda_selected_run_file = default_run_file(runs_df)
    selected = str(st.session_state.lambda_selected_run_file)
    if selected not in valid:
        subset = runs_df[runs_df["run_file"].isin(valid)]
        st.session_state.lambda_selected_run_file = default_run_file(subset)
    return str(st.session_state.lambda_selected_run_file)


def _kpis_from_filtered_emails(emails_df: pd.DataFrame) -> list[tuple[str, int | str, str]]:
    if emails_df.empty:
        return [
            ("Emails scanned", 0, "Gmail messages searched"),
            ("New", 0, "New files this run"),
            ("Already in S3", 0, "Deduped safely"),
            ("No content", 0, "Skipped email category"),
            ("Failures", 0, "No action needed"),
        ]
    no_content = int((emails_df["reason"] == "no_content").sum()) if "reason" in emails_df.columns else 0
    downloaded_new = int(emails_df["downloaded_new"].sum()) if "downloaded_new" in emails_df.columns else 0
    skipped_s3 = int(emails_df["skipped_s3"].sum()) if "skipped_s3" in emails_df.columns else 0
    failed = int(emails_df["failed"].sum()) if "failed" in emails_df.columns else 0
    failure_sub = "No action needed" if failed == 0 else f"{failed} need review"
    return [
        ("Emails scanned", len(emails_df), "Gmail messages searched"),
        ("New", downloaded_new, "New files this run"),
        ("Already in S3", skipped_s3, "Deduped safely"),
        ("No content", no_content, "Skipped email category"),
        ("Failures", failed, failure_sub),
    ]


def _funnel_from_filtered_emails(emails_df: pd.DataFrame) -> list[tuple[str, int, str]]:
    if emails_df.empty:
        return []
    files_queued = int(emails_df["files_queued"].sum()) if "files_queued" in emails_df.columns else 0
    downloaded_new = int(emails_df["downloaded_new"].sum()) if "downloaded_new" in emails_df.columns else 0
    with_files = 0
    if "files_queued" in emails_df.columns:
        with_files = int((emails_df["files_queued"] > 0).sum())
    return [
        ("Emails fetched", len(emails_df), "funnel-blue"),
        ("Emails with files", with_files, "funnel-purple"),
        ("Files matched", files_queued, "funnel-slate"),
        ("Downloaded to S3", downloaded_new, "funnel-green"),
    ]


@st.cache_data(ttl=60)
def _cached_load(
    directory: str,
    cache_key: str,
) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    return load_lambda_runs_data(directory)


def clear_manifest_cache() -> None:
    """Invalidate cached manifest load (e.g. after local pipeline sync)."""
    _cached_load.clear()


def render_lambda_dashboard() -> None:
    st.markdown(HIDE_SIDEBAR_CSS, unsafe_allow_html=True)
    inject_main_css()

    folder = str(local_runs_dir())
    root = Path(folder)
    if not root.is_dir():
        st.warning(f"Run manifests folder not found: `{folder}`.")
        return

    cache_key = get_runs_cache_key(root)
    runs_df, emails_df, files_df = _cached_load(folder, cache_key)

    if runs_df.empty:
        st.info(f"No `.json` run manifests in `{folder}`.")
        return

    broker_filter = components.get_broker_code_filter_key()
    emails_df = attach_broker_codes(emails_df)
    emails_df = filter_emails_by_broker_code(emails_df, broker_filter)

    period = components.render_historical_period_filter(key="lambda_historical_period")
    stack_df = historical_run_stacks_by_period(runs_df, emails_df, period)
    components.render_historical_stacked_chart(stack_df, period=period)

    st.markdown('<div class="spacer-sm"></div>', unsafe_allow_html=True)

    selected_run = ensure_selected_run(runs_df)
    selected_run = components.render_run_selector(
        runs_df,
        selected_run,
        key="lambda_dashboard_run_select",
    )
    runs_sel, emails_sel, files_sel = filter_to_run(runs_df, emails_df, files_df, selected_run)
    emails_sel = filter_emails_by_broker_code(emails_sel, broker_filter)

    run_match = runs_sel if not runs_sel.empty else runs_df[runs_df["run_file"] == selected_run]
    if run_match.empty:
        report_date_time = "—"
        search_window = "—"
        started_at = "—"
        finished_at = "—"
    else:
        meta = run_match.iloc[0]
        started_at = format_manifest_datetime(meta.get("started_at"))
        finished_at = format_manifest_datetime(meta.get("finished_at"))
        report_date_time = started_at
        search_window = format_search_window_display(str(meta.get("search_window") or ""))

    components.render_run_report_header(
        report_date_time=report_date_time,
        search_window=search_window,
        started_at=started_at,
        finished_at=finished_at,
    )

    if not runs_sel.empty and str(runs_sel.iloc[0].get("run_status") or "") == "failed":
        err = str(runs_sel.iloc[0].get("error_message") or "").strip()
        stage = str(runs_sel.iloc[0].get("stage") or "").strip()
        detail = " · ".join(p for p in (stage, err) if p)
        st.warning(
            f"This run failed before email/file details were recorded."
            + (f" {detail}" if detail else ""),
            icon="⚠️",
        )

    registrars = render_registrar_filter(key="lambda_filter_registrar_pills")
    emails_sel, files_sel = apply_registrar_filter(emails_sel, files_sel, registrars)

    broker_filtered = bool(broker_filter)
    if broker_filtered:
        kpis = _kpis_from_filtered_emails(emails_sel)
        funnel_stages = _funnel_from_filtered_emails(emails_sel)
    else:
        kpis = compute_lambda_run_kpis(runs_sel, emails_sel)
        funnel_stages = funnel_display_stages(runs_sel)

    components.render_chart_header("Run KPIs")
    components.render_kpi_row(kpis)

    st.markdown(
        components.render_funnel_panel(funnel_stages),
        unsafe_allow_html=True,
    )

    st.markdown('<div class="run-log-panels-row">', unsafe_allow_html=True)
    col_classify, col_skipped = st.columns(2)

    with col_classify:
        st.markdown(
            components.horizontal_bars_html(
                "Email Classification",
                reason_counts(emails_sel),
                components.REASON_BAR_COLORS,
            ),
            unsafe_allow_html=True,
        )

    with col_skipped:
        st.markdown(
            components.render_skipped_panel(components.skipped_category_counts(emails_sel)),
            unsafe_allow_html=True,
        )

    st.markdown("</div>", unsafe_allow_html=True)
