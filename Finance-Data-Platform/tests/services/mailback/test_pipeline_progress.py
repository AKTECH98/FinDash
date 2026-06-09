"""Tests for PipelineProgress overall_fraction and derived fields."""

from __future__ import annotations

from services.mailback.pipeline.progress import PipelineProgress


def test_overall_fraction_increases_through_process_stage():
    p = PipelineProgress()
    fractions: list[float] = []

    p.stage = "search"
    fractions.append(p.overall_fraction)

    p.stage = "filter"
    p.filter_total = 4
    p.filter_done = 4
    fractions.append(p.overall_fraction)

    p.stage = "process"
    p.files_matched = 2
    p.files_downloaded = 1
    fractions.append(p.overall_fraction)
    p.files_downloaded = 2
    fractions.append(p.overall_fraction)

    p.stage = "done"
    fractions.append(p.overall_fraction)

    assert p.overall_percent == 100

    for prev, curr in zip(fractions, fractions[1:]):
        assert curr >= prev
    assert fractions[0] == 0.0
    assert fractions[-1] == 1.0


def test_download_activity_compact_history_and_current_details():
    p = PipelineProgress(stage="process")
    p.begin_current_file("a.zip")
    p.push_current_detail("Extracting ZIP…")
    p.finish_current_file("a.zip", "success")
    p.begin_current_file("b.zip")
    p.push_current_detail("Extract failed")
    p.finish_current_file("b.zip", "failed extract")

    text = p.download_activity_text()
    assert "a.zip — success" in text
    assert "b.zip — failed extract" in text
    assert "Extracting" not in text
    assert p.current_file_name == ""


def test_status_text_filter_stage():
    p = PipelineProgress(
        stage="filter",
        filter_done=2,
        filter_total=5,
        current_subject="Test",
    )
    text = p.status_text()
    assert "Filter" in text
    assert "2/5" in text


def test_local_overall_fraction_stage1_substeps() -> None:
    p = PipelineProgress(sync_phase="downloads")
    fractions: list[float] = [p.local_overall_fraction]

    p.complete_sync_substep("downloads")
    p.sync_phase = "run_manifests"
    fractions.append(p.local_overall_fraction)

    p.complete_sync_substep("run_manifests")
    p.sync_phase = "db_sync"
    fractions.append(p.local_overall_fraction)

    p.complete_sync_substep("db_sync")
    p.sync_phase = "extract"
    p.files_matched = 2
    fractions.append(p.local_overall_fraction)

    p.files_extracted = 1
    fractions.append(p.local_overall_fraction)

    p.files_extracted = 2
    p.sync_phase = "done"
    fractions.append(p.local_overall_fraction)

    assert p.local_overall_percent == 100
    for prev, curr in zip(fractions, fractions[1:]):
        assert curr >= prev
    assert fractions[-1] == 1.0


def test_local_status_text_extract_stage() -> None:
    p = PipelineProgress(
        sync_phase="extract",
        files_matched=3,
        files_extracted=1,
        current_file="report.zip",
    )
    text = p.local_status_text()
    assert "Stage 2" in text
    assert "1/3" in text
    assert "report.zip" in text
