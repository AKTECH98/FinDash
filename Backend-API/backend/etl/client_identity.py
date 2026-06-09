"""
client_identity.py — Stable client_uid from PAN / guardian / folio.
"""

from __future__ import annotations

import re

_PAN_RE = re.compile(r"^[A-Z]{5}[0-9]{4}[A-Z]$")


def normalize_pan(pan: str | None) -> str:
    return re.sub(r"\s+", "", (pan or "").strip().upper())


def normalize_name_slug(name: str | None) -> str:
    slug = re.sub(r"[^A-Z0-9]", "", (name or "").strip().upper())
    return slug[:48] if slug else "UNKNOWN"


def is_valid_pan(pan: str) -> bool:
    p = normalize_pan(pan)
    return bool(p and _PAN_RE.match(p))


def is_minor(tax_status: str | None, pan: str | None, guardian_pan: str | None) -> bool:
    """True when G-{guardian}-{name} applies; skipped when own PAN is valid."""
    ts = (tax_status or "").upper()
    if "MINOR" in ts:
        return True
    g = normalize_pan(guardian_pan)
    p = normalize_pan(pan)
    if g and p and g != p:
        return True
    if g and not p:
        return True
    return False


def resolve_client_uid(
    *,
    pan: str = "",
    guardian_pan: str = "",
    investor_name: str = "",
    tax_status: str = "",
    registrar: str = "",
    folio_no: str = "",
    seq: int = 0,
) -> tuple[str, str, str]:
    """
    Return (client_uid, guardian_pan_normalized, pan_status).
    pan_status: 'ok' | 'needs_update'
    """
    pan_n = normalize_pan(pan)
    guard_n = normalize_pan(guardian_pan)
    name_slug = normalize_name_slug(investor_name)

    if is_valid_pan(pan_n):
        return f"P-{pan_n}", guard_n, "ok"

    if is_minor(tax_status, pan_n, guard_n):
        g = guard_n or pan_n
        if is_valid_pan(g):
            return f"G-{g}-{name_slug}", g, "ok"
        if pan_n:
            return f"G-{pan_n}-{name_slug}", pan_n, "ok"

    folio_key = re.sub(r"[^A-Z0-9]", "", (folio_no or "").upper()) or str(seq)
    reg = (registrar or "UNK").upper()
    return f"TMP-{reg}-{folio_key}", guard_n, "needs_update"


def attach_identity(row: dict, *, seq: int = 0) -> dict:
    """Add client_uid, guardian_pan, pan_status to a parser/ETL row dict."""
    pan = row.get("pan") or ""
    guardian = row.get("guardian_pan") or ""
    uid, gpan, status = resolve_client_uid(
        pan=pan,
        guardian_pan=guardian,
        investor_name=row.get("investor_name") or "",
        tax_status=row.get("tax_status") or "",
        registrar=row.get("registrar") or "",
        folio_no=row.get("folio_no") or "",
        seq=seq,
    )
    row["client_uid"] = uid
    row["guardian_pan"] = gpan
    row["pan_status"] = status
    return row
