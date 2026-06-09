"""HTTP downloads for mailback report links."""

from __future__ import annotations

import logging
import os
from collections.abc import Callable
from pathlib import Path

import requests

from services.mailback.config import DOWNLOAD_TIMEOUT
from services.mailback.download.atomic_io import discard_temp, promote_temp, temp_path_for
from services.mailback.gmail.utils import filename_from_response, safe_filename

logger = logging.getLogger(__name__)

FinalizeFn = Callable[[str | Path], str | None]
ActivityFn = Callable[[str], None]


class FileDownloader:
    def __init__(
        self,
        download_dir: str,
        *,
        on_activity: ActivityFn | None = None,
    ):
        self.download_dir = download_dir
        self._on_activity = on_activity
        self._session = requests.Session()
        self._session.headers.update({
            "User-Agent": (
                "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
                "AppleWebKit/537.36 (KHTML, like Gecko) "
                "Chrome/120.0.0.0 Safari/537.36"
            ),
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
        })

    def _emit_activity(self, message: str) -> None:
        if self._on_activity is not None:
            self._on_activity(message)

    def download(
        self,
        url: str,
        prefix: str = "",
        *,
        finalize: FinalizeFn | None = None,
        dest_dir: str | None = None,
        target_filename: str | None = None,
    ) -> str | None:
        """
        Download a file from *url* into download_dir via a temp file.

        Args:
            finalize: If provided, called with final path after bytes are in .tmp
                      (validate + promote). Otherwise promotes without validation.
        """
        logger.info("Downloading url=%s prefix=%s", url[:80], prefix)

        self._emit_activity("Link: downloading")
        try:
            return self._attempt(
                url,
                prefix,
                finalize=finalize,
                dest_dir=dest_dir,
                target_filename=target_filename,
            )
        except (requests.ConnectionError, requests.Timeout):
            logger.warning("Download timed out for %s", url[:80])
            self._emit_activity("Download: timed out or connection error")
        except requests.HTTPError as exc:
            code = exc.response.status_code if exc.response is not None else "?"
            logger.warning("HTTP error for %s: %s", url[:80], code)
            self._emit_activity(f"Download: HTTP {code}")
        except Exception as exc:
            logger.warning("Download failed for %s: %s", url[:80], exc)
            self._emit_activity(f"Download: {type(exc).__name__}")

        return None

    def _attempt(
        self,
        url: str,
        prefix: str,
        *,
        finalize: FinalizeFn | None = None,
        dest_dir: str | None = None,
        target_filename: str | None = None,
    ) -> str | None:
        response = self._session.get(
            url,
            stream=True,
            allow_redirects=True,
            timeout=DOWNLOAD_TIMEOUT,
        )
        response.raise_for_status()

        if target_filename:
            filename = safe_filename(target_filename)
        else:
            filename = safe_filename(filename_from_response(response, url))
        base_dir = dest_dir or self.download_dir
        os.makedirs(base_dir, exist_ok=True)
        if prefix and not target_filename:
            filepath = os.path.join(base_dir, f"{prefix}_{filename}")
        else:
            filepath = os.path.join(base_dir, filename)
        final = Path(filepath)

        if final.exists() and finalize:
            existing = finalize(final)
            if existing:
                logger.info("Already exists and valid: %s", filename)
                return existing

        tmp = temp_path_for(final)
        if tmp.exists():
            discard_temp(tmp)

        total_size = 0
        with tmp.open("wb") as f:
            for chunk in response.iter_content(chunk_size=8192):
                if chunk:
                    f.write(chunk)
                    total_size += len(chunk)

        size_kb = total_size / 1024
        logger.info("Streamed to temp: %s (%.1f KB)", filename, size_kb)

        if finalize:
            return finalize(final)

        return str(promote_temp(tmp, final))
