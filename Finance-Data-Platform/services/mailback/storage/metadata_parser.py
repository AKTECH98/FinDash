"""Parse CAMS report parameters from mailback email HTML."""

from __future__ import annotations

import re
from html import unescape

from bs4 import BeautifulSoup


def parse_report_metadata(html_body: str) -> dict | None:
    """
    Extract the CAMS report parameters table from an email HTML body.

    Looks for the table with header "Parameters Selected for Requested Report"
    and parses each row as a key-value pair.

    Returns:
        A dict of metadata fields, or None if the table is not found.
        Keys are normalised to snake_case (e.g. "Report Request No" → "report_request_no").
    """
    soup = BeautifulSoup(html_body, "html.parser")

    # Find the parameters table by its header text
    header = None
    for th in soup.find_all("th"):
        text = th.get_text(strip=True)
        if "Parameters Selected" in text:
            header = th
            break

    if not header:
        return None

    table = header.find_parent("table")
    if not table:
        return None

    metadata: dict[str, str] = {}

    # Also extract the report title from the header
    header_text = header.get_text(separator="\n", strip=True)
    lines = [l.strip() for l in header_text.split("\n") if l.strip()]
    if len(lines) >= 2:
        metadata["report_title"] = lines[1]  # e.g. "WBR4. Investors Static Details with balance"

    # Parse each data row (skip the header row)
    rows = table.find_all("tr")
    for row in rows:
        cells = row.find_all("td")
        if len(cells) != 2:
            continue

        key = cells[0].get_text(strip=True)
        # For values, get text but also preserve links
        value_cell = cells[1]
        link = value_cell.find("a", href=True)
        if link and key.lower() == "downloadurl":
            value = link["href"].strip()
        elif link and key.lower() == "email":
            value = link.get_text(strip=True)
        else:
            value = value_cell.get_text(strip=True)

        # Clean up HTML entities
        value = unescape(value)

        # Normalise key to snake_case
        norm_key = _normalise_key(key)
        metadata[norm_key] = value

    return metadata if metadata else None


def _normalise_key(key: str) -> str:
    """Convert a display label like 'Report Request No' to 'report_request_no'."""
    key = key.strip().lower()
    key = re.sub(r"[/\-]+", "_", key)  # Replace / and - with _
    key = re.sub(r"[^a-z0-9_]", "_", key)  # Replace non-alphanumeric
    key = re.sub(r"_+", "_", key)  # Collapse multiple underscores
    return key.strip("_")
