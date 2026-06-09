"""Mailback service settings loaded from config/.env."""

from __future__ import annotations

import os
from datetime import date
from pathlib import Path

try:
    from dotenv import load_dotenv
except ImportError:
    load_dotenv = None  # type: ignore[misc, assignment]

from shared.paths import PROJECT_ROOT, config_dir, data_dir, schema_path

# Mailback_AWS branch: runtime data under data/mailback_aws (not data/mailback).
_DATA_SERVICE = "mailback_aws"
_SCHEMA_SERVICE = "mailback"
_CONFIG = config_dir()
_ENV_FILE = _CONFIG / ".env"
if load_dotenv is not None and _ENV_FILE.is_file():
    load_dotenv(_ENV_FILE)

_DATA = data_dir(_DATA_SERVICE)


def _is_read_only_deployment_path(path: Path) -> bool:
    """True for paths under Lambda's read-only code root (/var/task)."""
    try:
        resolved = path.resolve()
    except OSError:
        return False
    parts = resolved.parts
    return len(parts) >= 3 and parts[0] == os.sep and parts[1] == "var" and parts[2] == "task"


def _ensure_dir(path: str | Path) -> None:
    """Create a directory when the filesystem allows it (skip /var/task on Lambda)."""
    target = Path(path)
    if not target or str(target) in (".", ""):
        return
    if _is_read_only_deployment_path(target):
        return
    target.mkdir(parents=True, exist_ok=True)


def _ensure_parent_dir(file_path: str | Path) -> None:
    parent = Path(file_path).parent
    if str(parent) in (".", ""):
        return
    _ensure_dir(parent)


def _require_env(name: str, *, example: str | None = None) -> str:
    value = os.getenv(name)
    if value is None or not value.strip():
        lines = [f"❌ {name} is not set. Add it to config/.env"]
        if example:
            lines.append(f"   Example: {example}")
        raise RuntimeError("\n".join(lines))
    return value.strip()


def _resolve_client_secret() -> str:
    env_path = os.getenv("GMAIL_CLIENT_SECRET_FILE", "").strip()
    if env_path:
        p = Path(env_path)
        return str(p if p.is_absolute() else PROJECT_ROOT / p)
    matches = sorted(_CONFIG.glob("client_secret*.json"))
    if matches:
        return str(matches[0])
    return str(_CONFIG / "client_secret.json")


def _resolve_token_file() -> str:
    return str(_CONFIG / "tokens" / "gmail.json")


# Paths (override via MAILBACK_* for Lambda /tmp)
CLIENT_SECRET_FILE = _resolve_client_secret()
TOKEN_FILE = _resolve_token_file()
DOWNLOAD_DIR = os.environ.get(
    "MAILBACK_DOWNLOAD_DIR",
    str(_DATA / "downloads"),
)
DB_PATH = os.environ.get(
    "MAILBACK_DB_PATH",
    str(_DATA / "reports.db"),
)
SCHEMA_PATH = str(schema_path(_SCHEMA_SERVICE))

# Writable dirs only (Lambda uses /tmp via MAILBACK_* env; local uses data/mailback_aws)
_ensure_dir(DOWNLOAD_DIR)
_ensure_parent_dir(DB_PATH)
if "MAILBACK_DOWNLOAD_DIR" not in os.environ:
    _ensure_dir(_DATA)

# S3 (Lambda + local sync; bucket required for headless auth)
S3_BUCKET_NAME = os.getenv("S3_BUCKET_NAME", "").strip() or None
S3_TOKEN_KEY = os.getenv("S3_TOKEN_KEY", "config/token.json").strip()
S3_REPORTS_PREFIX = os.getenv("S3_REPORTS_PREFIX", "delivered_reports/").strip()
if S3_REPORTS_PREFIX and not S3_REPORTS_PREFIX.endswith("/"):
    S3_REPORTS_PREFIX += "/"
S3_RUNS_PREFIX = os.getenv("S3_RUNS_PREFIX", "_runs/").strip()
if S3_RUNS_PREFIX and not S3_RUNS_PREFIX.endswith("/"):
    S3_RUNS_PREFIX += "/"

# Gmail API
SCOPES = ["https://www.googleapis.com/auth/gmail.readonly"]
GMAIL_QUERY = _require_env(
    "GMAIL_QUERY",
    example=(
        'GMAIL_QUERY=(from:donotreply@camsonline.com subject:mailback) '
        "OR (from:distributorcare@kfintech.com)"
    ),
)


def _optional_max_results() -> int | None:
    raw = os.getenv("GMAIL_MAX_RESULTS", "").strip()
    if not raw:
        return None
    return int(raw)


MAX_RESULTS = _optional_max_results()
MAX_DOWNLOAD_RETRIES = int(os.getenv("MAX_DOWNLOAD_RETRIES", "1"))
DOWNLOAD_RETRY_BACKOFF_SEC = float(os.getenv("DOWNLOAD_RETRY_BACKOFF_SEC", "0"))
GMAIL_ACCOUNT_INDEX = int(os.getenv("GMAIL_ACCOUNT_INDEX", "0"))
EXCLUDED_SUBJECTS: tuple[str, ...] = ("CAMS Mailback Receipt",)

# Report providers
KFINTECH_SENDER = "distributorcare@kfintech.com"
FILE_ORIGIN_CAMS = "CAMS"
FILE_ORIGIN_KFINTECH = "KFINTECH"


def build_gmail_query(
    base: str | None = None,
    *,
    date_from: date | None = None,
    date_to: date | None = None,
) -> str:
    from services.mailback.gmail.date_range import (
        gmail_date_query_clauses,
        resolve_search_dates,
    )

    q = base or GMAIL_QUERY
    for subject in EXCLUDED_SUBJECTS:
        q += f' -subject:"{subject}"'

    start, end = resolve_search_dates(date_from, date_to)
    q += f" {gmail_date_query_clauses(start, end)}"
    return q


def is_excluded_subject(subject: str) -> bool:
    normalized = subject.strip().lower()
    return any(normalized == s.strip().lower() for s in EXCLUDED_SUBJECTS)


# Download link detection
LINK_DOMAINS: list[str] | None = None
LINK_EXTENSIONS: list[str] = [
    ".zip", ".dbf", ".csv", ".xlsx", ".xls",
]
LINK_KEYWORDS: list[str] = [
    "download", "mailback", "click here", "report", "attachment",
]

DOWNLOAD_TIMEOUT = 30
