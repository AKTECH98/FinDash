"""Gmail search, attachments, and download-link fetching."""

from __future__ import annotations

import base64
import logging
import os
from collections.abc import Callable
from pathlib import Path

from googleapiclient.discovery import build

from datetime import date

from services.mailback.config import GMAIL_QUERY, MAX_RESULTS, build_gmail_query
from services.mailback.gmail.date_range import search_date_range_label
from services.mailback.download.atomic_io import discard_temp, temp_path_for
from services.mailback.gmail.downloader import FileDownloader, FinalizeFn
from services.mailback.gmail.link_parser import (
    extract_links_from_html,
    extract_links_from_plain,
    is_download_link,
)
from services.mailback.gmail.utils import safe_filename, walk_mime_parts
from services.mailback.pipeline.progress import PipelineProgress, ProgressCallback

logger = logging.getLogger(__name__)


class GmailClient:
    def __init__(
        self,
        credentials,
        download_dir: str,
        *,
        on_download_activity: Callable[[str], None] | None = None,
    ):
        self.service = build("gmail", "v1", credentials=credentials)
        self.download_dir = download_dir
        self.downloader = FileDownloader(
            download_dir, on_activity=on_download_activity
        )
        os.makedirs(download_dir, exist_ok=True)

    def search_messages(
        self,
        query: str = GMAIL_QUERY,
        max_results: int | None = MAX_RESULTS,
        *,
        date_from: date | None = None,
        date_to: date | None = None,
    ) -> list[dict]:
        """Fetch message IDs matching the Gmail query and date window."""
        effective_query = build_gmail_query(query, date_from=date_from, date_to=date_to)
        logger.info(
            "Search date range: %s",
            search_date_range_label(date_from, date_to),
        )
        return self._search(effective_query, max_results)

    def fetch_message(self, message_id: str, *, fmt: str = "full") -> dict:
        return (
            self.service.users()
            .messages()
            .get(userId="me", id=message_id, format=fmt)
            .execute()
        )

    def search_by_query(
        self,
        query: str,
        max_results: int | None = None,
    ) -> list[dict]:
        """Search Gmail with a raw query (no default sender/date filters)."""
        return self._search(query, max_results)

    def fetch_thread_messages(
        self,
        thread_id: str,
        *,
        fmt: str = "full",
    ) -> list[dict]:
        """Return all messages in a Gmail thread."""
        cleaned = (thread_id or "").strip()
        if not cleaned:
            return []
        thread = (
            self.service.users()
            .threads()
            .get(userId="me", id=cleaned, format=fmt)
            .execute()
        )
        return list(thread.get("messages") or [])

    @staticmethod
    def emit_progress(
        on_progress: ProgressCallback | None,
        progress: PipelineProgress,
    ) -> None:
        if on_progress is not None:
            on_progress(progress)

    @staticmethod
    def skipped_result(message_id: str, subject: str, reason: str) -> dict:
        return {
            "message_id": message_id,
            "subject": subject,
            "html_body": "",
            "files": [],
            "skipped": True,
            "skip_reason": reason,
        }

    def _search(self, query: str, max_results: int | None) -> list[dict]:
        logger.info('Searching Gmail query="%s"', query)
        messages: list[dict] = []
        next_page_token = None

        while True:
            kwargs: dict = {"userId": "me", "q": query}
            if next_page_token:
                kwargs["pageToken"] = next_page_token
            if max_results:
                kwargs["maxResults"] = min(max_results - len(messages), 500)

            result = self.service.users().messages().list(**kwargs).execute()

            if "messages" in result:
                messages.extend(result["messages"])

            next_page_token = result.get("nextPageToken")
            if not next_page_token:
                break
            if max_results and len(messages) >= max_results:
                break

        messages = messages[:max_results] if max_results else messages
        logger.info("Found %s matching email(s)", len(messages))
        return messages

    def has_attachments(self, msg: dict) -> bool:
        parts = msg["payload"].get("parts", []) or [msg["payload"]]
        for part in walk_mime_parts(parts):
            if part.get("filename") and part.get("body", {}).get("attachmentId"):
                return True
        return False

    def has_download_links(self, msg: dict) -> bool:
        return self.count_download_links(msg) > 0

    def count_download_links(self, msg: dict) -> int:
        body, mime_type = self.get_body(msg["payload"])
        if not body:
            return 0
        links = (
            extract_links_from_html(body)
            if mime_type == "text/html"
            else extract_links_from_plain(body)
        )
        return sum(1 for link in links if is_download_link(link))

    def count_attachments(self, msg: dict) -> int:
        parts = msg["payload"].get("parts", []) or [msg["payload"]]
        return sum(
            1
            for part in walk_mime_parts(parts)
            if part.get("filename") and part.get("body", {}).get("attachmentId")
        )

    def count_downloadables(self, msg: dict) -> int:
        return self.count_attachments(msg) + self.count_download_links(msg)

    def download_attachments(
        self,
        msg: dict,
        prefix: str,
        downloaded: list[str],
        *,
        finalize: FinalizeFn,
        on_file_finished: Callable[[bool], None] | None = None,
        progress: PipelineProgress | None = None,
        on_progress: ProgressCallback | None = None,
    ) -> None:
        parts = msg["payload"].get("parts", []) or [msg["payload"]]

        for part in walk_mime_parts(parts):
            filename = part.get("filename", "")
            attachment_id = part.get("body", {}).get("attachmentId")
            if not filename or not attachment_id:
                continue

            safe_name = safe_filename(filename)
            if progress is not None:
                progress.current_file = safe_name
                GmailClient.emit_progress(on_progress, progress)

            att = (
                self.service.users()
                .messages()
                .attachments()
                .get(userId="me", messageId=msg["id"], id=attachment_id)
                .execute()
            )
            data = base64.urlsafe_b64decode(att["data"])
            filepath = os.path.join(self.download_dir, f"{prefix}_{safe_name}")
            final = Path(filepath)

            if final.exists():
                path = finalize(final)
                if path:
                    logger.info("Attachment already valid: %s", safe_name)
                    downloaded.append(path)
                    if on_file_finished:
                        on_file_finished(success=True)
                    continue

            tmp = temp_path_for(final)
            try:
                with tmp.open("wb") as f:
                    f.write(data)
                path = finalize(final)
                if path:
                    logger.info(
                        "Downloaded attachment %s (%.1f KB)",
                        safe_name,
                        len(data) / 1024,
                    )
                    downloaded.append(path)
                if on_file_finished:
                    on_file_finished(success=bool(path))
            except OSError as exc:
                logger.error("Failed to save attachment %s: %s", safe_name, exc)
                discard_temp(tmp)
                if on_file_finished:
                    on_file_finished(success=False)

    def download_links(
        self,
        msg: dict,
        prefix: str,
        downloaded: list[str],
        has_attachments: bool,
        *,
        finalize: FinalizeFn,
        on_file_finished: Callable[[bool], None] | None = None,
        progress: PipelineProgress | None = None,
        on_progress: ProgressCallback | None = None,
    ) -> None:
        body, mime_type = self.get_body(msg["payload"])
        if not body:
            return

        links = (
            extract_links_from_html(body)
            if mime_type == "text/html"
            else extract_links_from_plain(body)
        )
        download_links = [link for link in links if is_download_link(link)]

        if not download_links:
            return

        logger.info(
            "Found %s download link(s) has_attachments=%s",
            len(download_links),
            has_attachments,
        )

        for link in download_links:
            link_name = safe_filename(link.get("label") or link["url"].split("/")[-1] or "download")
            if progress is not None:
                progress.current_file = link_name
                GmailClient.emit_progress(on_progress, progress)
            filepath = self.downloader.download(
                link["url"], prefix=prefix, finalize=finalize
            )
            if filepath:
                downloaded.append(filepath)
            if on_file_finished:
                on_file_finished(success=bool(filepath))

    @staticmethod
    def get_body(payload: dict) -> tuple[str, str]:
        parts = payload.get("parts", [])

        if not parts:
            mime_type = payload.get("mimeType", "")
            data = payload.get("body", {}).get("data", "")
            if data:
                decoded = base64.urlsafe_b64decode(data).decode("utf-8", errors="replace")
                return decoded, mime_type
            return "", ""

        html_body = ""
        plain_body = ""

        for part in walk_mime_parts(parts):
            mime = part.get("mimeType", "")
            data = part.get("body", {}).get("data", "")
            if not data:
                continue
            decoded = base64.urlsafe_b64decode(data).decode("utf-8", errors="replace")
            if mime == "text/html":
                html_body = decoded
            elif mime == "text/plain" and not plain_body:
                plain_body = decoded

        if html_body:
            return html_body, "text/html"
        return plain_body, "text/plain"
