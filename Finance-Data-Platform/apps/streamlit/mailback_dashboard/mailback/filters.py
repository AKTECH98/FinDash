"""Shared Streamlit filter helpers for mailback dashboard tabs."""

from __future__ import annotations

import pandas as pd
import streamlit as st

from services.mailback.config import FILE_ORIGIN_CAMS, FILE_ORIGIN_KFINTECH
from services.mailback.queries.dashboard_queries import get_broker_codes_for_messages

REGISTRAR_PILLS = [FILE_ORIGIN_CAMS, FILE_ORIGIN_KFINTECH]


def render_registrar_filter(*, key: str) -> list[str]:
    selected = st.pills(
        "Registrar",
        REGISTRAR_PILLS,
        selection_mode="multi",
        default=REGISTRAR_PILLS,
        key=key,
        label_visibility="collapsed",
    )
    if not selected:
        return list(REGISTRAR_PILLS)
    return list(selected)


def attach_broker_codes(emails_df: pd.DataFrame) -> pd.DataFrame:
    if emails_df.empty or "message_id" not in emails_df.columns:
        return emails_df
    broker_map = get_broker_codes_for_messages(
        emails_df["message_id"].astype(str).tolist()
    )
    enriched = emails_df.copy()
    enriched["broker_code"] = enriched["message_id"].map(
        lambda mid: broker_map.get(str(mid), "Unknown")
    )
    return enriched


def filter_emails_by_broker_code(
    emails_df: pd.DataFrame,
    filter_key: tuple[str, ...],
) -> pd.DataFrame:
    if emails_df.empty or not filter_key:
        return emails_df
    if "broker_code" not in emails_df.columns:
        return emails_df
    return emails_df[emails_df["broker_code"].astype(str).isin(filter_key)].copy()
