"""Tests for Gmail date range query building."""

from __future__ import annotations

from datetime import date

import pytest

from services.mailback.gmail.date_range import (
    format_date_range_label,
    gmail_date_query_clauses,
    resolve_search_dates,
    search_date_range_label,
)
from services.mailback.config import build_gmail_query


def test_default_yesterday_through_today() -> None:
    start, end = resolve_search_dates(today=date(2026, 5, 19))
    assert start == date(2026, 5, 18)
    assert end == date(2026, 5, 19)
    clauses = gmail_date_query_clauses(start, end)
    assert clauses == "after:2026/05/18 before:2026/05/20"
    assert format_date_range_label(start, end) == "2026-05-18 → 2026-05-19"


def test_explicit_range() -> None:
    start, end = resolve_search_dates(
        date(2026, 5, 1),
        date(2026, 5, 10),
        today=date(2026, 5, 19),
    )
    assert start == date(2026, 5, 1)
    assert end == date(2026, 5, 10)
    assert gmail_date_query_clauses(start, end) == (
        "after:2026/05/01 before:2026/05/11"
    )


def test_from_only_uses_today_as_end() -> None:
    start, end = resolve_search_dates(
        date(2026, 5, 15),
        None,
        today=date(2026, 5, 19),
    )
    assert start == date(2026, 5, 15)
    assert end == date(2026, 5, 19)


def test_invalid_range_raises() -> None:
    with pytest.raises(ValueError, match="on or before"):
        resolve_search_dates(date(2026, 5, 20), date(2026, 5, 1))


def test_search_date_range_label_single_day() -> None:
    assert search_date_range_label(
        date(2026, 5, 19),
        date(2026, 5, 19),
    ) == "2026-05-19"


def test_build_gmail_query_includes_date_clauses() -> None:
    q = build_gmail_query(
        "from:test@example.com",
        date_from=date(2026, 5, 19),
        date_to=date(2026, 5, 19),
    )
    assert "from:test@example.com" in q
    assert "after:2026/05/19" in q
    assert "before:2026/05/20" in q
