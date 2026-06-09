"""Parse KFintech distributor-care report emails and resolve download links."""

from __future__ import annotations

import re
from html import unescape
from urllib.parse import urlparse

from bs4 import BeautifulSoup

from services.mailback.storage.metadata_parser import parse_report_metadata

_KFINTECH_DELIVERY_HOSTS = ("scdelivery.kfintech.com", "mfs.kfintech.com")


def is_kfintech_delivery_url(url: str) -> bool:
    """True for KFintech CDN / MFS report delivery hosts."""
    try:
        host = urlparse(url).netloc.lower()
    except ValueError:
        return False
    return any(part in host for part in _KFINTECH_DELIVERY_HOSTS)


def find_click_here_url(html_body: str) -> str | None:
    """Return the href of the first anchor whose visible text is 'Click Here' (case-insensitive)."""
    soup = BeautifulSoup(html_body, "html.parser")
    for a_tag in soup.find_all("a", href=True):
        text = a_tag.get_text(strip=True)
        if re.fullmatch(r"click\s*here", text, flags=re.IGNORECASE):
            href = a_tag["href"].strip()
            if href.startswith(("http://", "https://")):
                return href
    return None


def find_kfintech_click_here_url(html_body: str) -> str | None:
    """
    Strict 'Click Here' anchor, preferring scdelivery/mfs KFintech delivery hosts.

    Footer links (e.g. product codes) are ignored when a delivery URL exists.
    """
    soup = BeautifulSoup(html_body, "html.parser")
    delivery: list[str] = []
    fallback: list[str] = []
    for a_tag in soup.find_all("a", href=True):
        text = a_tag.get_text(strip=True)
        if not re.fullmatch(r"click\s*here", text, flags=re.IGNORECASE):
            continue
        href = a_tag["href"].strip()
        if not href.startswith(("http://", "https://")):
            continue
        if is_kfintech_delivery_url(href):
            delivery.append(href)
        else:
            fallback.append(href)
    if delivery:
        return delivery[0]
    return fallback[0] if fallback else None


def parse_kfintech_metadata(html_body: str) -> dict[str, str]:
    """
    Extract key-value rows from HTML tables in a KFintech report email.

    Tries the CAMS 'Parameters Selected' table first, then any two-column table rows.
    """
    cams = parse_report_metadata(html_body)
    if cams:
        return dict(cams)

    soup = BeautifulSoup(html_body, "html.parser")
    metadata: dict[str, str] = {}

    for table in soup.find_all("table"):
        for row in table.find_all("tr"):
            cells = row.find_all("td")
            if len(cells) != 2:
                continue
            key = cells[0].get_text(strip=True)
            if not key or len(key) > 80 or key.isdigit():
                continue
            value_cell = cells[1]
            link = value_cell.find("a", href=True)
            if link and key.lower().replace(" ", "") in ("downloadurl", "download"):
                value = link["href"].strip()
            else:
                value = value_cell.get_text(strip=True)
            value = unescape(value).strip()
            if not value:
                continue
            norm_key = _normalise_key(key)
            if not norm_key or re.fullmatch(r"\d+", norm_key):
                continue
            if norm_key not in metadata:
                metadata[norm_key] = value

    return metadata


def metadata_download_url(metadata: dict[str, str]) -> str | None:
    """Pick a download URL from parsed metadata if present."""
    for key in ("downloadurl", "download_url", "download"):
        url = metadata.get(key, "").strip()
        if url.startswith(("http://", "https://")):
            return url
    return None


def kfintech_metadata_download_url(metadata: dict[str, str]) -> str | None:
    """Metadata download URL only when it points at KFintech delivery infrastructure."""
    url = metadata_download_url(metadata)
    if url and is_kfintech_delivery_url(url):
        return url
    return None


def resolve_download_url(html_body: str, metadata: dict[str, str]) -> str | None:
    """Prefer KFintech delivery metadata URL, else delivery 'Click Here' link."""
    return kfintech_metadata_download_url(metadata) or find_kfintech_click_here_url(
        html_body
    )


def _normalise_key(key: str) -> str:
    key = key.strip().lower()
    key = re.sub(r"[/\-]+", "_", key)
    key = re.sub(r"[^a-z0-9_]", "_", key)
    key = re.sub(r"_+", "_", key)
    return key.strip("_")
