"""Shared analytics helpers for Mailback dashboard charts."""

from services.mailback.analytics.period_buckets import (
    HistoricalPeriod,
    PERIOD_WINDOWS,
    anchor_date,
    date_to_period_bucket,
    normalize_bucket_ts,
    period_bucket_label,
    period_bucket_starts,
    period_caption,
)
from services.mailback.analytics.period_aggregation import aggregate_by_period_buckets
from services.mailback.analytics.report_chart_colors import report_no_color_map
from services.mailback.analytics.report_frequency import report_frequency_by_period

__all__ = [
    "HistoricalPeriod",
    "PERIOD_WINDOWS",
    "aggregate_by_period_buckets",
    "anchor_date",
    "date_to_period_bucket",
    "normalize_bucket_ts",
    "period_bucket_label",
    "period_bucket_starts",
    "period_caption",
    "report_frequency_by_period",
    "report_no_color_map",
]
