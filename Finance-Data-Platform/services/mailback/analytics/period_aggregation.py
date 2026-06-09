"""Generic rolling-period aggregation for dashboard time series."""

from __future__ import annotations

from datetime import date
from typing import Sequence

import pandas as pd

from services.mailback.analytics.period_buckets import (
    HistoricalPeriod,
    anchor_date,
    date_to_period_bucket,
    normalize_bucket_ts,
    period_bucket_starts,
)


def aggregate_by_period_buckets(
    df: pd.DataFrame,
    period: HistoricalPeriod,
    *,
    date_column: str,
    value_columns: Sequence[str],
    group_columns: Sequence[str] = (),
    anchor: date | None = None,
) -> tuple[list[pd.Timestamp], pd.DataFrame]:
    """Map rows to period buckets, sum value columns, filter to the rolling window."""
    anchor_d = anchor_date(anchor)
    buckets = period_bucket_starts(period, anchor_d)
    metric_cols = list(value_columns)
    group_cols = list(group_columns)
    out_cols = ["bucket", *group_cols, *metric_cols]

    if df.empty:
        return buckets, pd.DataFrame(columns=out_cols)

    work = df.copy()
    work["bucket"] = work[date_column].map(
        lambda value: date_to_period_bucket(value, period)
    )
    work = work.dropna(subset=["bucket"])
    bucket_set = {normalize_bucket_ts(bucket) for bucket in buckets}
    work["bucket"] = work["bucket"].map(normalize_bucket_ts)
    work = work[work["bucket"].isin(bucket_set)]

    if work.empty:
        return buckets, pd.DataFrame(columns=out_cols)

    aggregated = (
        work.groupby(["bucket", *group_cols], as_index=False)[metric_cols]
        .sum()
        .astype({col: int for col in metric_cols})
    )
    return buckets, aggregated
