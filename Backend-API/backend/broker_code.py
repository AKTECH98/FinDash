"""Normalize and validate distributor ARN values (stored as broker_code)."""

from __future__ import annotations

# Placeholder values from registrar extracts — not real ARNs
INVALID_BROKER_CODES = frozenset({"0", "NOT PROVIDED", "NOTPROVIDED"})


def normalize_broker_code(raw: str | None) -> str:
    """Return a clean broker_code or empty string when value is not a real ARN."""
    value = (raw or "").strip()
    if not value:
        return ""
    upper = value.upper()
    if value == "0" or upper in INVALID_BROKER_CODES:
        return ""
    return value


def is_valid_broker_code(raw: str | None) -> bool:
    return bool(normalize_broker_code(raw))


def sql_valid_broker_clause(column: str = "broker_code") -> str:
    """SQL fragment: column is a usable ARN (for WHERE clauses)."""
    return (
        f"{column} IS NOT NULL "
        f"AND TRIM({column}) != '' "
        f"AND TRIM({column}) NOT IN ('0', 'NOT PROVIDED')"
    )
