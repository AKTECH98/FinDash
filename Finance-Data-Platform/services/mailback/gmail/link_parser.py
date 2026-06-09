"""Extract and filter download links from email bodies."""

from __future__ import annotations

import re
from urllib.parse import urlparse, unquote

from bs4 import BeautifulSoup

from services.mailback.config import LINK_DOMAINS, LINK_EXTENSIONS, LINK_KEYWORDS

# Domains that are never download links
_SKIP_DOMAINS = [
    "facebook.com", "twitter.com", "linkedin.com", "instagram.com",
]

# URL path segments that indicate non-download links
_SKIP_KEYWORDS = [
    "unsubscribe", "preferences", "privacy", "terms",
]


def extract_links_from_html(html_content: str) -> list[dict]:
    """
    Parse HTML email body and extract all meaningful links.

    Returns a list of dicts with keys: 'url', 'text'.
    Filters out mailto, tel, social media, and unsubscribe links.
    """
    soup = BeautifulSoup(html_content, "html.parser")
    links = []

    for a_tag in soup.find_all("a", href=True):
        url = a_tag["href"].strip()
        link_text = a_tag.get_text(strip=True)

        # Skip non-HTTP links
        if url.startswith(("mailto:", "tel:", "#", "javascript:")):
            continue

        # Skip known non-download links
        url_lower = url.lower()
        if any(skip in url_lower for skip in _SKIP_KEYWORDS + _SKIP_DOMAINS):
            continue

        links.append({"url": url, "text": link_text})

    return links


def extract_links_from_plain(text_content: str) -> list[dict]:
    """Extract all HTTP(S) URLs from a plain-text email body."""
    url_pattern = re.compile(r'https?://[^\s<>"\'}\])+]+')
    links = []

    for match in url_pattern.finditer(text_content):
        url = match.group(0).rstrip(".,;:!?)")
        links.append({"url": url, "text": ""})

    return links


def is_download_link(link: dict) -> bool:
    """
    Determine whether a link is likely a file download based on heuristics.

    Checks (in order):
      1. File extension in the URL path
      2. Domain whitelist match
      3. Download keywords in link text or URL
    """
    url = link["url"].lower()
    text = link["text"].lower()
    parsed = urlparse(url)
    path = unquote(parsed.path).lower()

    # 1. File extension match
    if LINK_EXTENSIONS:
        for ext in LINK_EXTENSIONS:
            if path.endswith(ext):
                return True

    # 2. Domain whitelist
    if LINK_DOMAINS:
        domain = parsed.netloc.lower()
        if any(d in domain for d in LINK_DOMAINS):
            return True

    # 3. Keyword match
    if LINK_KEYWORDS:
        combined = f"{url} {text}"
        if any(kw in combined for kw in LINK_KEYWORDS):
            return True

    return False
