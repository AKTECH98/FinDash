"""Filename and MIME helpers for Gmail downloads."""

from __future__ import annotations

import re
import mimetypes
from datetime import datetime
from urllib.parse import urlparse, unquote


def safe_filename(filename: str) -> str:
    """Sanitize a filename by replacing OS-problematic characters."""
    for char in ['/', '\\', ':', '*', '?', '"', '<', '>', '|']:
        filename = filename.replace(char, '_')
    return filename


def walk_mime_parts(parts: list[dict]) -> list[dict]:
    """Recursively walk MIME parts to flatten nested multipart structures."""
    result = []
    for part in parts:
        if part.get("parts"):
            result.extend(walk_mime_parts(part["parts"]))
        else:
            result.append(part)
    return result


def filename_from_response(response, url: str) -> str:
    """
    Determine a filename from an HTTP response.

    Priority:
      1. Content-Disposition header
      2. URL path
      3. Content-Type based guessing
    """
    # Try Content-Disposition header
    cd = response.headers.get("Content-Disposition", "")
    if cd:
        match = re.search(
            r'filename[*]?=["\']?(?:UTF-8\'\')?([^"\';\\r\\n]+)',
            cd, re.IGNORECASE,
        )
        if match:
            return unquote(match.group(1).strip())

    # Fall back to URL path
    parsed = urlparse(url)
    path = unquote(parsed.path)
    if "/" in path:
        name = path.rsplit("/", 1)[-1]
        if name and "." in name:
            return name

    # Guess from Content-Type
    content_type = response.headers.get("Content-Type", "")
    ext = mimetypes.guess_extension(content_type.split(";")[0].strip()) or ""
    return f"download_{int(datetime.now().timestamp())}{ext}"
