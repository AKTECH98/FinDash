"""Tests for sync loader UI row logic."""

from __future__ import annotations

from apps.streamlit.mailback_dashboard.components import _sync_loader_rows
from services.mailback.pipeline.progress import PipelineProgress


def test_sync_loader_rows_shows_completed_and_active() -> None:
    p = PipelineProgress(
        sync_phase="run_manifests",
        sync_substeps_completed=["downloads"],
    )
    rows = _sync_loader_rows(p)
    assert rows == [
        ("downloads", "Sync · Download files from S3", "complete"),
        ("run_manifests", "Sync · Download run manifests", "running"),
    ]


def test_sync_loader_rows_all_complete_when_done() -> None:
    p = PipelineProgress(
        sync_phase="done",
        sync_substeps_completed=["downloads", "run_manifests", "db_sync"],
        files_matched=2,
        files_extracted=2,
    )
    rows = _sync_loader_rows(p)
    assert len(rows) == 4
    assert all(state == "complete" for _k, _l, state in rows)


def test_sync_loader_rows_extract_after_stage1() -> None:
    p = PipelineProgress(
        sync_phase="extract",
        sync_substeps_completed=["downloads", "run_manifests", "db_sync"],
        files_matched=3,
        files_extracted=1,
        current_file="a.zip",
    )
    rows = _sync_loader_rows(p)
    assert rows[-1] == ("extract", "Sync · Extract ZIPs", "running")
    assert rows[0][2] == "complete"
