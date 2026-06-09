"""Tests for on-demand Gmail message inspector use case."""

from __future__ import annotations

import base64
from unittest.mock import MagicMock

from services.mailback.use_cases.get_gmail_message_inspector import (
    build_live_inspector_detail,
    downloadable_rows,
    fetch_matching_gmail_messages,
    plain_body_excerpt,
)


def _msg(
    *,
    gmail_id: str = "seed-1",
    thread_id: str = "thread-1",
    rfc822: str = "<abc@example.com>",
    subject: str = "Monthly report",
    internal_date: str = "1715846400000",
    body: str = "Download your report here",
) -> dict:
    encoded = base64.urlsafe_b64encode(body.encode("utf-8")).decode("ascii")
    return {
        "id": gmail_id,
        "threadId": thread_id,
        "internalDate": internal_date,
        "snippet": "Report ready",
        "labelIds": ["INBOX", "CATEGORY_UPDATES"],
        "payload": {
            "mimeType": "multipart/alternative",
            "parts": [
                {
                    "mimeType": "text/plain",
                    "body": {"data": encoded},
                }
            ],
            "headers": [
                {"name": "Subject", "value": subject},
                {"name": "From", "value": "donotreply@camsonline.com"},
                {"name": "Message-ID", "value": rfc822},
            ],
        },
    }


def test_plain_body_excerpt_returns_plain_text() -> None:
    excerpt = plain_body_excerpt(_msg(body="Plain body text"))
    assert excerpt == "Plain body text"


def test_downloadable_rows_empty_for_plain_only_message() -> None:
    assert downloadable_rows(_msg(body="No links here")) == ()


def test_build_live_inspector_detail_includes_labels_and_excerpt() -> None:
    client = MagicMock()
    seed = _msg(gmail_id="seed-1")
    client.fetch_message.return_value = seed
    client.search_by_query.return_value = []
    client.fetch_thread_messages.return_value = [seed]

    detail = build_live_inspector_detail(client, "seed-1")

    assert detail is not None
    assert detail.gmail_message_id == "seed-1"
    assert detail.labels == ("INBOX", "CATEGORY_UPDATES")
    assert detail.plain_body_excerpt == "Download your report here"
    assert detail.thread_matches == ()
    client.fetch_message.assert_called_once()


def test_build_live_inspector_detail_reuses_seed_without_second_fetch() -> None:
    client = MagicMock()
    seed = _msg(gmail_id="seed-1")
    client.fetch_message.return_value = seed
    client.search_by_query.return_value = []
    client.fetch_thread_messages.return_value = [seed]

    build_live_inspector_detail(client, "seed-1")

    client.fetch_message.assert_called_once_with("seed-1", fmt="full")


def test_fetch_matching_gmail_messages_dedupes_seed_rfc822_and_thread() -> None:
    client = MagicMock()
    seed = _msg(gmail_id="seed-1")
    duplicate = _msg(gmail_id="dup-1")
    thread_sibling = _msg(gmail_id="thread-2", subject="Re: Monthly report")

    client.fetch_message.side_effect = lambda mid, fmt="full": {
        "seed-1": seed,
        "dup-1": duplicate,
    }[mid]
    client.search_by_query.return_value = [{"id": "dup-1"}, {"id": "seed-1"}]
    client.fetch_thread_messages.return_value = [seed, thread_sibling]

    rows = fetch_matching_gmail_messages(client, "seed-1")

    assert [row.gmail_message_id for row in rows] == ["dup-1", "seed-1", "thread-2"]
    assert {row.match_source for row in rows} == {"seed", "rfc822", "thread"}
    client.search_by_query.assert_called_once_with("rfc822msgid:abc@example.com")
    client.fetch_thread_messages.assert_called_once_with("thread-1")


def test_fetch_matching_gmail_messages_can_skip_thread() -> None:
    client = MagicMock()
    seed = _msg(gmail_id="seed-1")
    client.fetch_message.return_value = seed
    client.search_by_query.return_value = []

    rows = fetch_matching_gmail_messages(client, "seed-1", include_thread=False)

    assert len(rows) == 1
    assert rows[0].gmail_message_id == "seed-1"
    client.fetch_thread_messages.assert_not_called()


def test_fetch_matching_gmail_messages_with_seed_msg_skips_seed_fetch() -> None:
    client = MagicMock()
    seed = _msg(gmail_id="seed-1")
    client.search_by_query.return_value = []
    client.fetch_thread_messages.return_value = [seed]

    rows = fetch_matching_gmail_messages(
        client,
        "seed-1",
        include_thread=False,
        seed_msg=seed,
    )

    assert len(rows) == 1
    client.fetch_message.assert_not_called()
