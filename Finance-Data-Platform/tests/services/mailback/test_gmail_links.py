"""Tests for Gmail search URL helpers."""

from __future__ import annotations

from urllib.parse import unquote

from services.mailback.gmail_links import (
    build_gmail_narrow_search_url,
    build_gmail_rfc822_search_url,
    build_gmail_search_url,
    build_gmail_thread_url,
    build_gmail_verify_url,
    rfc822_search_query,
)


def test_build_gmail_search_url_subject_only() -> None:
    url = build_gmail_search_url('WBR2. Investor Transactions for a Period')
    assert url.startswith("https://mail.google.com/mail/u/0/#search/")
    assert "subject%3A%22WBR2." in url
    assert "from%3A" not in url


def test_build_gmail_search_url_with_sender() -> None:
    url = build_gmail_search_url(
        "Monthly report",
        "donotreply@camsonline.com",
    )
    decoded = unquote(url.split("#search/")[-1])
    assert decoded.startswith('from:donotreply@camsonline.com subject:"Monthly report"')


def test_build_gmail_search_url_account_index() -> None:
    url = build_gmail_search_url("Report", account_index=2)
    assert "/mail/u/2/#search/" in url


def test_build_gmail_search_url_empty_subject() -> None:
    assert build_gmail_search_url("") == ""
    assert build_gmail_search_url("   ") == ""


def test_build_gmail_thread_url() -> None:
    url = build_gmail_thread_url("abc123thread", account_index=1)
    assert url == "https://mail.google.com/mail/u/1/#all/abc123thread"


def test_build_gmail_rfc822_search_url() -> None:
    url = build_gmail_rfc822_search_url("<abc@example.com>")
    decoded = unquote(url.split("#search/")[-1])
    assert decoded == "rfc822msgid:abc@example.com"


def test_rfc822_search_query_strips_angle_brackets() -> None:
    assert rfc822_search_query("<abc@example.com>") == "rfc822msgid:abc@example.com"
    assert rfc822_search_query("") == ""


def test_build_gmail_narrow_search_url_includes_date_window() -> None:
    url = build_gmail_narrow_search_url(
        "Monthly report",
        "2026-05-16T05:11:04Z",
    )
    decoded = unquote(url.split("#search/")[-1])
    assert 'subject:"Monthly report"' in decoded
    assert "after:2026/5/16" in decoded
    assert "before:2026/5/17" in decoded


def test_build_gmail_verify_url_prefers_thread_id() -> None:
    url = build_gmail_verify_url(
        subject="Monthly report",
        received_at="2026-05-16T05:11:04Z",
        gmail_thread_id="thread123",
        rfc822_message_id="<abc@example.com>",
    )
    assert url.endswith("#all/thread123")


def test_build_gmail_verify_url_falls_back_to_narrow_search() -> None:
    url = build_gmail_verify_url(
        subject="Monthly report",
        received_at="2026-05-16T05:11:04Z",
    )
    decoded = unquote(url.split("#search/")[-1])
    assert "after:2026/5/16" in decoded


def test_build_gmail_verify_url_falls_back_to_sender_subject() -> None:
    url = build_gmail_verify_url(
        subject="Monthly report",
        sender="donotreply@camsonline.com",
    )
    decoded = unquote(url.split("#search/")[-1])
    assert decoded.startswith('from:donotreply@camsonline.com subject:"Monthly report"')


def test_build_gmail_verify_url_narrow_includes_sender_when_present() -> None:
    url = build_gmail_verify_url(
        subject="Monthly report",
        sender="donotreply@camsonline.com",
        received_at="2026-05-16T05:11:04Z",
    )
    decoded = unquote(url.split("#search/")[-1])
    assert "from:donotreply@camsonline.com" in decoded
    assert "after:2026/5/16" in decoded
