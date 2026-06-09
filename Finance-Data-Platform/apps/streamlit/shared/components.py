"""Shared Streamlit UI components."""

from __future__ import annotations

import html
from typing import Any

import plotly.graph_objects as go
import streamlit as st


def render_section_header(title: str) -> None:
    st.markdown(f'<div class="section-title">{title}</div>', unsafe_allow_html=True)


def _kpi_value_class(value: str) -> str:
    return "kpi-value-long" if len(value) > 22 else "kpi-value"


def render_kpi_row(items: list[tuple[str, str]], *, max_columns: int = 4) -> None:
    if not items:
        return

    chunk_size = max(1, min(max_columns, len(items)))
    for index in range(0, len(items), chunk_size):
        if index > 0:
            st.markdown('<div class="kpi-row-spacer"></div>', unsafe_allow_html=True)

        chunk = items[index : index + chunk_size]
        cols = st.columns(len(chunk))
        for col, (label, value) in zip(cols, chunk, strict=True):
            safe_label = html.escape(label)
            safe_value = html.escape(str(value))
            value_class = _kpi_value_class(safe_value)
            col.markdown(
                f"""
                <div class="kpi-card">
                    <div class="kpi-label">{safe_label}</div>
                    <div class="{value_class}">{safe_value}</div>
                </div>
                """,
                unsafe_allow_html=True,
            )


def apply_plotly_defaults(fig: go.Figure) -> go.Figure:
    fig.update_layout(
        font={"family": "Inter, sans-serif", "color": "#0f172a"},
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
        margin={"l": 24, "r": 24, "t": 40, "b": 24},
        legend={"orientation": "h", "yanchor": "bottom", "y": 1.02, "x": 0},
    )
    fig.update_xaxes(showgrid=True, gridcolor="#f1f5f9")
    fig.update_yaxes(showgrid=True, gridcolor="#f1f5f9")
    return fig


def render_plotly(fig: go.Figure, **kwargs: Any) -> None:
    st.plotly_chart(apply_plotly_defaults(fig), use_container_width=True, **kwargs)
