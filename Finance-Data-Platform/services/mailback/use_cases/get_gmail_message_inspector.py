"""On-demand Gmail message inspection for the Email Preview dashboard."""

from __future__ import annotations

import base64
import re
from dataclasses import dataclass
from html import unescape
from typing import Any

from bs4 import BeautifulSoup

from services.mailback.config import DOWNLOAD_DIR, GMAIL_ACCOUNT_INDEX
from services.mailback.gmail import GmailClient
from services.mailback.gmail.auth import authenticate_local
from services.mailback.gmail.downloadables import collect_download_specs
from services.mailback.gmail.message_meta import (
    gmail_verification_fields,
    message_gmail_id,
    message_received_at,
    message_thread_id,
)
from services.mailback.gmail.utils import walk_mime_parts
from services.mailback.gmail_links import build_gmail_verify_url, rfc822_search_query
from services.mailback.pipeline.eligibility import message_subject

PLAIN_BODY_EXCERPT_MAX = 2000


@dataclass(frozen=True)
class GmailMessageSummary:
    gmail_message_id: str
    gmail_thread_id: str
    rfc822_message_id: str
    subject: str
    sender: str
    received_at: str
    snippet: str
    labels: tuple[str, ...]
    match_source: str
    gmail_url: str


@dataclass(frozen=True)
class DownloadableRow:
    kind: str
    source_name: str
    link_url: str


@dataclass(frozen=True)
class EmailInspectorLiveDetail:
    gmail_message_id: str
    gmail_thread_id: str
    rfc822_message_id: str
    subject: str
    sender: str
    received_at: str
    snippet: str
    labels: tuple[str, ...]
    gmail_url: str
    downloadables: tuple[DownloadableRow, ...]
    plain_body_excerpt: str
    thread_matches: tuple[GmailMessageSummary, ...]


def _summarize_message(msg: dict, *, match_source: str) -> GmailMessageSummary:
    verification = gmail_verification_fields(msg)
    gmail_id = message_gmail_id(msg)
    thread_id = message_thread_id(msg)
    subject = message_subject(msg)
    return GmailMessageSummary(
        gmail_message_id=gmail_id,
        gmail_thread_id=thread_id,
        rfc822_message_id=verification["rfc822_message_id"],
        subject=subject,
        sender=verification["sender"],
        received_at=message_received_at(msg),
        snippet=verification["snippet"],
        labels=tuple(str(label) for label in (msg.get("labelIds") or [])),
        match_source=match_source,
        gmail_url=build_gmail_verify_url(
            subject=subject,
            sender=verification["sender"],
            received_at=message_received_at(msg),
            gmail_thread_id=thread_id,
            rfc822_message_id=verification["rfc822_message_id"],
            account_index=GMAIL_ACCOUNT_INDEX,
        ),
    )


def _collapse_whitespace(text: str) -> str:
    return re.sub(r"\s+", " ", (text or "").strip())


def _plain_text_from_payload(payload: dict) -> str:
    parts = payload.get("parts", []) or [payload]
    plain_body = ""
    html_body = ""

    for part in walk_mime_parts(parts):
        mime = part.get("mimeType", "")
        data = part.get("body", {}).get("data", "")
        if not data:
            continue
        decoded = base64.urlsafe_b64decode(data).decode("utf-8", errors="replace")
        if mime == "text/plain" and not plain_body:
            plain_body = decoded
        elif mime == "text/html" and not html_body:
            html_body = decoded

    if plain_body:
        return _collapse_whitespace(plain_body)
    if html_body:
        text = BeautifulSoup(html_body, "html.parser").get_text(" ", strip=True)
        return _collapse_whitespace(unescape(text))
    return ""


def plain_body_excerpt(msg: dict, *, max_chars: int = PLAIN_BODY_EXCERPT_MAX) -> str:
    """Return a truncated plain-text preview; never HTML."""
    payload = msg.get("payload") or {}
    text = _plain_text_from_payload(payload)
    if len(text) <= max_chars:
        return text
    return f"{text[: max_chars - 1].rstrip()}…"


def downloadable_rows(msg: dict) -> tuple[DownloadableRow, ...]:
    rows: list[DownloadableRow] = []
    for spec in collect_download_specs(msg):
        rows.append(
            DownloadableRow(
                kind=spec.kind,
                source_name=spec.source_name,
                link_url=str(spec.link_url or ""),
            )
        )
    return tuple(rows)


def fetch_matching_gmail_messages(
    client: GmailClient,
    message_id: str,
    *,
    include_thread: bool = True,
    seed_msg: dict | None = None,
) -> list[GmailMessageSummary]:
    """Fetch the seed message and any Gmail matches by RFC822 id or thread."""
    cleaned_id = (message_id or "").strip()
    if not cleaned_id:
        raise ValueError("message_id is required")

    summaries: dict[str, GmailMessageSummary] = {}

    def add_message(msg: dict, match_source: str) -> None:
        gmail_id = message_gmail_id(msg)
        if not gmail_id:
            return
        if gmail_id in summaries:
            return
        summaries[gmail_id] = _summarize_message(msg, match_source=match_source)

    seed = seed_msg if seed_msg is not None else client.fetch_message(cleaned_id, fmt="full")
    add_message(seed, "seed")

    verification = gmail_verification_fields(seed)
    query = rfc822_search_query(verification["rfc822_message_id"])
    if query:
        for stub in client.search_by_query(query):
            stub_id = str(stub.get("id") or "").strip()
            if not stub_id or stub_id in summaries:
                continue
            msg = client.fetch_message(stub_id, fmt="full")
            add_message(msg, "rfc822")

    if include_thread:
        thread_id = message_thread_id(seed)
        for msg in client.fetch_thread_messages(thread_id):
            add_message(msg, "thread")

    return sorted(
        summaries.values(),
        key=lambda row: (row.received_at or "", row.gmail_message_id),
    )


def build_live_inspector_detail(
    client: GmailClient,
    message_id: str,
) -> EmailInspectorLiveDetail | None:
    """Build live inspector payload from Gmail for one message_id."""
    cleaned_id = (message_id or "").strip()
    if not cleaned_id or cleaned_id == "—":
        return None

    try:
        msg = client.fetch_message(cleaned_id, fmt="full")
    except Exception:
        return None

    summary = _summarize_message(msg, match_source="seed")
    thread_matches = fetch_matching_gmail_messages(
        client,
        cleaned_id,
        include_thread=True,
        seed_msg=msg,
    )
    other_matches = tuple(
        row for row in thread_matches if row.gmail_message_id != summary.gmail_message_id
    )

    return EmailInspectorLiveDetail(
        gmail_message_id=summary.gmail_message_id,
        gmail_thread_id=summary.gmail_thread_id,
        rfc822_message_id=summary.rfc822_message_id,
        subject=summary.subject,
        sender=summary.sender,
        received_at=summary.received_at,
        snippet=summary.snippet,
        labels=summary.labels,
        gmail_url=summary.gmail_url,
        downloadables=downloadable_rows(msg),
        plain_body_excerpt=plain_body_excerpt(msg),
        thread_matches=other_matches,
    )


def fetch_live_gmail_inspector(message_id: str) -> EmailInspectorLiveDetail | None:
    """Fetch live Gmail inspector data using the local OAuth token."""
    client = GmailClient(authenticate_local(), DOWNLOAD_DIR)
    return build_live_inspector_detail(client, message_id)


def inspector_downloadables_table(
    detail: EmailInspectorLiveDetail,
) -> list[dict[str, Any]]:
    return [
        {
            "Kind": row.kind,
            "Name": row.source_name,
            "URL": row.link_url or "—",
        }
        for row in detail.downloadables
    ]


def inspector_thread_table(
    matches: tuple[GmailMessageSummary, ...],
) -> list[dict[str, Any]]:
    return [
        {
            "Message ID": row.gmail_message_id,
            "Source": row.match_source,
            "Subject": row.subject,
            "Received": row.received_at or "—",
        }
        for row in matches
    ]
