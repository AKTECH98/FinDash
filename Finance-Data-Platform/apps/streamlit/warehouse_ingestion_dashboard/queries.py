"""Read-only queries for warehouse ingestion dashboard."""

from __future__ import annotations

import json
import sqlite3
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Literal

from apps.streamlit.shared.db import ensure_warehouse_db
from apps.streamlit.warehouse_ingestion_dashboard.coverage import (
    COVERAGE_EPOCH,
    CoverageGap,
    CoverageSegment,
    build_coverage_segments,
    classify_gaps,
    coverage_window_end,
    covered_days,
    find_gaps,
    merge_intervals,
    window_days,
)
from services.ingestion.catalog.reports import ReportFileRow, discover_broker_pairs, list_report_files
from services.ingestion.config import (
    AUM_REPORTS,
    COVERAGE_REPORTS,
    DEFAULT_DOWNLOADS_ROOT,
    DEFAULT_REPORTS_DB,
    DEFAULT_WAREHOUSE_DB,
    TRANSACTION_REPORTS,
)
from services.ingestion.utils.dates import parse_report_date
from services.ingestion.warehouse.connection import connect


@dataclass(frozen=True)
class RunRow:
    run_id: str
    stage: int | None
    status: str
    trigger_mode: str
    started_at: str
    finished_at: str | None
    summary: dict


@dataclass(frozen=True)
class RunProgress:
    run_id: str
    status: str
    event_count: int
    file_count: int
    rows_inserted: int
    rows_updated: int
    rows_skipped: int
    conflicts: int
    latest_message: str | None
    latest_level: str | None
    broker_index: int | None
    broker_total: int | None
    current_broker: str | None


@dataclass(frozen=True)
class RunHistoryMetrics:
    run_id: str
    files: int
    rows_inserted: int
    rows_updated: int
    rows_skipped: int
    conflicts: int
    warnings: int
    errors: int


def _empty_history_metrics(run_id: str) -> RunHistoryMetrics:
    return RunHistoryMetrics(
        run_id=run_id,
        files=0,
        rows_inserted=0,
        rows_updated=0,
        rows_skipped=0,
        conflicts=0,
        warnings=0,
        errors=0,
    )


def _parse_coverage_range(
    from_date: str | None,
    to_date: str | None,
) -> tuple[datetime, datetime] | None:
    start = parse_report_date(from_date)
    end = parse_report_date(to_date)
    if start is None and end is None:
        return None
    if start is None:
        start = end
    if end is None:
        end = start
    assert start is not None and end is not None
    if end < start:
        start, end = end, start
    return start, end


def _row_to_run(row: sqlite3.Row) -> RunRow:
    summary = json.loads(row["summary_json"]) if row["summary_json"] else {}
    return RunRow(
        run_id=row["run_id"],
        stage=row["stage"],
        status=row["status"],
        trigger_mode=row["trigger_mode"],
        started_at=row["started_at"],
        finished_at=row["finished_at"],
        summary=summary,
    )


def fetch_all_runs(conn: sqlite3.Connection) -> list[RunRow]:
    rows = conn.execute(
        """
        SELECT run_id, stage, status, trigger_mode, started_at, finished_at, summary_json
        FROM ingestion_runs
        ORDER BY started_at DESC
        """
    ).fetchall()
    return [_row_to_run(row) for row in rows]


def describe_run_kind(run: RunRow, events: list[sqlite3.Row] | None = None) -> str:
    label = run.summary.get("run_kind_label")
    if label:
        return str(label)

    if events:
        messages = {row["message"] for row in events}
        if any(msg.startswith("Custom ingestion") for msg in messages):
            return "Custom selection"
        if "Broker start" in messages:
            return "Full (auto)"

    if run.stage is not None:
        return f"Stage {run.stage}"

    stages = run.summary.get("stages")
    if stages:
        sorted_stages = sorted(stages)
        if len(sorted_stages) == 1:
            return f"Stage {sorted_stages[0]}"
        return "Stages " + ", ".join(str(s) for s in sorted_stages)

    if run.summary.get("stage1_ran"):
        return "Stage 1"

    if run.summary.get("brokers_processed"):
        return "Full (auto)"

    return "Unknown"


def fetch_run_event_stats(conn: sqlite3.Connection, run_id: str) -> dict[str, int]:
    rows = conn.execute(
        """
        SELECT level, COUNT(*) AS count
        FROM ingestion_run_events
        WHERE run_id = ?
        GROUP BY level
        """,
        (run_id,),
    ).fetchall()
    stats = {"INFO": 0, "WARN": 0, "ERROR": 0}
    for row in rows:
        stats[row["level"]] = row["count"]
    return stats


def fetch_run_metrics_batch(
    conn: sqlite3.Connection,
    runs: list[RunRow],
) -> dict[str, RunHistoryMetrics]:
    if not runs:
        return {}

    run_ids = tuple(run.run_id for run in runs)
    placeholders = ", ".join("?" for _ in run_ids)
    metrics = {run_id: _empty_history_metrics(run_id) for run_id in run_ids}

    for run in runs:
        metrics[run.run_id] = RunHistoryMetrics(
            run_id=run.run_id,
            files=0,
            rows_inserted=0,
            rows_updated=0,
            rows_skipped=0,
            conflicts=int(run.summary.get("conflicts", 0)),
            warnings=0,
            errors=0,
        )

    file_rows = conn.execute(
        f"""
        SELECT run_id,
               COUNT(*) AS files,
               COALESCE(SUM(rows_inserted), 0) AS rows_inserted,
               COALESCE(SUM(rows_updated), 0) AS rows_updated,
               COALESCE(SUM(rows_skipped), 0) AS rows_skipped
        FROM ingestion_run_files
        WHERE run_id IN ({placeholders})
        GROUP BY run_id
        """,
        run_ids,
    ).fetchall()
    for row in file_rows:
        current = metrics[row["run_id"]]
        metrics[row["run_id"]] = RunHistoryMetrics(
            run_id=current.run_id,
            files=int(row["files"]),
            rows_inserted=int(row["rows_inserted"]),
            rows_updated=int(row["rows_updated"]),
            rows_skipped=int(row["rows_skipped"]),
            conflicts=current.conflicts,
            warnings=current.warnings,
            errors=current.errors,
        )

    event_rows = conn.execute(
        f"""
        SELECT run_id, level, COUNT(*) AS count
        FROM ingestion_run_events
        WHERE run_id IN ({placeholders})
          AND level IN ('WARN', 'ERROR')
        GROUP BY run_id, level
        """,
        run_ids,
    ).fetchall()
    for row in event_rows:
        current = metrics[row["run_id"]]
        warnings = current.warnings
        errors = current.errors
        if row["level"] == "WARN":
            warnings = int(row["count"])
        elif row["level"] == "ERROR":
            errors = int(row["count"])
        metrics[row["run_id"]] = RunHistoryMetrics(
            run_id=current.run_id,
            files=current.files,
            rows_inserted=current.rows_inserted,
            rows_updated=current.rows_updated,
            rows_skipped=current.rows_skipped,
            conflicts=current.conflicts,
            warnings=warnings,
            errors=errors,
        )

    return metrics


def fetch_run(conn: sqlite3.Connection, run_id: str) -> RunRow | None:
    row = conn.execute(
        """
        SELECT run_id, stage, status, trigger_mode, started_at, finished_at, summary_json
        FROM ingestion_runs WHERE run_id = ?
        """,
        (run_id,),
    ).fetchone()
    if row is None:
        return None
    return _row_to_run(row)


def fetch_run_events(conn: sqlite3.Connection, run_id: str) -> list[sqlite3.Row]:
    return conn.execute(
        """
        SELECT id, level, message, context_json, created_at
        FROM ingestion_run_events
        WHERE run_id = ?
        ORDER BY id
        """,
        (run_id,),
    ).fetchall()


def fetch_run_files(conn: sqlite3.Connection, run_id: str) -> list[sqlite3.Row]:
    return conn.execute(
        """
        SELECT message_id, report_no, broker_code, registrar, local_path,
               from_date, to_date, rows_read, rows_inserted, rows_updated,
               rows_skipped, errors
        FROM ingestion_run_files
        WHERE run_id = ?
        ORDER BY id
        """,
        (run_id,),
    ).fetchall()


def fetch_run_file_counts(conn: sqlite3.Connection, run_id: str) -> tuple[int, int]:
    ingested = conn.execute(
        "SELECT COUNT(*) FROM ingestion_run_files WHERE run_id = ?",
        (run_id,),
    ).fetchone()[0]
    skipped = conn.execute(
        """
        SELECT COUNT(*)
        FROM ingestion_run_events
        WHERE run_id = ?
          AND level = 'WARN'
          AND message LIKE 'Skipped overlapping%'
        """,
        (run_id,),
    ).fetchone()[0]
    return int(ingested), int(skipped)


def poll_run_progress(conn: sqlite3.Connection, run_id: str) -> RunProgress:
    run = fetch_run(conn, run_id)
    status = run.status if run else "unknown"

    event_count = conn.execute(
        "SELECT COUNT(*) FROM ingestion_run_events WHERE run_id = ?",
        (run_id,),
    ).fetchone()[0]

    file_stats = conn.execute(
        """
        SELECT COUNT(*) AS file_count,
               COALESCE(SUM(rows_inserted), 0) AS rows_inserted,
               COALESCE(SUM(rows_updated), 0) AS rows_updated,
               COALESCE(SUM(rows_skipped), 0) AS rows_skipped
        FROM ingestion_run_files WHERE run_id = ?
        """,
        (run_id,),
    ).fetchone()

    latest = conn.execute(
        """
        SELECT level, message, context_json
        FROM ingestion_run_events
        WHERE run_id = ?
        ORDER BY id DESC
        LIMIT 1
        """,
        (run_id,),
    ).fetchone()

    broker_index = None
    broker_total = None
    current_broker = None
    if latest and latest["context_json"]:
        ctx = json.loads(latest["context_json"])
        broker_index = ctx.get("index")
        broker_total = ctx.get("total")
        if ctx.get("registrar") and ctx.get("broker_code"):
            current_broker = f"{ctx['registrar']}/{ctx['broker_code']}"

    conflicts = 0
    if run:
        conflicts = int(run.summary.get("conflicts", 0))

    return RunProgress(
        run_id=run_id,
        status=status,
        event_count=event_count,
        file_count=file_stats["file_count"],
        rows_inserted=file_stats["rows_inserted"],
        rows_updated=file_stats["rows_updated"],
        rows_skipped=file_stats["rows_skipped"],
        conflicts=conflicts,
        latest_message=latest["message"] if latest else None,
        latest_level=latest["level"] if latest else None,
        broker_index=broker_index,
        broker_total=broker_total,
        current_broker=current_broker,
    )


def fetch_report_files(
    reports_db: Path,
    warehouse_db: Path,
    *,
    broker_codes: tuple[str, ...] | None = None,
    report_nos: tuple[str, ...] | None = None,
    include_ingested: bool = True,
) -> list[ReportFileRow]:
    ensure_warehouse_db(warehouse_db)
    wh_conn = connect(warehouse_db)
    try:
        return list_report_files(
            reports_db,
            broker_codes=broker_codes,
            report_nos=report_nos,
            warehouse_conn=wh_conn,
            include_ingested=include_ingested,
        )
    finally:
        wh_conn.close()


def fetch_broker_options(reports_db: Path) -> list[str]:
    return sorted({broker for _, broker in discover_broker_pairs(reports_db)})


def default_paths() -> dict[str, Path]:
    return {
        "warehouse_db": DEFAULT_WAREHOUSE_DB,
        "reports_db": DEFAULT_REPORTS_DB,
        "downloads_root": DEFAULT_DOWNLOADS_ROOT,
    }


@dataclass(frozen=True)
class BrokerCoverageAnalysis:
    segments: tuple[CoverageSegment, ...]
    gaps: tuple[CoverageGap, ...]
    coverage_pct: float
    uningested_catalog_count: int


def fetch_broker_list_for_coverage(reports_db: Path, warehouse_db: Path) -> list[str]:
    brokers: set[str] = set()
    ensure_warehouse_db(warehouse_db)
    wh_conn = connect(warehouse_db)
    try:
        placeholders = ", ".join("?" for _ in COVERAGE_REPORTS)
        rows = wh_conn.execute(
            f"""
            SELECT DISTINCT broker_code
            FROM ingested_source_files
            WHERE broker_code IS NOT NULL
              AND broker_code != ''
              AND report_no IN ({placeholders})
            """,
            COVERAGE_REPORTS,
        ).fetchall()
        brokers.update(row[0] for row in rows if row[0])
    finally:
        wh_conn.close()

    catalog_files = fetch_report_files(
        reports_db,
        warehouse_db,
        report_nos=COVERAGE_REPORTS,
        include_ingested=True,
    )
    brokers.update(file_row.broker_code for file_row in catalog_files if file_row.broker_code)
    return sorted(brokers)


def fetch_coverage_intervals(
    reports_db: Path,
    warehouse_db: Path,
    broker_code: str,
    report_nos: tuple[str, ...],
    *,
    source: Literal["ingested", "catalog"],
) -> list[tuple[datetime, datetime]]:
    intervals: list[tuple[datetime, datetime]] = []

    if source == "ingested":
        ensure_warehouse_db(warehouse_db)
        wh_conn = connect(warehouse_db)
        try:
            placeholders = ", ".join("?" for _ in report_nos)
            rows = wh_conn.execute(
                f"""
                SELECT from_date, to_date
                FROM ingested_source_files
                WHERE broker_code = ?
                  AND report_no IN ({placeholders})
                """,
                (broker_code, *report_nos),
            ).fetchall()
            for row in rows:
                parsed = _parse_coverage_range(row["from_date"], row["to_date"])
                if parsed is not None:
                    intervals.append(parsed)
        finally:
            wh_conn.close()
        return intervals

    catalog_files = fetch_report_files(
        reports_db,
        warehouse_db,
        broker_codes=(broker_code,),
        report_nos=report_nos,
        include_ingested=True,
    )
    for file_row in catalog_files:
        parsed = _parse_coverage_range(file_row.from_date, file_row.to_date)
        if parsed is not None:
            intervals.append(parsed)
    return intervals


def count_uningested_catalog_files(
    reports_db: Path,
    warehouse_db: Path,
    broker_code: str,
    report_nos: tuple[str, ...],
) -> int:
    return len(
        fetch_uningested_catalog_files(reports_db, warehouse_db, broker_code, report_nos)
    )


def fetch_uningested_catalog_files(
    reports_db: Path,
    warehouse_db: Path,
    broker_code: str,
    report_nos: tuple[str, ...],
) -> list[ReportFileRow]:
    catalog_files = fetch_report_files(
        reports_db,
        warehouse_db,
        broker_codes=(broker_code,),
        report_nos=report_nos,
        include_ingested=True,
    )
    uningested = [file_row for file_row in catalog_files if not file_row.ingested]
    uningested.sort(
        key=lambda row: (
            row.report_no,
            row.from_date or "",
            row.mail_received_at or "",
        )
    )
    return uningested


def analyze_broker_coverage(
    reports_db: Path,
    warehouse_db: Path,
    broker_code: str,
    report_nos: tuple[str, ...],
) -> BrokerCoverageAnalysis:
    window_start = COVERAGE_EPOCH
    window_end = coverage_window_end()

    ingested_raw = fetch_coverage_intervals(
        reports_db,
        warehouse_db,
        broker_code,
        report_nos,
        source="ingested",
    )
    catalog_raw = fetch_coverage_intervals(
        reports_db,
        warehouse_db,
        broker_code,
        report_nos,
        source="catalog",
    )

    ingested_merged = merge_intervals(ingested_raw)
    catalog_merged = merge_intervals(catalog_raw)
    gap_ranges = find_gaps(ingested_merged, window_start, window_end)
    gaps = classify_gaps(gap_ranges, catalog_raw)
    segments = build_coverage_segments(ingested_merged, catalog_merged)

    total_days = window_days(window_start, window_end)
    ingested_days = covered_days(ingested_merged, window_start, window_end)
    coverage_pct = (100.0 * ingested_days / total_days) if total_days else 0.0

    return BrokerCoverageAnalysis(
        segments=tuple(segments),
        gaps=tuple(gaps),
        coverage_pct=coverage_pct,
        uningested_catalog_count=count_uningested_catalog_files(
            reports_db,
            warehouse_db,
            broker_code,
            report_nos,
        ),
    )
