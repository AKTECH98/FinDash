"""Inspector modal for the Email Preview verification queue."""

from __future__ import annotations

import pandas as pd
import streamlit as st

from apps.streamlit.mailback_dashboard.mailback.email_inspector_panel import (
    render_email_inspector_content,
)
from apps.streamlit.mailback_dashboard.styles import inject_email_review_modal_css


def _row_value(row: pd.Series, key: str, default: str = "") -> str:
    value = row.get(key, default)
    if value is None or (isinstance(value, float) and pd.isna(value)):
        return default
    text = str(value).strip()
    return text if text else default


@st.dialog("Inspect email", width="large")
def open_email_review_modal(row: pd.Series, *, source: str) -> None:
    """Modal with email inspector and Gmail link."""
    inject_email_review_modal_css()
    subject = _row_value(row, "Subject", "Inspect email")
    gmail_url = _row_value(row, "_gmail_url")

    header_left, header_right = st.columns([5, 1])
    with header_left:
        st.markdown(f"### {subject}")
        st.caption(f"Source: {source}")
    with header_right:
        if gmail_url:
            st.link_button(
                "Open in Gmail",
                gmail_url,
                type="primary",
                use_container_width=True,
            )

    render_email_inspector_content(
        row,
        source=source,
        show_gmail_button=False,
    )
