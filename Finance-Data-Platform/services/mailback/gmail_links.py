"""Gmail deep-link helpers for dashboard email verification."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from urllib.parse import quote


def build_gmail_thread_url(
    thread_id: str,
    *,
    account_index: int = 0,
) -> str:
    """Open a specific Gmail thread directly."""
    cleaned = (thread_id or "").strip()
    if not cleaned:
        return ""
    return f"https://mail.google.com/mail/u/{account_index}/#all/{quote(cleaned, safe='')}"


def rfc822_search_query(rfc822_message_id: str) -> str:
    """Gmail search query for an RFC822 Message-ID header value."""
    cleaned = (rfc822_message_id or "").strip().strip("<>")
    if not cleaned:
        return ""
    return f"rfc822msgid:{cleaned}"


def build_gmail_rfc822_search_url(
    rfc822_message_id: str,
    *,
    account_index: int = 0,
) -> str:
    """Search Gmail for the exact RFC822 Message-ID header value."""
    query = rfc822_search_query(rfc822_message_id)
    if not query:
        return ""
    return f"https://mail.google.com/mail/u/{account_index}/#search/{quote(query)}"


def build_gmail_search_url(
    subject: str,
    sender: str = "",
    *,
    account_index: int = 0,
) -> str:
    """Build a Gmail search URL from subject and optional sender."""
    cleaned_subject = (subject or "").strip()
    if not cleaned_subject:
        return ""

    cleaned_sender = (sender or "").strip()
    if cleaned_sender:
        query = f'from:{cleaned_sender} subject:"{cleaned_subject}"'
    else:
        query = f'subject:"{cleaned_subject}"'

    return (
        f"https://mail.google.com/mail/u/{account_index}/#search/{quote(query)}"
    )


def _parse_received_day(received_at: str) -> tuple[datetime, datetime] | None:
    text = (received_at or "").strip()
    if not text:
        return None
    normalized = text.replace("Z", "+00:00")
    try:
        dt = datetime.fromisoformat(normalized)
    except ValueError:
        return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    day_start = dt.astimezone(timezone.utc).replace(
        hour=0, minute=0, second=0, microsecond=0
    )
    return day_start, day_start + timedelta(days=1)


def build_gmail_narrow_search_url(
    subject: str,
    received_at: str,
    sender: str = "",
    *,
    account_index: int = 0,
) -> str:
    """Subject search narrowed to the mail-received calendar day."""
    cleaned_subject = (subject or "").strip()
    if not cleaned_subject:
        return ""

    window = _parse_received_day(received_at)
    if window is None:
        return build_gmail_search_url(
            cleaned_subject,
            sender,
            account_index=account_index,
        )

    day_start, next_day = window
    after = f"after:{day_start.year}/{day_start.month}/{day_start.day}"
    before = f"before:{next_day.year}/{next_day.month}/{next_day.day}"
    cleaned_sender = (sender or "").strip()
    if cleaned_sender:
        query = (
            f'from:{cleaned_sender} subject:"{cleaned_subject}" {after} {before}'
        )
    else:
        query = f'subject:"{cleaned_subject}" {after} {before}'

    return (
        f"https://mail.google.com/mail/u/{account_index}/#search/{quote(query)}"
    )


def build_gmail_verify_url(
    *,
    subject: str = "",
    sender: str = "",
    received_at: str = "",
    gmail_thread_id: str = "",
    rfc822_message_id: str = "",
    account_index: int = 0,
) -> str:
    """Best-effort Gmail link: thread, RFC822 id, sender+date, sender+subject, subject."""
    thread_url = build_gmail_thread_url(
        gmail_thread_id,
        account_index=account_index,
    )
    if thread_url:
        return thread_url

    rfc822_url = build_gmail_rfc822_search_url(
        rfc822_message_id,
        account_index=account_index,
    )
    if rfc822_url:
        return rfc822_url

    if (subject or "").strip() and (received_at or "").strip():
        narrow_url = build_gmail_narrow_search_url(
            subject,
            received_at,
            sender,
            account_index=account_index,
        )
        if narrow_url:
            return narrow_url

    if (subject or "").strip() and (sender or "").strip():
        subject_sender_url = build_gmail_search_url(
            subject,
            sender,
            account_index=account_index,
        )
        if subject_sender_url:
            return subject_sender_url

    return build_gmail_search_url(
        subject,
        sender,
        account_index=account_index,
    )
