"""Tests for pipeline StageResult model."""

from __future__ import annotations

import pytest

from services.mailback.models.stage_result import StageResult, metrics_from_progress
from services.mailback.pipeline.progress import PipelineProgress


def test_stage_result_round_trip() -> None:
    original = StageResult(
        stage_name="Sync from S3",
        status="success",
        metrics={"files_downloaded": 3, "files_extracted": 1},
        errors=[],
    )
    restored = StageResult.from_dict(original.to_dict())
    assert restored.stage_name == "Sync from S3"
    assert restored.status == "success"
    assert restored.metrics == {"files_downloaded": 3, "files_extracted": 1}
    assert restored.errors == []


def test_stage_result_from_dict_defaults() -> None:
    result = StageResult.from_dict({"stage_name": "Extract ZIPs", "status": "failed"})
    assert result.metrics == {}
    assert result.errors == []


def test_metrics_from_progress() -> None:
    progress = PipelineProgress(
        files_matched=10,
        files_downloaded=4,
        files_extracted=3,
        files_failed=1,
    )
    metrics = metrics_from_progress(progress)
    assert metrics["files_matched"] == 10
    assert metrics["files_downloaded"] == 4
    assert metrics["files_extracted"] == 3
    assert metrics["files_failed"] == 1


def test_run_local_sync_records_stage_results(monkeypatch: pytest.MonkeyPatch) -> None:
    from services.mailback.use_cases import run_local_sync as sync_mod

    class _FakeStage:
        def run(self, ctx) -> None:
            if ctx.progress is None:
                ctx.progress = PipelineProgress()
            ctx.progress.files_downloaded = 2

    monkeypatch.setattr(
        sync_mod,
        "default_stages",
        lambda: [_FakeStage(), _FakeStage()],
    )
    monkeypatch.setattr(sync_mod, "STAGE_LABELS", ("Sync from S3", "Extract ZIPs"))
    monkeypatch.setattr(
        sync_mod,
        "_build_post_sync_summary",
        lambda ctx, **kwargs: {"files_matched": 0},
    )

    summary = sync_mod.run_local_mailback_sync(capture_stdout=False)
    assert "stage_results" in summary
    assert len(summary["stage_results"]) == 2
    assert summary["stage_results"][0]["stage_name"] == "Sync from S3"
    assert summary["stage_results"][0]["status"] == "success"
    assert summary["stage_results"][1]["stage_name"] == "Extract ZIPs"


def test_run_local_sync_stage_failure_reraises(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path,
) -> None:
    from services.mailback.use_cases import run_local_sync as sync_mod

    runs_dir = tmp_path / "_runs"
    runs_dir.mkdir()
    monkeypatch.setattr(
        "services.mailback.aws.run_summary.local_runs_dir",
        lambda: runs_dir,
    )

    class _FailStage:
        def run(self, ctx) -> None:
            raise RuntimeError("sync broke")

    monkeypatch.setattr(sync_mod, "default_stages", lambda: [_FailStage()])
    monkeypatch.setattr(sync_mod, "STAGE_LABELS", ("Sync from S3",))

    with pytest.raises(RuntimeError, match="sync broke"):
        sync_mod.run_local_mailback_sync(capture_stdout=False)

    assert list(runs_dir.glob("*.json")) != []
