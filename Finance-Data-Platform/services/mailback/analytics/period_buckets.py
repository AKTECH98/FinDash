"""Rolling period bucket helpers for dashboard time-series charts."""

from __future__ import annotations

from datetime import date, datetime, timezone
from typing import Literal

import pandas as pd

HistoricalPeriod = Literal["daily", "weekly", "monthly", "yearly"]

PERIOD_WINDOWS: dict[HistoricalPeriod, int] = {
    "daily": 7,
    "weekly": 4,
    "monthly": 12,
    "yearly": 10,
}


def anchor_date(anchor: date | None) -> date:
    if anchor is not None:
        return anchor
    return datetime.now(timezone.utc).date()


def normalize_bucket_ts(ts: pd.Timestamp) -> pd.Timestamp:
    bucket = pd.Timestamp(ts)
    if bucket.tzinfo is None:
        return bucket.tz_localize("UTC")
    return bucket.tz_convert("UTC")


def period_bucket_starts(period: HistoricalPeriod, anchor: date) -> list[pd.Timestamp]:
    anchor_ts = pd.Timestamp(anchor, tz="UTC")
    count = PERIOD_WINDOWS[period]
    if period == "daily":
        return [
            normalize_bucket_ts(anchor_ts - pd.Timedelta(days=offset))
            for offset in range(count - 1, -1, -1)
        ]
    if period == "weekly":
        week_start = normalize_bucket_ts(anchor_ts.to_period("W-MON").start_time)
        return [
            normalize_bucket_ts(week_start - pd.Timedelta(weeks=offset))
            for offset in range(count - 1, -1, -1)
        ]
    if period == "monthly":
        month_start = normalize_bucket_ts(anchor_ts.to_period("M").start_time)
        return [
            normalize_bucket_ts(month_start - pd.DateOffset(months=offset))
            for offset in range(count - 1, -1, -1)
        ]
    year_start = normalize_bucket_ts(pd.Timestamp(year=anchor.year, month=1, day=1, tz="UTC"))
    return [
        normalize_bucket_ts(year_start - pd.DateOffset(years=offset))
        for offset in range(count - 1, -1, -1)
    ]


def date_to_period_bucket(value: object, period: HistoricalPeriod) -> pd.Timestamp | None:
    ts = pd.to_datetime(value, utc=True, errors="coerce")
    if pd.isna(ts):
        return None
    ts = normalize_bucket_ts(ts)
    if period == "daily":
        return normalize_bucket_ts(ts.floor("D"))
    if period == "weekly":
        return normalize_bucket_ts(ts.to_period("W-MON").start_time)
    if period == "monthly":
        return normalize_bucket_ts(ts.to_period("M").start_time)
    return normalize_bucket_ts(pd.Timestamp(year=ts.year, month=1, day=1, tz="UTC"))


def period_bucket_label(bucket: pd.Timestamp, period: HistoricalPeriod) -> str:
    ts = normalize_bucket_ts(bucket)
    if period == "daily":
        return f"{ts.strftime('%b')} {ts.day}"
    if period == "weekly":
        return f"Week of {ts.strftime('%b')} {ts.day}"
    if period == "monthly":
        return ts.strftime("%b %Y")
    return str(ts.year)


PERIOD_WINDOW_LABELS: dict[HistoricalPeriod, str] = {
    "daily": "Last 7 days",
    "weekly": "Last 4 weeks",
    "monthly": "Last 12 months",
    "yearly": "Last 10 years",
}


def period_caption(period: HistoricalPeriod, suffix: str) -> str:
    """Human-readable rolling-window caption with a caller-specific suffix."""
    prefix = PERIOD_WINDOW_LABELS.get(period, PERIOD_WINDOW_LABELS["daily"])
    return f"{prefix} · {suffix}"
