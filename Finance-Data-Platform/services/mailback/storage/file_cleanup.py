"""Delete local files associated with a report row."""

from __future__ import annotations

import os

from services.mailback.storage.paths import resolve_download_path


def delete_report_files(row: dict) -> tuple[list[str], list[str]]:
    """
    Remove zip, extracted, and any tracked downloaded files for a report.

    Returns:
        (deleted_paths, errors) where errors are human-readable messages.
    """
    deleted: list[str] = []
    errors: list[str] = []

    zip_path = (row.get("zip_path") or "").strip()
    if zip_path:
        _remove_path(zip_path, deleted, errors)

    extracted_path = row.get("extracted_path") or ""
    for part in extracted_path.split(","):
        path = part.strip()
        if path:
            _remove_path(path, deleted, errors)

    downloaded_paths = row.get("downloaded_paths") or ""
    for part in downloaded_paths.split(","):
        path = part.strip()
        if path:
            _remove_path(path, deleted, errors)

    return deleted, errors


def _remove_path(path: str, deleted: list[str], errors: list[str]) -> None:
    resolved = resolve_download_path(path)
    if not os.path.isfile(resolved):
        return
    try:
        os.remove(resolved)
        deleted.append(resolved)
    except OSError as exc:
        errors.append(f"{path}: {exc}")
