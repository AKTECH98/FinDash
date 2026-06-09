"""Aggregate local catalog mail-received frequency into rolling period buckets."""

from __future__ import annotations

from datetime import date

import pandas as pd

from services.mailback.analytics.period_aggregation import aggregate_by_period_buckets
from services.mailback.analytics.period_buckets import (
    HistoricalPeriod,
    normalize_bucket_ts,
    period_bucket_label,
)


def report_frequency_by_period(
    freq_df: pd.DataFrame,
    period: HistoricalPeriod = "daily",
    *,
    anchor: date | None = None,
) -> pd.DataFrame:
    """Return label/report_no/count rows for stacked frequency charts."""
    if freq_df.empty:
        return pd.DataFrame(columns=["label", "report_no", "count"])

    report_nos = sorted(
        {str(value) for value in freq_df["report_no"].astype(str).tolist()},
        key=str.lower,
    )
    buckets, aggregated = aggregate_by_period_buckets(
        freq_df,
        period,
        date_column="bucket_date",
        value_columns=["count"],
        group_columns=["report_no"],
        anchor=anchor,
    )

    rows: list[dict[str, object]] = []
    for bucket in buckets:
        bucket_norm = normalize_bucket_ts(bucket)
        label = period_bucket_label(bucket_norm, period)
        for report_no in report_nos:
            match = aggregated[
                (aggregated["bucket"] == bucket_norm)
                & (aggregated["report_no"].astype(str) == report_no)
            ]
            count = int(match.iloc[0]["count"]) if not match.empty else 0
            rows.append({"label": label, "report_no": report_no, "count": count})
    return pd.DataFrame(rows)
