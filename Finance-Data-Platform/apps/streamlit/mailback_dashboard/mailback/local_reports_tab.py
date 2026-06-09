"""Local reports tab: SQLite overview."""

from __future__ import annotations

import pandas as pd
import plotly.express as px
import streamlit as st

from apps.streamlit.mailback_dashboard import components
from apps.streamlit.mailback_dashboard.styles import inject_main_css
from services.mailback.analytics.report_chart_colors import report_no_color_map
from services.mailback.analytics.report_frequency import report_frequency_by_period
from services.mailback.config import FILE_ORIGIN_CAMS, FILE_ORIGIN_KFINTECH
from services.mailback.queries.dashboard_queries import (
    catalog_filters,
    get_report_kpis,
    get_report_mail_received_frequency,
    get_report_no_counts,
)


def _render_report_pie_chart(
    counts: pd.DataFrame,
    *,
    color_map: dict[str, str],
) -> None:
    if counts.empty:
        st.caption("No reports yet.")
        return
    pie_kwargs: dict[str, object] = {
        "names": "report_no",
        "values": "count",
        "hole": 0.45,
    }
    if color_map:
        pie_kwargs["color"] = "report_no"
        pie_kwargs["color_discrete_map"] = color_map
    else:
        pie_kwargs["color_discrete_sequence"] = px.colors.qualitative.Set2

    fig = px.pie(counts, **pie_kwargs)
    fig.update_traces(
        textposition="inside",
        textinfo="percent",
        textfont_size=11,
        insidetextorientation="horizontal",
        marker=dict(line=dict(color="white", width=2)),
    )
    fig.update_layout(
        showlegend=True,
        legend=dict(
            title=dict(text="Report type"),
            orientation="h",
            yanchor="top",
            y=-0.18,
            xanchor="center",
            x=0.5,
            font=dict(size=10),
            itemwidth=30,
        ),
        margin=dict(t=12, b=60, l=12, r=12),
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
        height=250,
        uniformtext=dict(minsize=10, mode="hide"),
        font=dict(family="Inter, -apple-system, sans-serif"),
    )
    st.plotly_chart(fig, use_container_width=True, config={"displayModeBar": False})


def _render_report_frequency_chart(
    freq: pd.DataFrame,
    *,
    color_map: dict[str, str],
) -> None:
    if freq.empty:
        st.caption("No reports with mail received dates yet.")
        return
    bar_kwargs: dict[str, object] = {
        "x": "label",
        "y": "count",
        "color": "report_no",
        "barmode": "stack",
    }
    if color_map:
        bar_kwargs["color_discrete_map"] = color_map
    else:
        bar_kwargs["color_discrete_sequence"] = px.colors.qualitative.Set2

    fig = px.bar(freq, **bar_kwargs)
    fig.update_layout(
        showlegend=True,
        legend=dict(
            title=dict(text="Report type"),
            orientation="h",
            yanchor="bottom",
            y=1.02,
            xanchor="left",
            x=0,
            font=dict(size=10),
            itemwidth=30,
        ),
        margin=dict(t=44, b=32, l=16, r=16),
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
        height=250,
        font=dict(family="Inter, -apple-system, sans-serif"),
        xaxis_title="",
        yaxis_title="Count",
        yaxis=dict(gridcolor="#f1f5f9", gridwidth=1),
    )
    st.plotly_chart(fig, use_container_width=True, config={"displayModeBar": False})


@st.cache_data(ttl=30)
def _load_local_overview(
    broker_key: tuple[str, ...],
) -> tuple[dict[str, int], pd.DataFrame, pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    """Cached KPIs, report mix, and mail-received frequency."""
    base = catalog_filters(broker_key, exclude_no_content=True)
    kpis = get_report_kpis(base)
    cams_counts = get_report_no_counts(
        catalog_filters(broker_key, registrar=FILE_ORIGIN_CAMS, exclude_no_content=True)
    )
    kfintech_counts = get_report_no_counts(
        catalog_filters(broker_key, registrar=FILE_ORIGIN_KFINTECH, exclude_no_content=True)
    )
    cams_freq = get_report_mail_received_frequency(
        catalog_filters(broker_key, registrar=FILE_ORIGIN_CAMS, exclude_no_content=True)
    )
    kfintech_freq = get_report_mail_received_frequency(
        catalog_filters(broker_key, registrar=FILE_ORIGIN_KFINTECH, exclude_no_content=True)
    )
    return kpis, cams_counts, kfintech_counts, cams_freq, kfintech_freq


def render_local_reports_tab() -> None:
    inject_main_css()

    broker_key = components.get_broker_code_filter_key()
    kpis, cams_counts, kfintech_counts, cams_freq, kfintech_freq = _load_local_overview(broker_key)
    color_map = report_no_color_map(cams_counts, kfintech_counts, cams_freq, kfintech_freq)

    with st.container(border=True):
        components.render_chart_header("Overview")
        components.render_section_caption("Summary of local report files by source")

        metric_cols = st.columns(4, gap="small")
        cards = [
            ("Total files", kpis["total_files"], "📁"),
            ("CAMS files", kpis["cams_files"], "📄"),
            ("KFintech files", kpis["kfintech_files"], "📄"),
            ("Failed", kpis["failed_files"], "⚠️"),
        ]
        for col, (title, val, icon) in zip(metric_cols, cards, strict=True):
            with col:
                components.render_metric_card(title, val, icon, flat=True)

    st.markdown('<div class="spacer-sm"></div>', unsafe_allow_html=True)

    chart_cols = st.columns(2, gap="small")
    with chart_cols[0]:
        components.render_chart_header("CAMS — report mix")
        _render_report_pie_chart(cams_counts, color_map=color_map)
    with chart_cols[1]:
        components.render_chart_header("KFintech — report mix")
        _render_report_pie_chart(kfintech_counts, color_map=color_map)

    period = components.render_local_frequency_period_filter()
    frequency_caption = components.local_frequency_period_caption(period)
    cams_freq_period = report_frequency_by_period(cams_freq, period)
    kfintech_freq_period = report_frequency_by_period(kfintech_freq, period)

    freq_cols = st.columns(2, gap="small")
    with freq_cols[0]:
        components.render_chart_header("CAMS — download frequency")
        components.render_section_caption(frequency_caption)
        _render_report_frequency_chart(cams_freq_period, color_map=color_map)
    with freq_cols[1]:
        components.render_chart_header("KFintech — download frequency")
        components.render_section_caption(frequency_caption)
        _render_report_frequency_chart(kfintech_freq_period, color_map=color_map)
