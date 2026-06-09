"""Investor UID derivation rules."""

from __future__ import annotations

import re


def normalize_name(name: str) -> str:
    text = name.lower().strip()
    text = re.sub(r"\s+", "_", text)
    text = re.sub(r"[^a-z0-9_]", "", text)
    return text


def derive_investor_uid(
    *,
    pan_no: str | None,
    guard_pan: str | None,
    investor_name: str | None,
) -> str | None:
    pan = (pan_no or "").strip().upper()
    if pan:
        return f"I-{pan}"

    guard = (guard_pan or "").strip().upper()
    name = (investor_name or "").strip()
    if guard and name:
        return f"G-{guard}-{normalize_name(name)}"

    return None
