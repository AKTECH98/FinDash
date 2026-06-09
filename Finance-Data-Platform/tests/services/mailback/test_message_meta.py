"""Tests for Gmail message metadata helpers."""

from __future__ import annotations

from services.mailback.gmail.message_meta import (
    gmail_verification_fields,
    message_from_address,
    message_gmail_id,
    message_rfc822_id,
    message_snippet,
    message_thread_id,
)


def _sample_msg() -> dict:
    return {
        "id": "gmail-msg-1",
        "threadId": "thread-abc",
        "snippet": "Your CAMS statement is ready",
        "payload": {
            "headers": [
                {"name": "From", "value": "CAMS <donotreply@camsonline.com>"},
                {"name": "Message-ID", "value": "<abc123@camsonline.com>"},
            ]
        },
    }


def test_message_gmail_id() -> None:
    assert message_gmail_id(_sample_msg()) == "gmail-msg-1"


def test_message_thread_id_prefers_thread_id_field() -> None:
    assert message_thread_id(_sample_msg()) == "thread-abc"


def test_message_rfc822_id() -> None:
    assert message_rfc822_id(_sample_msg()) == "<abc123@camsonline.com>"


def test_message_from_address_extracts_email() -> None:
    assert message_from_address(_sample_msg()) == "donotreply@camsonline.com"


def test_message_snippet() -> None:
    assert message_snippet(_sample_msg()) == "Your CAMS statement is ready"


def test_gmail_verification_fields() -> None:
    fields = gmail_verification_fields(_sample_msg())
    assert fields == {
        "gmail_message_id": "gmail-msg-1",
        "gmail_thread_id": "thread-abc",
        "rfc822_message_id": "<abc123@camsonline.com>",
        "sender": "donotreply@camsonline.com",
        "snippet": "Your CAMS statement is ready",
    }
