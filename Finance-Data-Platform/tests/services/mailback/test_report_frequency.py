"""Tests for local catalog report frequency period aggregation."""

from __future__ import annotations

from datetime import date

import pandas as pd

from services.mailback.analytics.report_chart_colors import report_no_color_map
from services.mailback.analytics.report_frequency import report_frequency_by_period

_ANCHOR = date(2026, 5, 24)


def test_report_frequency_by_period_daily_aggregates_two_days() -> None:
    freq_df = pd.DataFrame(
        [
            {"bucket_date": "2026-05-23", "report_no": "WBR39", "count": 2},
            {"bucket_date": "2026-05-23", "report_no": "WBR2", "count": 1},
            {"bucket_date": "2026-05-24", "report_no": "WBR39", "count": 1},
        ]
    )

    result = report_frequency_by_period(freq_df, "daily", anchor=_ANCHOR)

    assert set(result["label"]) == {
        "May 18",
        "May 19",
        "May 20",
        "May 21",
        "May 22",
        "May 23",
        "May 24",
    }
    may23 = result[result["label"] == "May 23"]
    assert int(may23.loc[may23["report_no"] == "WBR39", "count"].iloc[0]) == 2
    assert int(may23.loc[may23["report_no"] == "WBR2", "count"].iloc[0]) == 1
    may24 = result[result["label"] == "May 24"]
    assert int(may24.loc[may24["report_no"] == "WBR39", "count"].iloc[0]) == 1


def test_report_frequency_by_period_excludes_old_rows() -> None:
    freq_df = pd.DataFrame(
        [
            {"bucket_date": "2026-05-16", "report_no": "WBR39", "count": 9},
            {"bucket_date": "2026-05-24", "report_no": "WBR39", "count": 1},
        ]
    )

    result = report_frequency_by_period(freq_df, "daily", anchor=_ANCHOR)

    assert result["count"].sum() == 1
    assert int(result.loc[result["label"] == "May 24", "count"].sum()) == 1


def test_report_frequency_by_period_fills_empty_buckets() -> None:
    freq_df = pd.DataFrame(
        [{"bucket_date": "2026-05-24", "report_no": "WBR9", "count": 4}]
    )

    result = report_frequency_by_period(freq_df, "daily", anchor=_ANCHOR)

    assert len(result["label"].unique()) == 7
    assert int(result.loc[result["label"] == "May 24", "count"].iloc[0]) == 4
    zero_labels = result[result["label"] != "May 24"]
    assert (zero_labels["count"] == 0).all()


def test_report_no_color_map_is_stable_across_frames() -> None:
    cams = pd.DataFrame([{"report_no": "WBR39", "count": 2}])
    kf = pd.DataFrame([{"report_no": "WBR9", "count": 1}])
    freq = pd.DataFrame([{"report_no": "WBR2", "count": 1}])

    colors = report_no_color_map(cams, kf, freq)

    assert set(colors) == {"WBR39", "WBR9", "WBR2"}
    assert colors["WBR39"] == colors["WBR39"]
    again = report_no_color_map(kf, cams, freq)
    assert colors == again
