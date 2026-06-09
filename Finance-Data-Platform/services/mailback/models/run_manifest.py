"""Typed run manifest envelope with legacy RunSummary bridge."""

from __future__ import annotations

import json
import logging
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

logger = logging.getLogger(__name__)

LATEST_MANIFEST_NAME = "latest.json"


def _int_field(data: dict[str, Any], *keys: str) -> int:
    for key in keys:
        if key in data and data[key] is not None:
            try:
                return int(data[key])
            except (TypeError, ValueError):
                continue
    return 0


def _infer_status(data: dict[str, Any]) -> str:
    explicit = data.get("status")
    if explicit is not None and str(explicit).strip():
        return str(explicit)
    if data.get("error_message") or data.get("error_type"):
        return "failed"
    if data.get("finished_at") or data.get("failed_at"):
        return "success"
    return "pending"


def _skip_reasons_from_data(data: dict[str, Any]) -> dict[str, int]:
    raw = data.get("skip_reasons")
    if isinstance(raw, dict):
        return {str(k): int(v) for k, v in raw.items() if v is not None}
    emails = data.get("emails") or []
    if not isinstance(emails, list):
        return {}
    counts: dict[str, int] = {}
    for row in emails:
        if not isinstance(row, dict):
            continue
        reason = str(row.get("reason") or "unknown")
        counts[reason] = counts.get(reason, 0) + 1
    return counts


@dataclass
class RunManifest:
    run_id: str
    source: str
    started_at: str | None = None
    finished_at: str | None = None
    status: str = "pending"
    total_scanned: int = 0
    total_downloaded: int = 0
    total_skipped: int = 0
    total_failed: int = 0
    skip_reasons: dict[str, int] = field(default_factory=dict)
    error_type: str | None = None
    error_message: str | None = None
    stage: str | None = None
    run_file: str | None = None
    search_window: str = ""

    @classmethod
    def from_dict(
        cls,
        data: dict[str, Any],
        *,
        run_id: str,
        run_file: str | None = None,
    ) -> RunManifest:
        started = data.get("started_at")
        finished = data.get("finished_at") or data.get("failed_at")
        error_type = data.get("error_type")
        error_message = data.get("error_message")
        return cls(
            run_id=str(data.get("run_id") or run_id),
            source=str(data.get("source") or "lambda"),
            started_at=str(started) if started else None,
            finished_at=str(finished) if finished else None,
            status=_infer_status(data),
            total_scanned=_int_field(data, "total_scanned", "gmail_fetched"),
            total_downloaded=_int_field(data, "total_downloaded", "downloaded_new"),
            total_skipped=_int_field(data, "total_skipped", "skipped_s3"),
            total_failed=_int_field(data, "total_failed", "failed"),
            skip_reasons=_skip_reasons_from_data(data),
            error_type=str(error_type) if error_type else None,
            error_message=str(error_message) if error_message else None,
            stage=str(data["stage"]) if data.get("stage") else None,
            run_file=run_file,
            search_window=str(data.get("search_window") or ""),
        )

    def to_run_summary(self, data: dict[str, Any]) -> Any:
        """Build RunSummary preserving emails/files from raw JSON."""
        from services.mailback.aws.run_summary import RunSummary

        merged = dict(data)
        merged.update({
            "gmail_fetched": self.total_scanned,
            "emails_with_files": _int_field(data, "emails_with_files"),
            "files_matched": _int_field(data, "files_matched"),
            "downloaded_new": self.total_downloaded,
            "skipped_s3": self.total_skipped,
            "failed": self.total_failed,
            "started_at": self.started_at or data.get("started_at") or "",
            "finished_at": self.finished_at or data.get("finished_at") or "",
            "search_window": self.search_window or data.get("search_window") or "",
        })
        return RunSummary.from_dict(merged)


def manifest_from_dict(
    data: dict[str, Any],
    *,
    run_id: str,
    run_file: str | None = None,
) -> RunManifest:
    return RunManifest.from_dict(data, run_id=run_id, run_file=run_file)


def manifest_to_dict(manifest: RunManifest) -> dict[str, Any]:
    """Normalized manifest fields for storage or APIs."""
    payload: dict[str, Any] = {
        "run_id": manifest.run_id,
        "source": manifest.source,
        "started_at": manifest.started_at,
        "finished_at": manifest.finished_at,
        "status": manifest.status,
        "total_scanned": manifest.total_scanned,
        "total_downloaded": manifest.total_downloaded,
        "total_skipped": manifest.total_skipped,
        "total_failed": manifest.total_failed,
        "skip_reasons": dict(manifest.skip_reasons),
        "error_type": manifest.error_type,
        "error_message": manifest.error_message,
        "search_window": manifest.search_window,
    }
    if manifest.stage:
        payload["stage"] = manifest.stage
    if manifest.status == "failed" and manifest.finished_at:
        payload["failed_at"] = manifest.finished_at
    return payload


def generate_run_id(timestamp: str | None = None) -> str:
    """Filename-safe run id from a UTC ISO timestamp (default: now)."""
    from services.mailback.aws.run_summary import utc_now_iso

    ts = timestamp or utc_now_iso()
    return ts.replace(":", "").replace("-", "")


def build_failed_manifest(
    *,
    run_id: str,
    source: str,
    started_at: str,
    failed_at: str,
    error: BaseException | str,
    stage: str | None = None,
    partial_summary: Any | None = None,
    search_window: str = "",
) -> RunManifest:
    """Build a failed-run manifest, optionally merging partial RunSummary counters."""
    if isinstance(error, BaseException):
        error_type = type(error).__name__
        error_message = str(error)
    else:
        error_type = "Error"
        error_message = str(error)

    manifest = RunManifest(
        run_id=run_id,
        source=source,
        started_at=started_at,
        finished_at=failed_at,
        status="failed",
        error_type=error_type,
        error_message=error_message,
        stage=stage,
        run_file=f"{run_id}.json",
        search_window=search_window,
    )
    if partial_summary is not None:
        manifest.total_scanned = int(getattr(partial_summary, "gmail_fetched", 0) or 0)
        manifest.total_downloaded = int(getattr(partial_summary, "downloaded_new", 0) or 0)
        manifest.total_skipped = int(getattr(partial_summary, "skipped_s3", 0) or 0)
        manifest.total_failed = int(getattr(partial_summary, "failed", 0) or 0)
        if getattr(partial_summary, "search_window", ""):
            manifest.search_window = str(partial_summary.search_window)
    return manifest


def manifest_write_payload(manifest: RunManifest) -> dict[str, Any]:
    """JSON-serializable body with empty email/file lists for dashboard loaders."""
    payload = manifest_to_dict(manifest)
    payload.setdefault("emails", [])
    payload.setdefault("files", [])
    return payload


def write_manifest_local(path: Path, payload: dict[str, Any]) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    logger.info("Wrote run manifest locally at %s", path)
    return path


def persist_failed_local_manifest(manifest: RunManifest) -> Path:
    from services.mailback.aws.run_summary import local_runs_dir

    target = local_runs_dir() / f"{manifest.run_id}.json"
    return write_manifest_local(target, manifest_write_payload(manifest))


def manifest_to_run_summary(manifest: RunManifest, data: dict[str, Any]) -> Any:
    return manifest.to_run_summary(data)


def run_summary_to_manifest(
    summary: Any,
    *,
    run_id: str,
    source: str = "lambda",
    run_file: str | None = None,
) -> RunManifest:
    """Map RunSummary counters into RunManifest."""
    data = summary.to_dict()
    data["source"] = source
    manifest = manifest_from_dict(data, run_id=run_id, run_file=run_file)
    if summary.finished_at and manifest.status == "pending":
        manifest.status = "success"
    return manifest


def load_run_manifest(path: Path) -> RunManifest | None:
    """Load manifest metadata from a JSON file."""
    loaded = load_run_manifest_with_raw(path)
    if loaded is None:
        return None
    manifest, _raw = loaded
    return manifest


def load_run_manifest_with_raw(path: Path) -> tuple[RunManifest, dict[str, Any]] | None:
    if not path.is_file():
        return None
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(data, dict):
            return None
        run_id = path.stem
        manifest = manifest_from_dict(data, run_id=run_id, run_file=path.name)
        return manifest, data
    except (json.JSONDecodeError, OSError, TypeError, ValueError):
        logger.exception("Failed to read run manifest at %s", path)
        return None


def _manifest_paths(directory: Path) -> list[Path]:
    if not directory.is_dir():
        return []
    return sorted(
        (p for p in directory.glob("*.json") if p.name != LATEST_MANIFEST_NAME),
        key=lambda p: p.name,
    )


def load_run_manifests(directory: Path) -> list[RunManifest]:
    manifests: list[RunManifest] = []
    for path in _manifest_paths(directory):
        loaded = load_run_manifest_with_raw(path)
        if loaded is not None:
            manifests.append(loaded[0])
    return manifests
