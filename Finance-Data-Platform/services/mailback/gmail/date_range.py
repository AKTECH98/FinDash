"""Gmail search date range helpers (after:/before: operators)."""

from __future__ import annotations

import os
from datetime import date, datetime, timedelta


def parse_env_date(name: str) -> date | None:
    """Parse YYYY-MM-DD from an environment variable, or return None if unset."""
    raw = os.getenv(name, "").strip()
    if not raw:
        return None
    try:
        return datetime.strptime(raw, "%Y-%m-%d").date()
    except ValueError as exc:
        raise ValueError(
            f"{name} must be YYYY-MM-DD (got {raw!r})"
        ) from exc


def resolve_search_dates(
    date_from: date | None = None,
    date_to: date | None = None,
    *,
    today: date | None = None,
) -> tuple[date, date]:
    """
    Resolve inclusive search bounds.

    - No dates given → yesterday through today (2-day window).
    - Only date_from → from through today.
    - Only date_to → from beginning through date_to (use date_to as single day if no from).
    - Both → inclusive range (date_from <= date_to).
    """
    today = today or date.today()
    env_from = parse_env_date("GMAIL_DATE_FROM")
    env_to = parse_env_date("GMAIL_DATE_TO")

    start = date_from if date_from is not None else env_from
    end = date_to if date_to is not None else env_to

    if start is None and end is None:
        return today - timedelta(days=1), today
    if start is None:
        start = end  # type: ignore[assignment]
    if end is None:
        end = today
    if start > end:
        raise ValueError(f"date_from {start} must be on or before date_to {end}")
    return start, end


def gmail_date_query_clauses(date_from: date, date_to: date) -> str:
    """
    Build Gmail ``after:`` / ``before:`` clauses for an inclusive date range.

    ``before`` uses the day after date_to (Gmail ``before`` is exclusive).
    """
    after = f"after:{date_from.strftime('%Y/%m/%d')}"
    before_day = date_to + timedelta(days=1)
    before = f"before:{before_day.strftime('%Y/%m/%d')}"
    return f"{after} {before}"


def format_date_range_label(date_from: date, date_to: date) -> str:
    if date_from == date_to:
        return date_from.isoformat()
    return f"{date_from.isoformat()} → {date_to.isoformat()}"


def search_date_range_label(
    date_from: date | None = None,
    date_to: date | None = None,
) -> str:
    """Human-readable label for the active Gmail search window."""
    start, end = resolve_search_dates(date_from, date_to)
    return format_date_range_label(start, end)
