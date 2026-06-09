"""Detect report file origin (CAMS vs KFintech) from Gmail message headers."""

from __future__ import annotations

from services.mailback.config import (
    FILE_ORIGIN_CAMS,
    FILE_ORIGIN_KFINTECH,
    KFINTECH_SENDER,
)
from services.mailback.gmail.message_meta import message_from_address


def detect_file_origin(msg: dict) -> str:
    """Return FILE_ORIGIN_CAMS or FILE_ORIGIN_KFINTECH based on sender."""
    addr = message_from_address(msg)
    if KFINTECH_SENDER in addr or "kfintech.com" in addr:
        return FILE_ORIGIN_KFINTECH
    if "camsonline.com" in addr:
        return FILE_ORIGIN_CAMS
    return FILE_ORIGIN_CAMS
