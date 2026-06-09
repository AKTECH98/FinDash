"""Enumerate non-PDF downloadable attachments and links in a Gmail message."""

from __future__ import annotations

import hashlib
from collections.abc import Callable
from dataclasses import dataclass
from typing import Literal

from services.mailback.config import FILE_ORIGIN_KFINTECH
from services.mailback.gmail.gmail import GmailClient
from services.mailback.gmail.kfintech import (
    find_click_here_url,
    metadata_download_url,
    parse_kfintech_metadata,
    resolve_download_url,
)
from services.mailback.gmail.link_parser import (
    extract_links_from_html,
    extract_links_from_plain,
    is_download_link,
)
from services.mailback.gmail.origin import detect_file_origin
from services.mailback.gmail.utils import safe_filename, walk_mime_parts
from services.mailback.storage.metadata_parser import parse_report_metadata

FileKind = Literal["attachment", "link"]


@dataclass(frozen=True)
class DownloadableSpec:
    file_key: str
    source_name: str
    kind: FileKind
    attachment_id: str | None = None
    link_url: str | None = None


def is_pdf_filename(filename: str) -> bool:
    return filename.lower().endswith(".pdf")


def is_pdf_mime(mime_type: str) -> bool:
    return mime_type.lower() == "application/pdf"


def is_pdf_link(url: str) -> bool:
    path = url.split("?")[0].lower()
    return path.endswith(".pdf")


def iter_downloadables(msg: dict) -> list[DownloadableSpec]:
    """List attachments and heuristic body links to download, excluding PDFs."""
    specs: list[DownloadableSpec] = []
    parts = msg["payload"].get("parts", []) or [msg["payload"]]

    for part in walk_mime_parts(parts):
        filename = part.get("filename", "")
        attachment_id = part.get("body", {}).get("attachmentId")
        if not filename or not attachment_id:
            continue
        if is_pdf_filename(filename) or is_pdf_mime(part.get("mimeType", "")):
            continue
        if not filename.lower().endswith(".zip"):
            continue
        specs.append(
            DownloadableSpec(
                file_key=attachment_id,
                source_name=safe_filename(filename),
                kind="attachment",
                attachment_id=attachment_id,
            )
        )

    body, mime_type = GmailClient.get_body(msg["payload"])
    if body:
        links = (
            extract_links_from_html(body)
            if mime_type == "text/html"
            else extract_links_from_plain(body)
        )
        for link in links:
            if not is_download_link(link):
                continue
            url = link["url"]
            if is_pdf_link(url):
                continue
            file_key = hashlib.sha256(url.encode()).hexdigest()[:16]
            label = link.get("text") or url.split("/")[-1] or "download"
            specs.append(
                DownloadableSpec(
                    file_key=file_key,
                    source_name=safe_filename(label),
                    kind="link",
                    link_url=url,
                )
            )

    return specs


def _link_spec_from_url(url: str, *, source_name: str) -> DownloadableSpec:
    file_key = hashlib.sha256(url.encode()).hexdigest()[:16]
    return DownloadableSpec(
        file_key=file_key,
        source_name=source_name,
        kind="link",
        link_url=url,
    )


def _link_spec_from_html(
    html_body: str,
    parse_metadata: Callable[[str], dict[str, str]],
    *,
    source_name: str,
) -> DownloadableSpec | None:
    """Resolve metadata download URL or strict Click Here anchor."""
    metadata = parse_metadata(html_body)
    url = metadata_download_url(metadata) or find_click_here_url(html_body)
    if not url:
        return None
    return _link_spec_from_url(url, source_name=source_name)


def _kfintech_click_here_spec(msg: dict) -> DownloadableSpec | None:
    html_body, _ = GmailClient.get_body(msg["payload"])
    if not html_body:
        return None
    metadata = parse_kfintech_metadata(html_body)
    url = resolve_download_url(html_body, metadata)
    if not url:
        return None
    return _link_spec_from_url(url, source_name="click_here_report")


def _kfintech_zip_attachments(msg: dict) -> list[DownloadableSpec]:
    return [
        s
        for s in iter_downloadables(msg)
        if s.kind == "attachment" and s.source_name.lower().endswith(".zip")
    ]


def collect_download_specs(msg: dict) -> list[DownloadableSpec]:
    """
    List all files to download.

    KFintech: report Click Here / delivery URL first (ignore inline images); else ZIP attachments.
    CAMS: attachments and heuristic links, then metadata table URL or Click Here.
    """
    origin = detect_file_origin(msg)

    if origin == FILE_ORIGIN_KFINTECH:
        link = _kfintech_click_here_spec(msg)
        if link:
            return [link]
        return _kfintech_zip_attachments(msg)

    specs = iter_downloadables(msg)
    if specs:
        return specs

    html_body, _ = GmailClient.get_body(msg["payload"])
    if not html_body:
        return []

    link = _link_spec_from_html(
        html_body,
        lambda body: parse_report_metadata(body) or {},
        source_name="cams_report_download",
    )
    return [link] if link else []
