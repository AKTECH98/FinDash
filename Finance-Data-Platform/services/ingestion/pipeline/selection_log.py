"""Logging for overlap-skipped report candidates."""

from __future__ import annotations

from pathlib import Path

from services.ingestion.catalog.reports import SkippedCandidate
from services.ingestion.logging.run_logger import RunLogger


def _date_range_label(from_date: str | None, to_date: str | None) -> str:
    from_label = from_date or "—"
    to_label = to_date or "—"
    return f"{from_label} → {to_label}"


def _format_selected_candidate_message(stage: int, report_family: str, candidate) -> str:
    parts = [
        f"Stage {stage} selected {report_family} {candidate.report_no}",
        candidate.message_id,
        _date_range_label(candidate.from_date, candidate.to_date),
    ]
    if candidate.local_path:
        parts.append(Path(candidate.local_path).name)
    return " · ".join(parts)


def log_overlap_skips(logger: RunLogger, skipped: tuple[SkippedCandidate, ...]) -> None:
    for skip in skipped:
        candidate = skip.candidate
        logger.warn(
            f"Skipped overlapping {candidate.report_no}",
            reason=skip.reason,
            message_id=candidate.message_id,
            broker_code=candidate.broker_code,
            from_date=candidate.from_date,
            to_date=candidate.to_date,
            overlapping_message_id=skip.overlapping_message_id,
            overlapping_from_date=skip.overlapping_from_date,
            overlapping_to_date=skip.overlapping_to_date,
        )


def log_selected_candidate(
    logger: RunLogger,
    *,
    stage: int,
    report_family: str,
    candidate,
) -> None:
    logger.info(
        _format_selected_candidate_message(stage, report_family, candidate),
        message_id=candidate.message_id,
        broker_code=candidate.broker_code,
        from_date=candidate.from_date,
        to_date=candidate.to_date,
    )
