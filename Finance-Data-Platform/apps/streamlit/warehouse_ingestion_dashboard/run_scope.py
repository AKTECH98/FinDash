"""Resolve brokers/message_ids scope for Run page ingestion."""

from __future__ import annotations

from services.ingestion.catalog.reports import ReportFileRow


def resolve_run_scope(
    filter_brokers: list[str],
    filter_reports: list[str],
    filtered_files: list[ReportFileRow],
    selected_message_ids: list[str],
) -> tuple[tuple[str, ...] | None, frozenset[str] | None]:
    if selected_message_ids:
        message_ids = frozenset(selected_message_ids)
        brokers = tuple(filter_brokers) if filter_brokers else None
        return brokers, message_ids

    brokers: tuple[str, ...] | None = None
    message_ids: frozenset[str] | None = None

    if filter_reports:
        message_ids = frozenset(f.message_id for f in filtered_files)
        if filter_brokers:
            brokers = tuple(filter_brokers)
    elif filter_brokers:
        brokers = tuple(filter_brokers)

    return brokers, message_ids
