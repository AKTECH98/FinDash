"""Idempotent upserts for Phase 3 pipeline run junction tables."""

from __future__ import annotations

import logging
import sqlite3
from pathlib import Path
from typing import Any

from services.mailback.aws.run_summary import EmailRunRow, RunSummary, list_local_runs, utc_now_iso
from services.mailback.config import DB_PATH
from services.mailback.manifest.sidecar_enrich import enrich_run_summary
from services.mailback.models.run_manifest import (
    LATEST_MANIFEST_NAME,
    RunManifest,
    load_run_manifest_with_raw,
)
from services.mailback.storage import status as dl_status

logger = logging.getLogger(__name__)


def upsert_run(conn: sqlite3.Connection, manifest: RunManifest | dict[str, Any]) -> None:
    if isinstance(manifest, RunManifest):
        data = {
            "run_id": manifest.run_id,
            "source": manifest.source,
            "started_at": manifest.started_at,
            "finished_at": manifest.finished_at,
            "status": manifest.status,
            "search_window": manifest.search_window,
            "total_scanned": manifest.total_scanned,
            "total_downloaded": manifest.total_downloaded,
            "total_skipped": manifest.total_skipped,
            "total_failed": manifest.total_failed,
            "error_type": manifest.error_type,
            "error_message": manifest.error_message,
        }
    else:
        data = dict(manifest)

    conn.execute(
        """
        INSERT INTO pipeline_runs (
            run_id, source, started_at, finished_at, status, search_window,
            total_scanned, total_downloaded, total_skipped, total_failed,
            error_type, error_message
        ) VALUES (
            :run_id, :source, :started_at, :finished_at, :status, :search_window,
            :total_scanned, :total_downloaded, :total_skipped, :total_failed,
            :error_type, :error_message
        )
        ON CONFLICT(run_id) DO UPDATE SET
            source = excluded.source,
            started_at = excluded.started_at,
            finished_at = excluded.finished_at,
            status = excluded.status,
            search_window = COALESCE(NULLIF(excluded.search_window, ''), pipeline_runs.search_window),
            total_scanned = excluded.total_scanned,
            total_downloaded = excluded.total_downloaded,
            total_skipped = excluded.total_skipped,
            total_failed = excluded.total_failed,
            error_type = excluded.error_type,
            error_message = excluded.error_message
        """,
        {
            "run_id": data.get("run_id"),
            "source": data.get("source"),
            "started_at": data.get("started_at"),
            "finished_at": data.get("finished_at"),
            "status": data.get("status"),
            "search_window": data.get("search_window") or "",
            "total_scanned": int(data.get("total_scanned") or 0),
            "total_downloaded": int(data.get("total_downloaded") or 0),
            "total_skipped": int(data.get("total_skipped") or 0),
            "total_failed": int(data.get("total_failed") or 0),
            "error_type": data.get("error_type"),
            "error_message": data.get("error_message"),
        },
    )


def upsert_run_message(
    conn: sqlite3.Connection,
    *,
    run_id: str,
    message_id: str,
    eligible: bool = True,
    reason: str = "",
    files_queued: int = 0,
    downloaded_new: int = 0,
    skipped_s3: int = 0,
    failed: int = 0,
) -> None:
    conn.execute(
        """
        INSERT INTO run_messages (
            run_id, message_id, eligible, reason,
            files_queued, downloaded_new, skipped_s3, failed
        ) VALUES (
            :run_id, :message_id, :eligible, :reason,
            :files_queued, :downloaded_new, :skipped_s3, :failed
        )
        ON CONFLICT(run_id, message_id) DO UPDATE SET
            eligible = excluded.eligible,
            reason = excluded.reason,
            files_queued = excluded.files_queued,
            downloaded_new = excluded.downloaded_new,
            skipped_s3 = excluded.skipped_s3,
            failed = excluded.failed
        """,
        {
            "run_id": run_id,
            "message_id": message_id,
            "eligible": 1 if eligible else 0,
            "reason": reason,
            "files_queued": int(files_queued),
            "downloaded_new": int(downloaded_new),
            "skipped_s3": int(skipped_s3),
            "failed": int(failed),
        },
    )


def upsert_run_file(
    conn: sqlite3.Connection,
    *,
    run_id: str,
    message_id: str,
    source_name: str,
    outcome: str,
) -> None:
    name = (source_name or "").strip() or "unknown"
    conn.execute(
        """
        INSERT INTO run_files (run_id, message_id, source_name, outcome)
        VALUES (:run_id, :message_id, :source_name, :outcome)
        ON CONFLICT(run_id, message_id, source_name) DO UPDATE SET
            outcome = excluded.outcome
        """,
        {
            "run_id": run_id,
            "message_id": message_id,
            "source_name": name,
            "outcome": outcome,
        },
    )


def _upsert_manifest_emails_files(
    conn: sqlite3.Connection,
    *,
    run_id: str,
    summary: RunSummary,
) -> None:
    for email in summary.emails:
        if not email.message_id:
            continue
        upsert_run_message(
            conn,
            run_id=run_id,
            message_id=email.message_id,
            eligible=email.eligible,
            reason=email.reason,
            files_queued=email.files_queued,
            downloaded_new=email.downloaded_new,
            skipped_s3=email.skipped_s3,
            failed=email.failed,
        )

    for file_row in summary.files:
        if not file_row.message_id:
            continue
        source_name = (file_row.source_name or "").strip() or "unknown"
        upsert_run_file(
            conn,
            run_id=run_id,
            message_id=file_row.message_id,
            source_name=source_name,
            outcome=file_row.outcome,
        )


def _manifest_fingerprint(summary: RunSummary) -> str:
    return ",".join(sorted(e.message_id for e in summary.emails if e.message_id))


def _run_fingerprint(conn: sqlite3.Connection, run_id: str) -> str:
    rows = conn.execute(
        "SELECT message_id FROM run_messages WHERE run_id = ? ORDER BY message_id",
        (run_id,),
    ).fetchall()
    return ",".join(row["message_id"] for row in rows if row["message_id"])


def _find_lambda_run_with_fingerprint(
    conn: sqlite3.Connection,
    fingerprint: str,
    *,
    exclude_run_id: str | None = None,
) -> str | None:
    if not fingerprint:
        return None
    run_rows = conn.execute(
        """
        SELECT run_id, source
        FROM pipeline_runs
        ORDER BY run_id
        """
    ).fetchall()
    for row in run_rows:
        run_id = row["run_id"]
        if exclude_run_id and run_id == exclude_run_id:
            continue
        if (row["source"] or "").lower() == "local":
            continue
        if _run_fingerprint(conn, run_id) == fingerprint:
            return run_id
    return None


def sync_manifest_path(conn: sqlite3.Connection, path: Path) -> bool:
    """Load one manifest JSON and upsert pipeline rows. Returns False on skip/error."""
    if path.name == LATEST_MANIFEST_NAME:
        return False
    loaded = load_run_manifest_with_raw(path)
    if loaded is None:
        return False
    manifest, raw = loaded
    summary = enrich_run_summary(manifest.to_run_summary(raw))
    fingerprint = _manifest_fingerprint(summary)
    if fingerprint:
        existing = _find_lambda_run_with_fingerprint(
            conn,
            fingerprint,
            exclude_run_id=manifest.run_id,
        )
        if existing:
            logger.info(
                "Skipped duplicate manifest %s (matches existing run %s)",
                manifest.run_id,
                existing,
            )
            return False

    run_payload = {
        "run_id": manifest.run_id,
        "source": manifest.source,
        "started_at": manifest.started_at,
        "finished_at": manifest.finished_at,
        "status": manifest.status,
        "search_window": manifest.search_window or str(raw.get("search_window") or ""),
        "total_scanned": manifest.total_scanned or summary.gmail_fetched,
        "total_downloaded": manifest.total_downloaded or summary.downloaded_new,
        "total_skipped": manifest.total_skipped or summary.skipped_s3,
        "total_failed": manifest.total_failed or summary.failed,
        "error_type": manifest.error_type,
        "error_message": manifest.error_message,
    }
    upsert_run(conn, run_payload)
    _upsert_manifest_emails_files(conn, run_id=manifest.run_id, summary=summary)
    return True


def sync_manifest_directory(
    conn: sqlite3.Connection,
    directory: Path | None = None,
) -> int:
    """Upsert all local run manifests into pipeline tables. Returns count synced."""
    paths = list_local_runs(local_dir=directory)
    count = 0
    for path in paths:
        if sync_manifest_path(conn, path):
            count += 1
    conn.commit()
    return count


def sync_manifest_directory_to_db(db_path: str | None = None) -> int:
    from services.mailback.storage.report_database import ReportDB

    path = db_path or DB_PATH
    with ReportDB(path) as db:
        return sync_manifest_directory(db._conn)


def _download_status_to_outcome(status: str | None) -> str:
    key = (status or dl_status.PENDING).lower()
    if key == dl_status.FAILED:
        return "failed"
    if key == dl_status.SKIPPED:
        return "skipped_s3"
    if key in (dl_status.DOWNLOADED, dl_status.EXTRACTED):
        return "downloaded"
    return "pending"


def record_local_pipeline_run(
    conn: sqlite3.Connection,
    *,
    run_id: str,
    started_at: str,
    finished_at: str | None = None,
    total_scanned: int = 0,
    total_downloaded: int = 0,
    total_skipped: int = 0,
    total_failed: int = 0,
    status: str = "success",
) -> None:
    """Record a local sync/extract run and link current report rows (junction only)."""
    upsert_run(
        conn,
        {
            "run_id": run_id,
            "source": "local",
            "started_at": started_at,
            "finished_at": finished_at or utc_now_iso(),
            "status": status,
            "search_window": "",
            "total_scanned": total_scanned,
            "total_downloaded": total_downloaded,
            "total_skipped": total_skipped,
            "total_failed": total_failed,
        },
    )

    rows = conn.execute(
        """
        SELECT message_id, download_status
        FROM reports
        WHERE deleted = 0
        """
    ).fetchall()

    for row in rows:
        message_id = row["message_id"]
        if not message_id:
            continue
        status_val = row["download_status"] or dl_status.PENDING
        reason = "local_sync"
        if str(status_val).lower() == dl_status.NO_CONTENT:
            reason = "no_content"
        upsert_run_message(
            conn,
            run_id=run_id,
            message_id=message_id,
            eligible=str(status_val).lower() != dl_status.NO_CONTENT,
            reason=reason,
            downloaded_new=1 if str(status_val).lower() in (dl_status.DOWNLOADED, dl_status.EXTRACTED) else 0,
            skipped_s3=1 if str(status_val).lower() == dl_status.SKIPPED else 0,
            failed=1 if str(status_val).lower() == dl_status.FAILED else 0,
        )

        file_rows = conn.execute(
            """
            SELECT filename, file_role
            FROM message_files
            WHERE message_id = ?
            ORDER BY file_role, filename
            """,
            (message_id,),
        ).fetchall()
        for file_row in file_rows:
            upsert_run_file(
                conn,
                run_id=run_id,
                message_id=message_id,
                source_name=file_row["filename"],
                outcome=_download_status_to_outcome(status_val),
            )

    conn.commit()


def record_local_pipeline_run_to_db(
    *,
    run_id: str,
    started_at: str,
    finished_at: str | None = None,
    total_scanned: int = 0,
    total_downloaded: int = 0,
    total_skipped: int = 0,
    total_failed: int = 0,
    status: str = "success",
    db_path: str | None = None,
) -> None:
    from services.mailback.storage.report_database import ReportDB

    path = db_path or DB_PATH
    with ReportDB(path) as db:
        record_local_pipeline_run(
            db._conn,
            run_id=run_id,
            started_at=started_at,
            finished_at=finished_at,
            total_scanned=total_scanned,
            total_downloaded=total_downloaded,
            total_skipped=total_skipped,
            total_failed=total_failed,
            status=status,
        )


def _pick_run_to_keep(runs: list[sqlite3.Row]) -> str:
    def sort_key(row: sqlite3.Row) -> tuple[str, str]:
        finished = row["finished_at"] or ""
        return (finished, row["run_id"])

    return max(runs, key=sort_key)["run_id"]


def prune_redundant_lambda_runs(
    conn: sqlite3.Connection,
    *,
    dry_run: bool = True,
) -> list[str]:
    """
    Remove duplicate Lambda runs that share the same email message_id set.

    Returns run_ids that would be or were pruned.
    """
    run_rows = conn.execute(
        """
        SELECT run_id, finished_at, source
        FROM pipeline_runs
        ORDER BY run_id
        """
    ).fetchall()

    by_fingerprint: dict[str, list[sqlite3.Row]] = {}
    for row in run_rows:
        if (row["source"] or "").lower() == "local":
            continue
        fp = _run_fingerprint(conn, row["run_id"])
        by_fingerprint.setdefault(fp, []).append(row)

    to_prune: list[str] = []
    for fp, runs in by_fingerprint.items():
        if not fp or len(runs) < 2:
            continue
        keep_id = _pick_run_to_keep(runs)
        for row in runs:
            if row["run_id"] != keep_id:
                to_prune.append(row["run_id"])

    if dry_run or not to_prune:
        return sorted(to_prune)

    try:
        for run_id in to_prune:
            conn.execute("DELETE FROM run_files WHERE run_id = ?", (run_id,))
            conn.execute("DELETE FROM run_messages WHERE run_id = ?", (run_id,))
            conn.execute("DELETE FROM pipeline_runs WHERE run_id = ?", (run_id,))
        conn.commit()
    except Exception:
        conn.rollback()
        raise

    return sorted(to_prune)
