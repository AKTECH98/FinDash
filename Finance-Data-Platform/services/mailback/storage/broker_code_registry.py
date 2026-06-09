"""Per-report broker/agent column mapping for mailback metadata extraction."""

from __future__ import annotations

import os
import re

from services.mailback.storage.metadata_normalize import (
    report_no_from_cams_filename,
    report_no_from_filename,
)

# Normalized column names (after normalize_col_names). None = explicitly no broker column.
REPORT_BROKER_COLUMNS: dict[str, tuple[str, ...] | None] = {
    # CAMS DBF
    "WBR2": ("brokcode",),
    "WBR4": ("brokcode", "broker_cod"),
    "WBR9": ("broker_cod",),
    "WBR22": ("brok_dlr_c",),
    "WBR39": None,
    "WBR49": None,
    # KFintech CSV
    "MFSD201": ("agent_code",),
    "MFSD307": ("agent_code",),
    # AUM layout: `Agent Code` holds ARN; `Broker Code` is often empty or "NOT PROVIDED"
    "MFSD203": ("agent_code",),
    "MFSD310": ("agent_code",),
    "MFSD211": ("broker_code", "agent_code"),
    "MFSD311": ("broker_code", "agent_code"),
    "MFSD243": ("agentcode", "agent_code"),
    "MFSD313": ("agentcode", "agent_code"),
}

GLOBAL_BROKER_COLUMN_FALLBACK: tuple[str, ...] = (
    "agent_code",
    "agentcode",
    "broker_cod",
    "brokcode",
    "broker_code",
    "brok_dlr_c",
)

_ARN_PREFIX = re.compile(r"^ARN-", re.IGNORECASE)

# KFintech subscription filenames without MFSD### prefix
_KFINTECH_LAYOUT_PATTERNS: tuple[tuple[re.Pattern[str], str], ...] = (
    (re.compile(r"UM\d+\.csv$", re.IGNORECASE), "MFSD310"),
    (re.compile(r"ST\d+\.csv$", re.IGNORECASE), "MFSD311"),
    (re.compile(r"WBTRN", re.IGNORECASE), "MFSD201"),
    (re.compile(r"WBCUM", re.IGNORECASE), "MFSD203"),
    (re.compile(r"WBMST", re.IGNORECASE), "MFSD211"),
    (re.compile(r"WSREG", re.IGNORECASE), "MFSD313"),
)


def looks_like_broker_code(value: object) -> bool:
    """True when value looks like a distributor ARN (e.g. ARN-358624)."""
    if value is None:
        return False
    text = str(value).strip()
    if not text:
        return False
    return bool(_ARN_PREFIX.match(text))


def _normalize_report_key(report_no: str | None) -> str | None:
    if not report_no:
        return None
    key = str(report_no).strip().upper()
    return key or None


def report_key_from_filename(filename: str) -> str | None:
    """Detect WBR## / MFSD### from an extracted filename."""
    name = os.path.basename(filename)
    kfintech = report_no_from_filename(name)
    if kfintech:
        return kfintech
    cams = report_no_from_cams_filename(name)
    if cams:
        return cams
    upper = name.upper()
    for pattern, report_key in _KFINTECH_LAYOUT_PATTERNS:
        if pattern.search(upper):
            return report_key
    return None


def detect_report_key(
    filename: str,
    report_no_hint: str | None = None,
) -> str | None:
    """
    Resolve report key for broker extraction.

    Prefers DB metadata hint when valid; otherwise parses the filename.
    """
    hint = _normalize_report_key(report_no_hint)
    if hint and hint in REPORT_BROKER_COLUMNS:
        return hint
    from_file = report_key_from_filename(filename)
    if from_file:
        return from_file
    return hint


def broker_columns_for_report(report_key: str | None) -> tuple[str, ...] | None:
    """
    Return ordered normalized broker columns for a report key.

    None means the report has no broker column (skip extraction).
    Empty tuple means unknown report — caller should use global fallback.
    """
    key = _normalize_report_key(report_key)
    if not key:
        return GLOBAL_BROKER_COLUMN_FALLBACK
    if key not in REPORT_BROKER_COLUMNS:
        return GLOBAL_BROKER_COLUMN_FALLBACK
    return REPORT_BROKER_COLUMNS[key]


def columns_for_path(
    filename: str,
    report_no_hint: str | None = None,
) -> tuple[str, ...] | None:
    """Broker columns to use for one extracted file, or None to skip."""
    report_key = detect_report_key(filename, report_no_hint)
    return broker_columns_for_report(report_key)
