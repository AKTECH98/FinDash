"""Email Inspector side panel for the Email Preview tab."""

from __future__ import annotations

import pandas as pd
import streamlit as st

from services.mailback.use_cases.get_email_preview_rows import failure_reason_for_row
from services.mailback.use_cases.get_gmail_message_inspector import (
    EmailInspectorLiveDetail,
    fetch_live_gmail_inspector,
    inspector_thread_table,
)


@st.cache_data(ttl=300, show_spinner=False)
def _cached_live_inspector(message_id: str) -> EmailInspectorLiveDetail | None:
    return fetch_live_gmail_inspector(message_id)


def _row_value(row: pd.Series, key: str, default: str = "") -> str:
    value = row.get(key, default)
    if value is None or (isinstance(value, float) and pd.isna(value)):
        return default
    text = str(value).strip()
    return text if text else default


def _display_or_dash(value: str) -> str:
    return value if value else "—"


def _render_metadata_line(label: str, value: str) -> None:
    st.markdown(f"**{label}:** {_display_or_dash(value)}")


def _render_extracted_metadata(row: pd.Series) -> None:
    st.markdown("**Extracted metadata**")

    fields: list[tuple[str, str]] = [
        ("Report No", _row_value(row, "Report No")),
        ("Report Title", _row_value(row, "_report_title")),
        ("Distributor Email", _row_value(row, "Distributor Email")),
    ]

    from_date = _row_value(row, "_from_date")
    to_date = _row_value(row, "_to_date")
    if from_date or to_date:
        period = " – ".join(part for part in (from_date, to_date) if part)
        fields.append(("Period", period))

    fields.extend(
        [
            ("Funds", _row_value(row, "_funds")),
            ("File Type", _row_value(row, "_file_type")),
            ("Request No", _row_value(row, "_report_request_no")),
            ("Dispatch", _row_value(row, "_dispatch_date_time")),
            ("Request Status", _row_value(row, "_request_status")),
            ("File Size", _row_value(row, "_file_size")),
        ]
    )

    download_url = _row_value(row, "_download_url")
    populated = False
    for label, value in fields:
        if value and value != "—":
            _render_metadata_line(label, value)
            populated = True

    if download_url and download_url != "—":
        st.markdown(
            f"**Download URL:** [{download_url[:80]}…]({download_url})"
            if len(download_url) > 80
            else f"**Download URL:** {download_url}"
        )
        populated = True

    if not populated:
        st.caption("No extracted metadata in reports.db for this message.")


def render_email_inspector_content(
    row: pd.Series,
    *,
    source: str,
    show_gmail_button: bool = True,
) -> None:
    """Render stored + live Gmail inspector content for one preview row."""
    subject = _row_value(row, "Subject")
    sender = _row_value(row, "Sender")
    to_addr = _row_value(row, "To")
    if to_addr == "—":
        to_addr = _row_value(row, "_gmail_to")
    if sender == "—":
        sender = ""
    received = _row_value(row, "Received Date")
    registrar = _row_value(row, "Registrar")
    category = _row_value(row, "Category")
    gmail_url = _row_value(row, "_gmail_url")
    message_id = _row_value(row, "_message_id")

    failure_reason = failure_reason_for_row(row, source=source)
    if failure_reason != "—":
        st.error(f"**Failure reason:** {failure_reason}")

    st.markdown(f"### {_display_or_dash(subject)}")
    st.caption(
        f"From: {_display_or_dash(sender)} · "
        f"To: {_display_or_dash(to_addr)} · "
        f"Received: {_display_or_dash(received)}"
    )

    _render_metadata_line("Registrar", registrar)
    _render_metadata_line("Category", category)
    _render_metadata_line("Message ID", message_id)

    if source == "Lambda runs":
        reason = _row_value(row, "_reason")
        if reason and failure_reason == "—":
            _render_metadata_line("Reason", reason)
        st.markdown(
            "**Pipeline:** "
            f"queued={_display_or_dash(_row_value(row, '_files_queued', '0'))} · "
            f"downloaded={_display_or_dash(_row_value(row, '_downloaded_new', '0'))} · "
            f"skipped S3={_display_or_dash(_row_value(row, '_skipped_s3', '0'))} · "
            f"failed={_display_or_dash(_row_value(row, '_failed', '0'))}"
        )
        _render_metadata_line("S3 key", _row_value(row, "_s3_key"))
        _render_metadata_line("Source file", _row_value(row, "_source_name"))
    else:
        _render_metadata_line("Download status", _row_value(row, "_download_status"))

    _render_extracted_metadata(row)

    if show_gmail_button:
        if gmail_url:
            st.link_button("Open in Gmail", gmail_url, type="primary")
        else:
            st.caption("Could not build a Gmail link for this row.")

    if not message_id or message_id == "—":
        st.info("Select a row with a valid Message ID to load live Gmail details.")
        return

    with st.spinner("Fetching live Gmail details…"):
        live = _cached_live_inspector(message_id)

    if live is None:
        st.warning(
            "Could not load live Gmail details. Check that "
            "`config/tokens/gmail.json` is valid and the message still exists."
        )
        return

    if live.thread_matches:
        with st.expander("Thread matches"):
            st.dataframe(
                pd.DataFrame(inspector_thread_table(live.thread_matches)),
                use_container_width=True,
                hide_index=True,
            )


def render_email_inspector_panel(
    row: pd.Series,
    *,
    source: str,
) -> None:
    """Render inspector with heading (legacy side-panel entry point)."""
    st.subheader("Email Inspector")
    render_email_inspector_content(row, source=source, show_gmail_button=True)
