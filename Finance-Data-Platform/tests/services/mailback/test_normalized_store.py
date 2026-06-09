"""Tests for Phase 3 pipeline run junction tables."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from services.mailback.aws.run_summary import EmailRunRow, FileRunRow, RunSummary
from services.mailback.models.run_manifest import RunManifest
from services.mailback.storage.normalized_store import (
    prune_redundant_lambda_runs,
    record_local_pipeline_run,
    sync_manifest_directory,
    sync_manifest_path,
    upsert_run,
    upsert_run_file,
    upsert_run_message,
)
from services.mailback.storage.report_database import ReportDB


@pytest.fixture
def db_path(tmp_path) -> str:
    return str(tmp_path / "reports.db")


def test_upsert_run_idempotent(db_path: str) -> None:
    manifest = RunManifest(run_id="run001", source="lambda", status="success")
    with ReportDB(db_path) as db:
        upsert_run(db._conn, manifest)
        upsert_run(db._conn, manifest)
        db._conn.commit()
        count = db._conn.execute(
            "SELECT COUNT(*) FROM pipeline_runs WHERE run_id = ?",
            ("run001",),
        ).fetchone()[0]
    assert count == 1


def test_upsert_run_message_no_duplicate(db_path: str) -> None:
    with ReportDB(db_path) as db:
        db.ensure_message("msg-1", "Test")
        upsert_run_message(
            db._conn,
            run_id="run001",
            message_id="msg-1",
            eligible=True,
            reason="has_downloadable",
            downloaded_new=1,
        )
        upsert_run_message(
            db._conn,
            run_id="run001",
            message_id="msg-1",
            eligible=True,
            reason="updated",
            downloaded_new=2,
        )
        db._conn.commit()
        row = db._conn.execute(
            """
            SELECT reason, downloaded_new FROM run_messages
            WHERE run_id = ? AND message_id = ?
            """,
            ("run001", "msg-1"),
        ).fetchone()
        total = db._conn.execute("SELECT COUNT(*) FROM run_messages").fetchone()[0]
    assert row["reason"] == "updated"
    assert row["downloaded_new"] == 2
    assert total == 1


def test_upsert_run_file_no_duplicate(db_path: str) -> None:
    with ReportDB(db_path) as db:
        db.ensure_message("msg-1", "Test")
        upsert_run_file(
            db._conn,
            run_id="run001",
            message_id="msg-1",
            source_name="report.zip",
            outcome="downloaded",
        )
        upsert_run_file(
            db._conn,
            run_id="run001",
            message_id="msg-1",
            source_name="report.zip",
            outcome="failed",
        )
        db._conn.commit()
        count = db._conn.execute("SELECT COUNT(*) FROM run_files").fetchone()[0]
        outcome = db._conn.execute(
            "SELECT outcome FROM run_files WHERE source_name = ?",
            ("report.zip",),
        ).fetchone()["outcome"]
    assert count == 1
    assert outcome == "failed"


def test_sync_manifest_path_idempotent(tmp_path, db_path: str) -> None:
    manifest_path = tmp_path / "20260525T120000Z.json"
    payload = {
        "run_id": "20260525T120000Z",
        "source": "lambda",
        "started_at": "2026-05-25T12:00:00Z",
        "finished_at": "2026-05-25T12:05:00Z",
        "search_window": "2026-05-24 → 2026-05-25",
        "gmail_fetched": 2,
        "downloaded_new": 1,
        "emails": [
            {
                "message_id": "m1",
                "eligible": True,
                "reason": "has_downloadable",
                "downloaded_new": 1,
            }
        ],
        "files": [
            {
                "message_id": "m1",
                "source_name": "report.zip",
                "outcome": "downloaded",
            }
        ],
    }
    manifest_path.write_text(json.dumps(payload), encoding="utf-8")

    with ReportDB(db_path) as db:
        db.ensure_message("m1", "CAMS")
        assert sync_manifest_path(db._conn, manifest_path) is True
        db._conn.commit()
        assert sync_manifest_path(db._conn, manifest_path) is True
        db._conn.commit()

        run = db._conn.execute(
            "SELECT search_window FROM pipeline_runs WHERE run_id = ?",
            ("20260525T120000Z",),
        ).fetchone()
        msg = db._conn.execute(
            "SELECT downloaded_new FROM run_messages WHERE message_id = ?",
            ("m1",),
        ).fetchone()
        file_row = db._conn.execute(
            "SELECT outcome FROM run_files WHERE message_id = ?",
            ("m1",),
        ).fetchone()

    assert run["search_window"] == "2026-05-24 → 2026-05-25"
    assert msg["downloaded_new"] == 1
    assert file_row["outcome"] == "downloaded"


def test_sync_manifest_skips_duplicate_fingerprint(tmp_path, db_path: str) -> None:
    for run_id in ("run-a", "run-b"):
        path = tmp_path / f"{run_id}.json"
        path.write_text(
            json.dumps(
                {
                    "run_id": run_id,
                    "source": "lambda",
                    "emails": [{"message_id": "same", "eligible": True, "reason": "x"}],
                    "files": [],
                }
            ),
            encoding="utf-8",
        )

    with ReportDB(db_path) as db:
        db.ensure_message("same", "x")
        assert sync_manifest_path(db._conn, tmp_path / "run-a.json") is True
        db._conn.commit()
        assert sync_manifest_path(db._conn, tmp_path / "run-b.json") is False
        count = db._conn.execute("SELECT COUNT(*) FROM pipeline_runs").fetchone()[0]
    assert count == 1


def test_record_local_pipeline_run(db_path: str) -> None:
    with ReportDB(db_path) as db:
        db.ensure_message("local-1", "Local", mail_received_at="2026-05-25T10:00:00Z")
        db.set_download_status("local-1", "downloaded", zip_path="/tmp/local.zip")
        record_local_pipeline_run(
            db._conn,
            run_id="local-run-1",
            started_at="2026-05-25T10:00:00Z",
            finished_at="2026-05-25T10:05:00Z",
            total_downloaded=1,
        )
        run = db._conn.execute(
            "SELECT source FROM pipeline_runs WHERE run_id = ?",
            ("local-run-1",),
        ).fetchone()
        msg = db._conn.execute(
            "SELECT reason FROM run_messages WHERE run_id = ?",
            ("local-run-1",),
        ).fetchone()
    assert run["source"] == "local"
    assert msg["reason"] == "local_sync"


def test_prune_redundant_lambda_runs(db_path: str) -> None:
    summary_a = RunSummary(
        emails=[EmailRunRow(message_id="m1", subject="", mail_received_at="", eligible=True, reason="x")],
        files=[],
    )
    summary_b = RunSummary(
        emails=[EmailRunRow(message_id="m1", subject="", mail_received_at="", eligible=True, reason="x")],
        files=[],
    )
    with ReportDB(db_path) as db:
        db.ensure_message("m1", "x")
        upsert_run(db._conn, {"run_id": "old-run", "source": "lambda", "finished_at": "2026-01-01T00:00:00Z"})
        upsert_run(db._conn, {"run_id": "new-run", "source": "lambda", "finished_at": "2026-01-02T00:00:00Z"})
        for summary, run_id in ((summary_a, "old-run"), (summary_b, "new-run")):
            for email in summary.emails:
                upsert_run_message(
                    db._conn,
                    run_id=run_id,
                    message_id=email.message_id,
                    eligible=True,
                    reason=email.reason,
                )
        db._conn.commit()
        pruned = prune_redundant_lambda_runs(db._conn, dry_run=False)
        remaining = {
            row[0]
            for row in db._conn.execute("SELECT run_id FROM pipeline_runs").fetchall()
        }
    assert "old-run" in pruned or "new-run" in pruned
    assert len(remaining) == 1
