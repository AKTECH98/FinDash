"""Load ZIP passwords for local extract (not used on Lambda)."""

from __future__ import annotations

import os


def load_zip_passwords() -> list[str]:
    raw = os.getenv("ZIP_PASSWORDS", "").strip() or os.getenv("ZIP_PASSWORD", "").strip()
    if not raw:
        raise RuntimeError(
            "ZIP_PASSWORDS is not set. Add it to config/.env for local extract after S3 sync."
        )
    seen: set[str] = set()
    passwords: list[str] = []
    for part in raw.split(","):
        password = part.strip()
        if password and password not in seen:
            seen.add(password)
            passwords.append(password)
    return passwords
