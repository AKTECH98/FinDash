"""Gmail message metadata helpers."""

from __future__ import annotations

import re
from datetime import datetime, timezone
from typing import TypedDict


class GmailVerificationFields(TypedDict):
    gmail_message_id: str
    gmail_thread_id: str
    rfc822_message_id: str
    sender: str
    snippet: str


def _header_value(msg: dict, name: str) -> str:
    payload = msg.get("payload") or {}
    for header in payload.get("headers") or []:
        if str(header.get("name", "")).lower() == name.lower():
            return str(header.get("value") or "").strip()
    return ""


def message_gmail_id(msg: dict) -> str:
    """Gmail API message id."""
    return str(msg.get("id") or "").strip()


def message_thread_id(msg: dict) -> str:
    """Gmail API thread id for direct web links."""
    thread_id = str(msg.get("threadId") or "").strip()
    if thread_id:
        return thread_id
    return _header_value(msg, "Thread-ID")


def message_rfc822_id(msg: dict) -> str:
    """RFC822 Message-ID header for precise Gmail search."""
    return _header_value(msg, "Message-ID")


def message_from_address(msg: dict) -> str:
    """Extract the sender email from the Gmail From header."""
    raw = _header_value(msg, "From")
    if not raw:
        return ""
    match = re.search(r"[\w.+-]+@[\w.-]+\.\w+", raw)
    return match.group(0).lower() if match else raw.strip().lower()


_EMAIL_RE = re.compile(r"[\w.+-]+@[\w.-]+\.\w+")


def message_to_addresses(msg: dict) -> str:
    """Extract recipient email addresses from the Gmail To header."""
    raw = _header_value(msg, "To")
    if not raw:
        return ""
    addresses = [match.group(0).lower() for match in _EMAIL_RE.finditer(raw)]
    if addresses:
        return ", ".join(addresses)
    return raw.strip().lower()


def message_snippet(msg: dict) -> str:
    """Gmail preview snippet."""
    return str(msg.get("snippet") or "").strip()


def message_received_at(msg: dict) -> str:
    """ISO-8601 UTC timestamp from Gmail internalDate (milliseconds)."""
    raw = msg.get("internalDate")
    if not raw:
        return ""
    try:
        ms = int(raw)
    except (TypeError, ValueError):
        return ""
    dt = datetime.fromtimestamp(ms / 1000.0, tz=timezone.utc)
    return dt.strftime("%Y-%m-%dT%H:%M:%SZ")


def gmail_verification_fields(msg: dict) -> GmailVerificationFields:
    """Phase 2 Gmail identifiers for verification links and storage."""
    gmail_id = message_gmail_id(msg)
    return {
        "gmail_message_id": gmail_id,
        "gmail_thread_id": message_thread_id(msg),
        "rfc822_message_id": message_rfc822_id(msg),
        "sender": message_from_address(msg),
        "snippet": message_snippet(msg),
    }
