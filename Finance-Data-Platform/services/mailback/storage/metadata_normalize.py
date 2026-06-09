"""Map parsed email metadata dicts into reports table column keys."""

from __future__ import annotations

import os
import re

from services.mailback.config import FILE_ORIGIN_KFINTECH

_MFSD_REPORT_NO = re.compile(r"^MFSD\d+$", re.IGNORECASE)
_CAMS_REPORT_SUFFIX = re.compile(r"R(\d+)\.dbf$", re.IGNORECASE)

# Parsed broker/email fields are not persisted; distributor identity is messages.gmail_to.
_STRIP_KEYS = frozenset({"broker_name", "email", "distributor_email"})


def report_no_from_filename(filename: str) -> str | None:
    """
    Extract MFSD### report code from a KFintech extracted CSV filename.

    Examples: MFSD201_WBTRN....csv → MFSD201; subscription ST/UM names → None.
    """
    stem = os.path.splitext(os.path.basename(filename))[0]
    prefix = stem.split("_", 1)[0]
    if _MFSD_REPORT_NO.fullmatch(prefix):
        return prefix.upper()
    return None


def report_no_from_cams_filename(filename: str) -> str | None:
    """
    Extract WBR## report code from a CAMS extracted DBF filename.

    Examples: 17052026064236_211878130R9.dbf → WBR9; ...R22.dbf → WBR22.
    """
    match = _CAMS_REPORT_SUFFIX.search(os.path.basename(filename))
    if not match:
        return None
    return f"WBR{match.group(1)}"


def _ref_from_subject(subject: str) -> str | None:
    """Extract WBMST/WBTRN-style ref from subject."""
    match = re.search(r"\b(WB[A-Z]{3}\d+)\b", subject, re.IGNORECASE)
    return match.group(1).upper() if match else None


def normalize_metadata_for_db(
    origin: str,
    metadata: dict[str, str],
    subject: str = "",
) -> dict[str, str]:
    """
    Normalize parser output to keys expected by ReportDB.upsert_message_metadata.

    Uses downloadurl (lowercase) for download_url column mapping in upsert.
    """
    if not metadata and origin != FILE_ORIGIN_KFINTECH:
        return {}

    out: dict[str, str] = {
        key: value for key, value in metadata.items() if key not in _STRIP_KEYS
    }

    # KFintech label alias → DB column key
    if "report_description" in out and not out.get("report_title"):
        out["report_title"] = out["report_description"]

    if not out.get("report_request_no") and subject:
        ref = _ref_from_subject(subject)
        if ref:
            out["report_request_no"] = ref

    return out
