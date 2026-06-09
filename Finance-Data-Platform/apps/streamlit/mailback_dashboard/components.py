"""Streamlit UI components for the mailback dashboard."""

from __future__ import annotations

import html
from pathlib import Path

import pandas as pd
import streamlit as st

from apps.streamlit.mailback_dashboard.styles import HIDE_SIDEBAR_CSS
from services.mailback.manifest.dashboard_store import (
    order_runs_for_history,
    run_select_label,
)
from services.mailback.analytics.period_buckets import PERIOD_WINDOWS, period_caption
from services.mailback.pipeline.progress import PipelineProgress
from services.mailback.queries.dashboard_queries import ReportFilters, get_distinct_broker_codes

MAILBACK_BROKER_CODE_FILTER_KEY = "mailback_broker_code_filter"
MAILBACK_DISTRIBUTOR_EMAIL_FILTER_KEY = MAILBACK_BROKER_CODE_FILTER_KEY
BROKER_FILTER_ALL = "__ALL__"
MAILBOX_FILTER_ALL = BROKER_FILTER_ALL


def mailbox_local_label(email: str) -> str:
    """Display label: local part before @, or Unknown."""
    text = str(email or "").strip()
    if not text or text == "Unknown":
        return "Unknown"
    if "@" in text:
        return text.split("@", 1)[0]
    return text


def mailbox_select_label(email: str, all_emails: tuple[str, ...] | list[str]) -> str:
    """Dropdown label; disambiguate duplicate local parts with domain."""
    local = mailbox_local_label(email)
    if local == "Unknown":
        return "Unknown"
    duplicates = sum(1 for item in all_emails if mailbox_local_label(item) == local)
    if duplicates > 1 and "@" in email:
        return f"{local} ({email.split('@', 1)[1]})"
    return local

SKIPPED_CATEGORY_ROWS: list[tuple[str, str, str]] = [
    ("Already in S3", "Already in S3", "bar-orange"),
    ("No Content", "No Content", "bar-gray"),
    ("Metadata only", "Metadata Only", "bar-purple"),
    ("Failed", "Failed", "bar-red"),
]

REASON_BAR_COLORS = {
    "has_downloadable": "#3b82f6",
    "kfintech_click_here": "#7c3aed",
    "cams_metadata": "#94a3b8",
    "no_content": "#94a3b8",
    "cams_report_download": "#16a34a",
}

_KPI_ACCENTS = {
    "Emails scanned": ("kpi-accent-blue", "📨"),
    "New": ("kpi-accent-green", "⬇️"),
    "Already in S3": ("kpi-accent-amber", "☁️"),
    "No content": ("kpi-accent-slate", "📭"),
    "Failures": ("kpi-accent-red", "⚠️"),
}


SYNC_LOADER_STEPS: tuple[tuple[str, str], ...] = (
    ("downloads", "Sync · Download files from S3"),
    ("run_manifests", "Sync · Download run manifests"),
    ("db_sync", "Sync · Sync manifests to database"),
    ("extract", "Sync · Extract ZIPs"),
)


def _sync_loader_rows(p: PipelineProgress) -> list[tuple[str, str, str]]:
    """Return visible loader rows as (key, label, state) where state is running|complete."""
    if not p.sync_phase:
        return []

    if p.sync_phase == "done":
        return [(key, label, "complete") for key, label in SYNC_LOADER_STEPS]

    rows: list[tuple[str, str, str]] = []
    for key, label in SYNC_LOADER_STEPS:
        if key in p.sync_substeps_completed:
            rows.append((key, label, "complete"))
            continue
        if p.sync_phase == key:
            rows.append((key, label, "running"))
            return rows
        if p.sync_phase == "extract" and key == "extract":
            rows.append((key, label, "running"))
            return rows
        return rows
    return rows


def render_sync_loaders(p: PipelineProgress) -> None:
    """Green progress bars per sync step (no labels)."""
    rows = _sync_loader_rows(p)
    if not rows:
        return

    for key, _label, state in rows:
        if state == "complete":
            st.progress(1.0)
            continue
        if key == "extract" and p.files_matched > 0:
            done = p.files_extracted + p.files_failed
            st.progress(max(0.05, min(1.0, done / p.files_matched)))
        else:
            st.progress(0.35)


def render_run_report_header(
    *,
    report_date_time: str,
    search_window: str,
    started_at: str,
    finished_at: str,
) -> None:
    col_report, col_sw, col_start, col_finish = st.columns(4)
    with col_report:
        st.markdown(
            '<p class="run-log-report-label">📅 Report date and time</p>'
            f'<p class="run-log-report-value">{html.escape(report_date_time)}</p>',
            unsafe_allow_html=True,
        )
    with col_sw:
        st.markdown(
            '<p class="run-log-report-label">🔍 Search window</p>'
            f'<p class="run-log-report-value">{html.escape(search_window)}</p>',
            unsafe_allow_html=True,
        )
    with col_start:
        st.markdown(
            '<p class="run-log-report-label">▶️ Start time</p>'
            f'<p class="run-log-report-value">{html.escape(started_at)}</p>',
            unsafe_allow_html=True,
        )
    with col_finish:
        st.markdown(
            '<p class="run-log-report-label">⏹ Finish time</p>'
            f'<p class="run-log-report-value">{html.escape(finished_at)}</p>',
            unsafe_allow_html=True,
        )


def render_run_selector(
    runs_df: pd.DataFrame,
    selected_run_file: str,
    *,
    key: str = "lambda_run_date_select",
) -> str:
    """Dropdown to pick a run manifest by date and time (newest first)."""
    ordered = order_runs_for_history(runs_df)
    if ordered.empty:
        st.caption("No runs available.")
        return selected_run_file

    options = ordered["run_file"].astype(str).tolist()
    label_by_file = {str(row["run_file"]): run_select_label(row) for _, row in ordered.iterrows()}
    index = options.index(selected_run_file) if selected_run_file in options else 0
    choice = st.selectbox(
        "Select Run Log",
        options=options,
        index=index,
        format_func=lambda run_file: label_by_file.get(run_file, run_file),
        key=key,
    )
    st.session_state.lambda_selected_run_file = choice
    return choice


def horizontal_bars_html(title: str, counts: dict[str, int], color_map: dict[str, str]) -> str:
    if not counts:
        return f'<div class="run-log-panel"><h3>{html.escape(title)}</h3><p>No data.</p></div>'
    max_val = max(counts.values(), default=1)
    max_val = max(max_val, 1)
    rows: list[str] = []
    for label, value in sorted(counts.items(), key=lambda x: -x[1]):
        pct = max(2, int(round(100 * value / max_val)))
        color = color_map.get(label, "#3b82f6")
        rows.append(
            f'<div class="run-log-classify-row">'
            f"<div>{html.escape(label)}</div>"
            f'<div class="run-log-classify-bar-wrap">'
            f'<div class="run-log-classify-bar" style="width:{pct}%;background:{color};"></div>'
            f"</div>"
            f'<div class="run-log-classify-val">{value:,}</div></div>'
        )
    body = "".join(rows)
    return (
        f'<div class="run-log-panel" style="height: 260px; overflow-y: auto;">'
        f'<div class="run-log-panel-header"><h3>{html.escape(title)}</h3></div>'
        f"{body}</div>"
    )


def normalize_broker_code_value(value: object) -> str:
    text = str(value or "").strip()
    return text if text else "Unknown"


def normalize_mailbox_value(value: object) -> str:
    """Backward-compatible alias for normalize_broker_code_value()."""
    return normalize_broker_code_value(value)


def _build_broker_select_options(all_options: tuple[str, ...]) -> tuple[str, ...]:
    broker_options = tuple(
        sorted(
            (code for code in all_options if code != "Unknown"),
            key=lambda code: code.lower(),
        )
    )
    select_options: list[str] = [BROKER_FILTER_ALL, *broker_options]
    if "Unknown" in all_options:
        select_options.append("Unknown")
    return tuple(select_options)


def _resolve_broker_filter_key(choice: str) -> tuple[str, ...]:
    if choice == BROKER_FILTER_ALL:
        return ()
    return (choice,)


@st.cache_data(ttl=30)
def _cached_broker_code_options() -> tuple[str, ...]:
    return tuple(get_distinct_broker_codes(ReportFilters(exclude_no_content=False)))


def get_all_broker_code_options() -> tuple[str, ...]:
    """Distinct broker/agent codes from reports.db."""
    return _cached_broker_code_options()


def clear_distributor_mailbox_filter_cache() -> None:
    """Invalidate cached broker code filter options (e.g. after Refresh)."""
    _cached_broker_code_options.clear()


def get_broker_code_filter_key(
    broker_options: tuple[str, ...] | None = None,
) -> tuple[str, ...]:
    """Active broker code filter for SQL/manifest filtering."""
    all_options = broker_options or get_all_broker_code_options()
    choice = st.session_state.get(MAILBACK_BROKER_CODE_FILTER_KEY, BROKER_FILTER_ALL)
    if choice not in _build_broker_select_options(all_options):
        choice = BROKER_FILTER_ALL
    return _resolve_broker_filter_key(choice)


def render_broker_code_filter(
    *,
    broker_options: tuple[str, ...] | None = None,
) -> None:
    """Global Broker code dropdown below Refresh."""
    all_options = broker_options or get_all_broker_code_options()
    select_options = _build_broker_select_options(all_options)
    if not select_options:
        st.caption("No broker codes found.")
        return

    choice = st.session_state.get(MAILBACK_BROKER_CODE_FILTER_KEY, BROKER_FILTER_ALL)
    if choice not in select_options:
        st.session_state[MAILBACK_BROKER_CODE_FILTER_KEY] = BROKER_FILTER_ALL

    st.selectbox(
        "Broker code",
        options=list(select_options),
        format_func=lambda value: "All" if value == BROKER_FILTER_ALL else str(value),
        key=MAILBACK_BROKER_CODE_FILTER_KEY,
        help="Filter by broker/agent code from extracted report files.",
    )


def get_distributor_email_filter_key(
    mailbox_options: tuple[str, ...] | None = None,
) -> tuple[str, ...]:
    """Backward-compatible alias for get_broker_code_filter_key()."""
    return get_broker_code_filter_key(mailbox_options)


def render_distributor_email_filter(
    *,
    mailbox_options: tuple[str, ...] | None = None,
) -> None:
    """Backward-compatible alias for render_broker_code_filter()."""
    render_broker_code_filter(broker_options=mailbox_options)


def get_distributor_mailbox_filter_key() -> tuple[str, ...]:
    """Backward-compatible alias for get_broker_code_filter_key()."""
    return get_broker_code_filter_key()


def _build_mailbox_select_options(all_options: tuple[str, ...]) -> tuple[str, ...]:
    return _build_broker_select_options(all_options)


def _resolve_distributor_filter_key(choice: str) -> tuple[str, ...]:
    return _resolve_broker_filter_key(choice)


_LAMBDA_RUN_OUTCOME_SEGMENTS = (
    ("Downloaded", "#16a34a"),
    ("Failed", "#dc2626"),
    ("Already in S3", "#f59e0b"),
    ("No content", "#94a3b8"),
)


def render_lambda_run_outcome_chart(
    *,
    downloaded: int,
    failed: int,
    already_in_s3: int,
    no_content: int,
) -> None:
    """Donut chart for latest Lambda run email outcomes with segment labels."""
    import plotly.graph_objects as go

    counts = {
        "Downloaded": downloaded,
        "Failed": failed,
        "Already in S3": already_in_s3,
        "No content": no_content,
    }
    labels: list[str] = []
    values: list[int] = []
    colors: list[str] = []
    for label, color in _LAMBDA_RUN_OUTCOME_SEGMENTS:
        val = int(counts.get(label, 0) or 0)
        if val > 0:
            labels.append(label)
            values.append(val)
            colors.append(color)

    if not values:
        st.caption("No data yet")
        return

    fig = go.Figure(
        data=[
            go.Pie(
                labels=labels,
                values=values,
                hole=0.55,
                marker=dict(colors=colors),
                textinfo="none",
                hovertemplate="<b>%{label}</b>: %{value}<extra></extra>",
                sort=False,
            )
        ]
    )
    fig.update_layout(
        height=210,
        margin=dict(t=12, b=58, l=12, r=12),
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
        showlegend=True,
        legend=dict(
            orientation="h",
            yanchor="top",
            y=-0.12,
            xanchor="center",
            x=0.5,
            font=dict(size=11),
            itemwidth=36,
            traceorder="normal",
        ),
        font=dict(family="Inter, -apple-system, sans-serif"),
    )
    st.plotly_chart(fig, use_container_width=True, config={"displayModeBar": False})


def render_pipeline_health_ring(
    *,
    success_count: int,
    failure_count: int,
    success_pct: float | None,
    center_label: str,
) -> None:
    """Green donut progress ring with e.g. '89% Extracted' in the center."""
    import plotly.graph_objects as go

    total = success_count + failure_count
    if total == 0 or success_pct is None:
        st.caption("No data yet")
        return

    center_text = (
        f"<b>{success_pct:g}%</b><br>"
        f"<span style='font-size:12px;font-weight:600'>{html.escape(center_label)}</span>"
    )
    remainder = max(0, failure_count)
    fig = go.Figure(
        data=[
            go.Pie(
                labels=["", ""],
                values=[success_count, remainder] if remainder else [success_count, 0.001],
                hole=0.75,
                marker=dict(colors=["#16a34a", "#e2e8f0"]),
                textinfo="none",
                hoverinfo="skip",
                sort=False,
            )
        ]
    )
    fig.add_annotation(
        text=center_text,
        x=0.5,
        y=0.5,
        font_size=22,
        showarrow=False,
        align="center",
    )
    fig.update_layout(
        height=195,
        margin=dict(t=16, b=16, l=16, r=16),
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
        showlegend=False,
        font=dict(family="Inter, -apple-system, sans-serif"),
    )
    st.plotly_chart(fig, use_container_width=True, config={"displayModeBar": False})


def metric_card_html(
    title: str,
    val: int | str,
    icon: str,
    *,
    flat: bool = False,
) -> str:
    card_cls = "local-metric-card local-metric-card--flat" if flat else "local-metric-card"
    return (
        f'<div class="{card_cls}">'
        f'<div class="local-metric-card-icon">{icon}</div>'
        f'<p class="local-metric-card-label">{html.escape(title)}</p>'
        f'<p class="local-metric-card-value">{html.escape(str(val))}</p>'
        f"</div>"
    )


def render_metric_card(
    title: str,
    val: int | str,
    icon: str,
    *,
    flat: bool = False,
) -> None:
    st.markdown(metric_card_html(title, val, icon, flat=flat), unsafe_allow_html=True)


def render_chart_header(title: str) -> None:
    """Chart panel title."""
    st.markdown(
        f'<p class="dashboard-section-title">{html.escape(title)}</p>',
        unsafe_allow_html=True,
    )


def render_section_caption(text: str) -> None:
    st.markdown(
        f'<p class="dashboard-section-caption">{html.escape(text)}</p>',
        unsafe_allow_html=True,
    )


def render_chart_column_header(title: str, caption: str = "") -> None:
    """Align chart column with left section title + caption block."""
    render_chart_header(title)
    if caption:
        render_section_caption(caption)


def render_section_header(title: str, caption: str | None = None) -> None:
    cap_html = (
        f'<p class="section-caption">{html.escape(caption)}</p>' if caption else ""
    )
    st.markdown(
        f'<div class="run-log-section-header">'
        f'<p class="run-log-section-title">{html.escape(title)}</p>{cap_html}</div>',
        unsafe_allow_html=True,
    )


_PERIOD_FILTER_OPTIONS = ("Daily", "Weekly", "Monthly", "Yearly")
_HISTORICAL_PERIOD_CAPTIONS = {
    period: period_caption(period, "stacked by email outcomes")
    for period in PERIOD_WINDOWS
}
_LOCAL_FREQUENCY_CAPTIONS = {
    period: period_caption(period, "reports by mail received date")
    for period in PERIOD_WINDOWS
}


def render_period_filter(
    *,
    key: str,
    captions: dict[str, str] | None = None,
) -> str:
    """Daily/Weekly/Monthly/Yearly segmented control; returns lowercase slug."""
    valid = captions or _HISTORICAL_PERIOD_CAPTIONS
    selected = st.segmented_control(
        "Period",
        _PERIOD_FILTER_OPTIONS,
        default=_PERIOD_FILTER_OPTIONS[0],
        key=key,
        label_visibility="collapsed",
    )
    slug = (selected or _PERIOD_FILTER_OPTIONS[0]).lower()
    if slug not in valid:
        return "daily"
    return slug


def render_historical_period_filter(*, key: str = "historical_run_period") -> str:
    return render_period_filter(key=key, captions=_HISTORICAL_PERIOD_CAPTIONS)


def render_local_frequency_period_filter(*, key: str = "local_frequency_period") -> str:
    return render_period_filter(key=key, captions=_LOCAL_FREQUENCY_CAPTIONS)


def local_frequency_period_caption(period: str) -> str:
    return _LOCAL_FREQUENCY_CAPTIONS.get(period, _LOCAL_FREQUENCY_CAPTIONS["daily"])


def render_historical_stacked_chart(
    stack_df: pd.DataFrame,
    *,
    period: str = "daily",
) -> None:
    import plotly.graph_objects as go

    caption = _HISTORICAL_PERIOD_CAPTIONS.get(period, _HISTORICAL_PERIOD_CAPTIONS["daily"])
    render_section_header("Historical Runs", caption=caption)

    if stack_df.empty:
        st.caption("No run history to chart.")
        return

    fig = go.Figure()
    segments = [
        ("downloaded", "Downloaded to S3", "#16a34a"),
        ("skipped", "Already in S3", "#f59e0b"),
        ("no_content", "No Content / Filtered", "#94a3b8"),
        ("failed", "Failed", "#dc2626"),
    ]
    for col, name, color in segments:
        fig.add_trace(
            go.Bar(
                name=name,
                x=stack_df["label"],
                y=stack_df[col],
                marker_color=color,
                marker_line=dict(width=0),
                hovertemplate="<b>%{y}</b> %{data.name}<extra></extra>",
            )
        )
    fig.update_layout(
        barmode="stack",
        height=270,
        margin=dict(t=44, b=32, l=24, r=24),
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
        legend=dict(
            orientation="h",
            yanchor="bottom",
            y=1.04,
            xanchor="left",
            x=0,
            font=dict(size=11),
            itemwidth=36,
        ),
        xaxis_title="",
        yaxis_title="Count",
        font=dict(family="Inter, -apple-system, sans-serif"),
        yaxis=dict(gridcolor="#f1f5f9", gridwidth=1),
    )
    st.plotly_chart(fig, use_container_width=True, config={"displayModeBar": False})


def render_kpi_card(title: str, value: int | str, subtitle: str) -> str:
    accent_cls, icon = _KPI_ACCENTS.get(title, ("kpi-accent-blue", "📊"))
    return f"""
<div class="run-log-kpi-card {accent_cls}">
  <span class="kpi-icon">{icon}</span>
  <p class="kpi-title">{html.escape(title)}</p>
  <p class="kpi-value">{html.escape(str(value))}</p>
  <p class="kpi-sub">{html.escape(subtitle)}</p>
</div>
"""


def render_kpi_row(cards: list[tuple[str, int | str, str]]) -> None:
    st.markdown('<div class="run-log-kpi-row">', unsafe_allow_html=True)
    cols = st.columns(len(cards))
    for col, (title, value, subtitle) in zip(cols, cards, strict=True):
        with col:
            st.markdown(render_kpi_card(title, value, subtitle), unsafe_allow_html=True)
    st.markdown("</div>", unsafe_allow_html=True)


def render_funnel_panel(stages: list[tuple[str, int, str]]) -> str:
    if not stages:
        return '<div class="run-log-panel"><p>No funnel data.</p></div>'

    steps_html: list[str] = []
    for i, (label, count, css_class) in enumerate(stages):
        if i > 0:
            steps_html.append('<div class="run-log-funnel-arrow">›</div>')
        steps_html.append(
            f'<div class="run-log-funnel-step {html.escape(css_class)}">'
            f'<div class="step-label">{html.escape(label)}</div>'
            f'<p class="step-value">{count:,}</p></div>'
        )
    funnel_inner = "".join(steps_html)
    return f"""
<div class="run-log-panel">
  <div class="run-log-panel-header">
    <h3>Email → S3 Processing Funnel</h3>
  </div>
  <div class="run-log-funnel">{funnel_inner}</div>
</div>
"""


def render_skipped_panel(counts: dict[str, int]) -> str:
    max_count = max(counts.values()) if counts else 1
    max_count = max(max_count, 1)
    rows: list[str] = []
    for display_label, category_key, bar_class in SKIPPED_CATEGORY_ROWS:
        count = counts.get(category_key, 0)
        pct = int(round(100 * count / max_count))
        rows.append(
            f'<div class="run-log-skip-row">'
            f'<span class="run-log-skip-label">{html.escape(display_label)}</span>'
            f'<div class="run-log-skip-bar-wrap">'
            f'<div class="run-log-skip-bar {bar_class}" style="width:{pct}%;"></div>'
            f"</div>"
            f'<span class="run-log-skip-count">{count:,}</span>'
            f"</div>"
        )
    rows_html = "".join(rows)
    return f"""
<div class="run-log-panel" style="height: 260px; overflow-y: auto;">
  <div class="run-log-panel-header">
    <h3>Skipped / Filtered Categories</h3>
  </div>
  <p class="run-log-panel-sub">Why emails did not download</p>
  {rows_html}
</div>
"""


def skipped_category_counts(emails_df) -> dict[str, int]:
    if emails_df is None or emails_df.empty or "category" not in emails_df.columns:
        return {key: 0 for _, key, _ in SKIPPED_CATEGORY_ROWS}
    vc = emails_df["category"].value_counts()
    return {key: int(vc.get(key, 0)) for _, key, _ in SKIPPED_CATEGORY_ROWS}


__all__ = [
    "HIDE_SIDEBAR_CSS",
    "REASON_BAR_COLORS",
    "horizontal_bars_html",
    "render_funnel_panel",
    "render_local_frequency_period_filter",
    "render_period_filter",
    "render_historical_period_filter",
    "render_historical_stacked_chart",
    "local_frequency_period_caption",
    "metric_card_html",
    "render_chart_column_header",
    "render_kpi_row",
    "render_lambda_run_outcome_chart",
    "render_metric_card",
    "render_pipeline_health_ring",
    "render_run_report_header",
    "render_run_selector",
    "render_section_caption",
    "render_section_header",
    "render_skipped_panel",
    "render_sync_loaders",
    "skipped_category_counts",
]
