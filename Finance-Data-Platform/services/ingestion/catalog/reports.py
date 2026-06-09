"""Report catalog: broker-filtered selection from reports.db."""

from __future__ import annotations

import sqlite3
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from services.ingestion.config import INVALID_BROKER_CODES, is_valid_broker_code
from services.ingestion.utils.dates import parse_report_date

SKIP_OVERLAP_SHORTER_DURATION = "overlap_shorter_duration"
SKIP_OVERLAP_BEFORE_WATERMARK = "overlap_before_watermark"
SKIP_OVERLAP_MISSING_TO_DATE = "overlap_missing_to_date"

REPORT_CANDIDATE_SQL = """
SELECT
    rm.message_id,
    rm.report_no,
    rm.broker_code,
    rm.from_date,
    rm.to_date,
    mf.local_path,
    msg.mail_received_at
FROM report_metadata rm
JOIN message_files mf ON mf.message_id = rm.message_id
JOIN messages msg ON msg.message_id = rm.message_id
WHERE {where_clause}
  AND msg.deleted = 0
"""

LIST_REPORT_FILES_SQL = """
SELECT
    rm.message_id,
    rm.report_no,
    rm.broker_code,
    rm.from_date,
    rm.to_date,
    mf.local_path,
    COALESCE(mf.filename, '') AS filename,
    msg.mail_received_at
FROM report_metadata rm
JOIN message_files mf ON mf.message_id = rm.message_id
JOIN messages msg ON msg.message_id = rm.message_id
WHERE msg.deleted = 0
  AND rm.broker_code IS NOT NULL
  AND rm.broker_code != ''
  AND rm.broker_code != 'NOT PROVIDED'
  {extra_filters}
ORDER BY rm.broker_code, rm.report_no, rm.from_date, msg.mail_received_at
"""


@dataclass(frozen=True)
class ReportCandidate:
    message_id: str
    report_no: str
    broker_code: str
    from_date: str | None
    to_date: str | None
    local_path: str
    mail_received_at: str | None

    @property
    def duration_days(self) -> float:
        start = parse_report_date(self.from_date)
        end = parse_report_date(self.to_date)
        if start is None or end is None:
            return -1.0
        return (end - start).total_seconds() / 86400.0


@dataclass(frozen=True)
class ReportFileRow:
    message_id: str
    report_no: str
    broker_code: str
    from_date: str | None
    to_date: str | None
    local_path: str
    filename: str | None
    mail_received_at: str | None
    ingested: bool

    @property
    def duration_days(self) -> float:
        start = parse_report_date(self.from_date)
        end = parse_report_date(self.to_date)
        if start is None or end is None:
            return -1.0
        return (end - start).total_seconds() / 86400.0


@dataclass(frozen=True)
class SkippedCandidate:
    candidate: ReportCandidate
    reason: str
    overlapping_message_id: str | None = None
    overlapping_from_date: str | None = None
    overlapping_to_date: str | None = None


@dataclass(frozen=True)
class LongestDurationResult:
    selected: tuple[ReportCandidate, ...]
    skipped: tuple[SkippedCandidate, ...]


@dataclass(frozen=True)
class IncrementalSelectionResult:
    selected: tuple[ReportCandidate, ...]
    skipped: tuple[SkippedCandidate, ...]


def _row_to_candidate(row: sqlite3.Row) -> ReportCandidate:
    return ReportCandidate(
        message_id=row["message_id"],
        report_no=row["report_no"],
        broker_code=row["broker_code"],
        from_date=row["from_date"],
        to_date=row["to_date"],
        local_path=row["local_path"],
        mail_received_at=row["mail_received_at"],
    )


def _ingested_message_ids(warehouse_conn: sqlite3.Connection | None) -> set[str]:
    if warehouse_conn is None:
        return set()
    rows = warehouse_conn.execute("SELECT message_id FROM ingested_source_files").fetchall()
    return {row[0] for row in rows}


def max_ingested_to_date(
    warehouse_conn: sqlite3.Connection | None,
    broker_code: str,
    report_nos: tuple[str, ...],
) -> datetime | None:
    if warehouse_conn is None or not report_nos:
        return None

    placeholders = ", ".join("?" for _ in report_nos)
    rows = warehouse_conn.execute(
        f"""
        SELECT to_date
        FROM ingested_source_files
        WHERE broker_code = ?
          AND report_no IN ({placeholders})
        """,
        (broker_code, *report_nos),
    ).fetchall()

    max_dt: datetime | None = None
    for row in rows:
        parsed = parse_report_date(row[0])
        if parsed is not None and (max_dt is None or parsed > max_dt):
            max_dt = parsed
    return max_dt


def _fetch_candidates(
    reports_db: Path,
    warehouse_conn: sqlite3.Connection | None,
    broker_code: str,
    report_nos: tuple[str, ...],
) -> list[ReportCandidate]:
    if not is_valid_broker_code(broker_code):
        raise ValueError(f"Invalid broker_code: {broker_code!r}")
    if not report_nos:
        return []

    placeholders = ", ".join("?" for _ in report_nos)
    where_clause = (
        f"rm.report_no IN ({placeholders})\n"
        "  AND rm.broker_code = ?\n"
        "  AND rm.broker_code IS NOT NULL\n"
        "  AND rm.broker_code != ''\n"
        "  AND rm.broker_code != 'NOT PROVIDED'"
    )
    sql = REPORT_CANDIDATE_SQL.format(where_clause=where_clause)

    conn = sqlite3.connect(reports_db)
    conn.row_factory = sqlite3.Row
    try:
        rows = conn.execute(sql, (*report_nos, broker_code)).fetchall()
    finally:
        conn.close()

    ingested = _ingested_message_ids(warehouse_conn)

    candidates: list[ReportCandidate] = []
    for row in rows:
        if row["message_id"] in ingested:
            continue
        candidates.append(_row_to_candidate(row))
    return candidates


def fetch_candidates_by_message_ids(
    reports_db: Path,
    message_ids: tuple[str, ...],
    *,
    warehouse_conn: sqlite3.Connection | None = None,
) -> list[ReportCandidate]:
    if not message_ids:
        return []

    placeholders = ", ".join("?" for _ in message_ids)
    where_clause = f"rm.message_id IN ({placeholders})"
    sql = REPORT_CANDIDATE_SQL.format(where_clause=where_clause)

    conn = sqlite3.connect(reports_db)
    conn.row_factory = sqlite3.Row
    try:
        rows = conn.execute(sql, message_ids).fetchall()
    finally:
        conn.close()

    ingested = _ingested_message_ids(warehouse_conn)
    candidates: list[ReportCandidate] = []
    for row in rows:
        if row["message_id"] in ingested:
            continue
        candidates.append(_row_to_candidate(row))
    return candidates


def list_report_files(
    reports_db: Path,
    *,
    broker_codes: tuple[str, ...] | None = None,
    report_nos: tuple[str, ...] | None = None,
    warehouse_conn: sqlite3.Connection | None = None,
    include_ingested: bool = True,
) -> list[ReportFileRow]:
    extra_filters: list[str] = []
    params: list[str] = []

    if broker_codes:
        placeholders = ", ".join("?" for _ in broker_codes)
        extra_filters.append(f"AND rm.broker_code IN ({placeholders})")
        params.extend(broker_codes)
    if report_nos:
        placeholders = ", ".join("?" for _ in report_nos)
        extra_filters.append(f"AND rm.report_no IN ({placeholders})")
        params.extend(report_nos)

    sql = LIST_REPORT_FILES_SQL.format(extra_filters="\n  ".join(extra_filters))
    conn = sqlite3.connect(reports_db)
    conn.row_factory = sqlite3.Row
    try:
        rows = conn.execute(sql, params).fetchall()
    finally:
        conn.close()

    ingested = _ingested_message_ids(warehouse_conn)
    results: list[ReportFileRow] = []
    for row in rows:
        is_ingested = row["message_id"] in ingested
        if not include_ingested and is_ingested:
            continue
        results.append(
            ReportFileRow(
                message_id=row["message_id"],
                report_no=row["report_no"],
                broker_code=row["broker_code"],
                from_date=row["from_date"],
                to_date=row["to_date"],
                local_path=row["local_path"],
                filename=row["filename"],
                mail_received_at=row["mail_received_at"],
                ingested=is_ingested,
            )
        )
    return results


def _longest_sort_key(item: ReportCandidate, prefer_report_no: str | None) -> tuple:
    prefer_rank = 0 if prefer_report_no and item.report_no == prefer_report_no else 1
    mail = item.mail_received_at or ""
    return (item.duration_days, -prefer_rank, mail)


def _chronological_sort_key(item: ReportCandidate) -> tuple:
    return (
        parse_report_date(item.from_date) or datetime.min,
        item.mail_received_at or "",
    )


def _latest_ingested_source(
    warehouse_conn: sqlite3.Connection | None,
    broker_code: str,
    report_no: str,
) -> tuple[str, str | None, str | None] | None:
    if warehouse_conn is None:
        return None
    row = warehouse_conn.execute(
        """
        SELECT message_id, from_date, to_date
        FROM ingested_source_files
        WHERE broker_code = ? AND report_no = ?
        ORDER BY to_date DESC, ingested_at DESC
        LIMIT 1
        """,
        (broker_code, report_no),
    ).fetchone()
    if row is None:
        return None
    return (row[0], row[1], row[2])


def _enrich_watermark_skips(
    skipped: tuple[SkippedCandidate, ...],
    warehouse_conn: sqlite3.Connection | None,
) -> tuple[SkippedCandidate, ...]:
    if warehouse_conn is None or not skipped:
        return skipped
    enriched: list[SkippedCandidate] = []
    for skip in skipped:
        if skip.reason != SKIP_OVERLAP_BEFORE_WATERMARK:
            enriched.append(skip)
            continue
        source = _latest_ingested_source(
            warehouse_conn,
            skip.candidate.broker_code,
            skip.candidate.report_no,
        )
        if source is None:
            enriched.append(skip)
            continue
        enriched.append(
            SkippedCandidate(
                candidate=skip.candidate,
                reason=skip.reason,
                overlapping_message_id=source[0],
                overlapping_from_date=source[1],
                overlapping_to_date=source[2],
            )
        )
    return tuple(enriched)


def split_longest_duration(
    candidates: list[ReportCandidate],
    *,
    prefer_report_no: str | None = None,
    max_ingested: datetime | None = None,
) -> LongestDurationResult:
    if not candidates:
        return LongestDurationResult(selected=(), skipped=())

    if max_ingested is None:
        winner = max(candidates, key=lambda item: _longest_sort_key(item, prefer_report_no))
        skipped = [
            SkippedCandidate(
                candidate=item,
                reason=SKIP_OVERLAP_SHORTER_DURATION,
                overlapping_message_id=winner.message_id,
                overlapping_from_date=winner.from_date,
                overlapping_to_date=winner.to_date,
            )
            for item in candidates
            if item.message_id != winner.message_id
        ]
        return LongestDurationResult(selected=(winner,), skipped=tuple(skipped))

    selected: list[ReportCandidate] = []
    skipped: list[SkippedCandidate] = []
    for item in candidates:
        end = parse_report_date(item.to_date)
        if end is not None and end > max_ingested:
            selected.append(item)
        elif end is not None and end <= max_ingested:
            skipped.append(SkippedCandidate(item, SKIP_OVERLAP_BEFORE_WATERMARK))
        else:
            skipped.append(SkippedCandidate(item, SKIP_OVERLAP_MISSING_TO_DATE))

    selected.sort(key=_chronological_sort_key)
    return LongestDurationResult(selected=tuple(selected), skipped=tuple(skipped))


def select_longest_duration_with_skips(
    reports_db: Path,
    broker_code: str,
    report_nos: tuple[str, ...],
    *,
    warehouse_conn: sqlite3.Connection | None = None,
    prefer_report_no: str | None = None,
) -> LongestDurationResult:
    candidates = _fetch_candidates(reports_db, warehouse_conn, broker_code, report_nos)
    max_ingested = max_ingested_to_date(warehouse_conn, broker_code, report_nos)
    result = split_longest_duration(
        candidates,
        prefer_report_no=prefer_report_no,
        max_ingested=max_ingested,
    )
    return LongestDurationResult(
        selected=result.selected,
        skipped=_enrich_watermark_skips(result.skipped, warehouse_conn),
    )


def select_longest_duration(
    reports_db: Path,
    broker_code: str,
    report_nos: tuple[str, ...],
    *,
    warehouse_conn: sqlite3.Connection | None = None,
    prefer_report_no: str | None = None,
) -> ReportCandidate | None:
    selected = select_longest_duration_with_skips(
        reports_db,
        broker_code,
        report_nos,
        warehouse_conn=warehouse_conn,
        prefer_report_no=prefer_report_no,
    ).selected
    return selected[0] if selected else None


def _effective_cutoff(
    since_to_date: str | None,
    max_ingested: datetime | None,
) -> datetime | None:
    since = parse_report_date(since_to_date) if since_to_date else None
    cutoff = since
    if max_ingested is not None and (cutoff is None or max_ingested > cutoff):
        cutoff = max_ingested
    return cutoff


def split_incremental(
    candidates: list[ReportCandidate],
    since_to_date: str | None,
    *,
    max_ingested: datetime | None = None,
) -> IncrementalSelectionResult:
    cutoff = _effective_cutoff(since_to_date, max_ingested)
    selected: list[ReportCandidate] = []
    skipped: list[SkippedCandidate] = []

    for item in candidates:
        end = parse_report_date(item.to_date)
        if cutoff is None:
            selected.append(item)
        elif end is not None and end > cutoff:
            selected.append(item)
        elif end is not None and end <= cutoff:
            skipped.append(SkippedCandidate(item, SKIP_OVERLAP_BEFORE_WATERMARK))
        else:
            skipped.append(SkippedCandidate(item, SKIP_OVERLAP_MISSING_TO_DATE))

    selected.sort(key=_chronological_sort_key)
    return IncrementalSelectionResult(selected=tuple(selected), skipped=tuple(skipped))


def select_incremental_with_skips(
    reports_db: Path,
    broker_code: str,
    report_nos: tuple[str, ...],
    since_to_date: str | None,
    *,
    warehouse_conn: sqlite3.Connection | None = None,
) -> IncrementalSelectionResult:
    candidates = _fetch_candidates(reports_db, warehouse_conn, broker_code, report_nos)
    max_ingested = max_ingested_to_date(warehouse_conn, broker_code, report_nos)
    result = split_incremental(candidates, since_to_date, max_ingested=max_ingested)
    return IncrementalSelectionResult(
        selected=result.selected,
        skipped=_enrich_watermark_skips(result.skipped, warehouse_conn),
    )


def select_incremental(
    reports_db: Path,
    broker_code: str,
    report_nos: tuple[str, ...],
    since_to_date: str | None,
    *,
    warehouse_conn: sqlite3.Connection | None = None,
) -> list[ReportCandidate]:
    return list(
        select_incremental_with_skips(
            reports_db,
            broker_code,
            report_nos,
            since_to_date,
            warehouse_conn=warehouse_conn,
        ).selected
    )


def _parse_mail_received_at(value: str | None) -> datetime | None:
    if not value or not str(value).strip():
        return None
    text = str(value).strip()
    try:
        parsed = datetime.fromisoformat(text.replace("Z", "+00:00"))
        if parsed.tzinfo is not None:
            return parsed.replace(tzinfo=None)
        return parsed
    except ValueError:
        return parse_report_date(text)


def split_incremental_aum(
    candidates: list[ReportCandidate],
    since_to_date: str | None,
    *,
    max_ingested: datetime | None = None,
) -> IncrementalSelectionResult:
    cutoff = _effective_cutoff(since_to_date, max_ingested)
    selected: list[ReportCandidate] = []
    skipped: list[SkippedCandidate] = []

    for item in candidates:
        end = parse_report_date(item.to_date)
        mail_at = _parse_mail_received_at(item.mail_received_at)

        if cutoff is None:
            selected.append(item)
        elif end is not None and end > cutoff:
            selected.append(item)
        elif end is None and mail_at is not None and mail_at > cutoff:
            selected.append(item)
        elif end is not None and end <= cutoff:
            skipped.append(SkippedCandidate(item, SKIP_OVERLAP_BEFORE_WATERMARK))
        else:
            skipped.append(SkippedCandidate(item, SKIP_OVERLAP_MISSING_TO_DATE))

    selected.sort(key=_chronological_sort_key)
    return IncrementalSelectionResult(selected=tuple(selected), skipped=tuple(skipped))


def select_incremental_aum_with_skips(
    reports_db: Path,
    broker_code: str,
    report_nos: tuple[str, ...],
    since_to_date: str | None,
    *,
    warehouse_conn: sqlite3.Connection | None = None,
) -> IncrementalSelectionResult:
    candidates = _fetch_candidates(reports_db, warehouse_conn, broker_code, report_nos)
    max_ingested = max_ingested_to_date(warehouse_conn, broker_code, report_nos)
    result = split_incremental_aum(candidates, since_to_date, max_ingested=max_ingested)
    return IncrementalSelectionResult(
        selected=result.selected,
        skipped=_enrich_watermark_skips(result.skipped, warehouse_conn),
    )


def select_incremental_aum(
    reports_db: Path,
    broker_code: str,
    report_nos: tuple[str, ...],
    since_to_date: str | None,
    *,
    warehouse_conn: sqlite3.Connection | None = None,
) -> list[ReportCandidate]:
    """Incremental AUM selection with mail_received_at fallback when to_date is null."""
    return list(
        select_incremental_aum_with_skips(
            reports_db,
            broker_code,
            report_nos,
            since_to_date,
            warehouse_conn=warehouse_conn,
        ).selected
    )


def candidate_chronological_key(item: ReportCandidate) -> tuple:
    return (
        item.broker_code,
        item.report_no,
        parse_report_date(item.from_date) or datetime.min,
        item.mail_received_at or "",
    )


def discover_broker_pairs(reports_db: Path) -> list[tuple[str, str]]:
    conn = sqlite3.connect(reports_db)
    conn.row_factory = sqlite3.Row
    try:
        rows = conn.execute(
            """
            SELECT DISTINCT rm.report_no, rm.broker_code
            FROM report_metadata rm
            JOIN messages msg ON msg.message_id = rm.message_id
            WHERE msg.deleted = 0
              AND rm.broker_code IS NOT NULL
              AND rm.broker_code != ''
              AND rm.broker_code != 'NOT PROVIDED'
            """
        ).fetchall()
    finally:
        conn.close()

    pairs: set[tuple[str, str]] = set()
    cams_reports = {"WBR2", "WBR9", "WBR22", "WBR39"}
    kf_reports = {"MFSD201", "MFSD203", "MFSD211", "MFSD307", "MFSD310", "MFSD311"}

    for row in rows:
        report_no = row["report_no"]
        broker_code = row["broker_code"]
        if broker_code in INVALID_BROKER_CODES:
            continue
        if report_no in cams_reports:
            pairs.add(("CAMS", broker_code))
        elif report_no in kf_reports:
            pairs.add(("KFINTECH", broker_code))
    return sorted(pairs)
