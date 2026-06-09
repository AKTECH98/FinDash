"""SQLite read queries for the mailback dashboard (Streamlit-free)."""

from __future__ import annotations

import sqlite3
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import pandas as pd

from services.mailback.config import DB_PATH, FILE_ORIGIN_CAMS, FILE_ORIGIN_KFINTECH
from services.mailback.storage import status as dl_status

_CAMS_ORIGIN_SQL = (
    "(file_origin IS NULL OR TRIM(COALESCE(file_origin, '')) = '' "
    f"OR UPPER(TRIM(file_origin)) = '{FILE_ORIGIN_CAMS}')"
)
_KFINTECH_ORIGIN_SQL = f"UPPER(TRIM(COALESCE(file_origin, ''))) = '{FILE_ORIGIN_KFINTECH}'"

_BROKER_CODE_LABEL = (
    "CASE WHEN distributor_email IS NULL OR TRIM(distributor_email) = '' "
    "THEN 'Unknown' ELSE TRIM(distributor_email) END"
)


@dataclass
class ReportFilters:
    """Optional filters applied to dashboard report queries."""

    registrar: str | None = None
    download_status: str | None = None
    report_no: str | None = None
    broker_codes: list[str] | None = None
    to_emails: list[str] | None = None
    exclude_no_content: bool = True
    include_deleted: bool = False


def _default_filters(filters: ReportFilters | None) -> ReportFilters:
    return filters if filters is not None else ReportFilters()


def catalog_filters(
    broker_key: tuple[str, ...] | None = None,
    *,
    registrar: str | None = None,
    exclude_no_content: bool = True,
) -> ReportFilters:
    """Build ReportFilters for Local Catalog / Command Center queries."""
    return ReportFilters(
        registrar=registrar,
        exclude_no_content=exclude_no_content,
        broker_codes=list(broker_key) if broker_key else None,
    )


def connect_reports_readonly(db_path: str | Path | None = None) -> sqlite3.Connection | None:
    """Open reports.db read-only; return None if the file does not exist."""
    path = Path(db_path or DB_PATH).resolve()
    if not path.is_file():
        return None
    uri = path.as_uri() + "?mode=ro"
    conn = sqlite3.connect(uri, uri=True, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    return conn


def _where_clause(filters: ReportFilters) -> tuple[str, list[Any]]:
    clauses: list[str] = []
    params: list[Any] = []

    if not filters.include_deleted:
        clauses.append("deleted = 0")

    if filters.exclude_no_content:
        clauses.append("download_status != ?")
        params.append(dl_status.NO_CONTENT)

    if filters.download_status is not None:
        clauses.append("download_status = ?")
        params.append(filters.download_status)

    if filters.report_no is not None:
        clauses.append("report_no = ?")
        params.append(filters.report_no)

    if filters.registrar == FILE_ORIGIN_CAMS:
        clauses.append(_CAMS_ORIGIN_SQL)
    elif filters.registrar == FILE_ORIGIN_KFINTECH:
        clauses.append(_KFINTECH_ORIGIN_SQL)

    broker_filter = filters.broker_codes or filters.to_emails
    if broker_filter:
        placeholders = ", ".join("?" * len(broker_filter))
        clauses.append(f"{_BROKER_CODE_LABEL} IN ({placeholders})")
        params.extend(broker_filter)

    if not clauses:
        return "", []
    return " WHERE " + " AND ".join(clauses), params


def get_report_kpis(
    filters: ReportFilters | None = None,
    *,
    db_path: str | Path | None = None,
) -> dict[str, int]:
    """Summary counts for the Local reports metric cards."""
    f = _default_filters(filters)
    conn = connect_reports_readonly(db_path)
    if conn is None:
        return {"total_files": 0, "cams_files": 0, "kfintech_files": 0, "failed_files": 0}

    try:
        where_sql, params = _where_clause(f)
        sql = f"""
            SELECT
                COUNT(*) AS total_files,
                SUM(CASE WHEN {_CAMS_ORIGIN_SQL} THEN 1 ELSE 0 END) AS cams_files,
                SUM(CASE WHEN {_KFINTECH_ORIGIN_SQL} THEN 1 ELSE 0 END) AS kfintech_files,
                SUM(CASE WHEN download_status = ? THEN 1 ELSE 0 END) AS failed_files
            FROM reports
            {where_sql}
        """
        row = conn.execute(sql, [dl_status.FAILED, *params]).fetchone()
    finally:
        conn.close()

    if row is None:
        return {"total_files": 0, "cams_files": 0, "kfintech_files": 0, "failed_files": 0}
    return {
        "total_files": int(row["total_files"] or 0),
        "cams_files": int(row["cams_files"] or 0),
        "kfintech_files": int(row["kfintech_files"] or 0),
        "failed_files": int(row["failed_files"] or 0),
    }


def get_report_status_counts(
    filters: ReportFilters | None = None,
    *,
    db_path: str | Path | None = None,
) -> dict[str, int]:
    f = _default_filters(filters)
    conn = connect_reports_readonly(db_path)
    if conn is None:
        return {}

    try:
        where_sql, params = _where_clause(f)
        sql = f"""
            SELECT download_status, COUNT(*) AS cnt
            FROM reports
            {where_sql}
            GROUP BY download_status
        """
        rows = conn.execute(sql, params).fetchall()
    finally:
        conn.close()

    return {str(row["download_status"]): int(row["cnt"]) for row in rows}


def get_registrar_counts(
    filters: ReportFilters | None = None,
    *,
    db_path: str | Path | None = None,
) -> dict[str, int]:
    """CAMS / KFINTECH counts using the same origin rules as the Local reports tab."""
    f = _default_filters(filters)
    conn = connect_reports_readonly(db_path)
    if conn is None:
        return {FILE_ORIGIN_CAMS: 0, FILE_ORIGIN_KFINTECH: 0}

    try:
        where_sql, params = _where_clause(f)
        sql = f"""
            SELECT
                SUM(CASE WHEN {_CAMS_ORIGIN_SQL} THEN 1 ELSE 0 END) AS cams_files,
                SUM(CASE WHEN {_KFINTECH_ORIGIN_SQL} THEN 1 ELSE 0 END) AS kfintech_files
            FROM reports
            {where_sql}
        """
        row = conn.execute(sql, params).fetchone()
    finally:
        conn.close()

    if row is None:
        return {FILE_ORIGIN_CAMS: 0, FILE_ORIGIN_KFINTECH: 0}
    return {
        FILE_ORIGIN_CAMS: int(row["cams_files"] or 0),
        FILE_ORIGIN_KFINTECH: int(row["kfintech_files"] or 0),
    }


def get_recent_reports(
    filters: ReportFilters | None = None,
    limit: int | None = 200,
    *,
    db_path: str | Path | None = None,
) -> pd.DataFrame:
    f = _default_filters(filters)
    conn = connect_reports_readonly(db_path)
    if conn is None:
        return pd.DataFrame()

    where_sql, params = _where_clause(f)
    sql = f"SELECT * FROM reports{where_sql} ORDER BY created_at DESC"
    if limit is not None:
        sql += " LIMIT ?"
        params = [*params, int(limit)]

    try:
        return pd.read_sql_query(sql, conn, params=params)
    finally:
        conn.close()


def get_failed_reports(
    filters: ReportFilters | None = None,
    *,
    db_path: str | Path | None = None,
) -> pd.DataFrame:
    f = _default_filters(filters)
    f.download_status = dl_status.FAILED
    return get_recent_reports(f, limit=None, db_path=db_path)


def get_report_no_counts(
    filters: ReportFilters | None = None,
    *,
    db_path: str | Path | None = None,
) -> pd.DataFrame:
    """Report type mix for pie charts (report_no labels)."""
    f = _default_filters(filters)
    conn = connect_reports_readonly(db_path)
    if conn is None:
        return pd.DataFrame(columns=["report_no", "count"])

    where_sql, params = _where_clause(f)
    label_expr = (
        "CASE WHEN report_no IS NULL OR TRIM(report_no) = '' "
        "THEN 'Unknown' ELSE TRIM(report_no) END"
    )
    sql = f"""
        SELECT {label_expr} AS report_no, COUNT(*) AS count
        FROM reports
        {where_sql}
        GROUP BY {label_expr}
        ORDER BY count DESC
    """
    try:
        df = pd.read_sql_query(sql, conn, params=params)
    finally:
        conn.close()

    if df.empty:
        return pd.DataFrame(columns=["report_no", "count"])
    return df


def get_report_mail_received_frequency(
    filters: ReportFilters | None = None,
    *,
    db_path: str | Path | None = None,
) -> pd.DataFrame:
    """Daily report counts by mail_received_at date and report_no (for frequency charts)."""
    f = _default_filters(filters)
    conn = connect_reports_readonly(db_path)
    if conn is None:
        return pd.DataFrame(columns=["bucket_date", "report_no", "count"])

    where_sql, params = _where_clause(f)
    label_expr = (
        "CASE WHEN report_no IS NULL OR TRIM(report_no) = '' "
        "THEN 'Unknown' ELSE TRIM(report_no) END"
    )
    extra = (
        " AND mail_received_at IS NOT NULL AND TRIM(mail_received_at) != ''"
    )
    sql = f"""
        SELECT
            DATE(mail_received_at) AS bucket_date,
            {label_expr} AS report_no,
            COUNT(*) AS count
        FROM reports
        {where_sql}{extra}
        GROUP BY bucket_date, {label_expr}
        ORDER BY bucket_date ASC, report_no ASC
    """
    try:
        df = pd.read_sql_query(sql, conn, params=params)
    finally:
        conn.close()

    if df.empty:
        return pd.DataFrame(columns=["bucket_date", "report_no", "count"])
    return df


def get_distinct_broker_codes(
    filters: ReportFilters | None = None,
    *,
    db_path: str | Path | None = None,
) -> list[str]:
    """Distinct broker/agent codes for dashboard filter options."""
    f = _default_filters(filters)
    conn = connect_reports_readonly(db_path)
    if conn is None:
        return []

    where_sql, params = _where_clause(f)
    sql = f"""
        SELECT DISTINCT {_BROKER_CODE_LABEL} AS broker_code
        FROM reports
        {where_sql}
        ORDER BY broker_code ASC
    """
    try:
        rows = conn.execute(sql, params).fetchall()
    finally:
        conn.close()

    return [str(row["broker_code"]) for row in rows]


def get_broker_codes_for_messages(
    message_ids: list[str],
    *,
    db_path: str | Path | None = None,
) -> dict[str, str]:
    """Map Gmail message_id to broker code label (Unknown when not extracted)."""
    ids = [str(mid).strip() for mid in message_ids if str(mid).strip() and str(mid).strip() != "—"]
    if not ids:
        return {}

    conn = connect_reports_readonly(db_path)
    if conn is None:
        return {}

    placeholders = ", ".join("?" * len(ids))
    sql = f"""
        SELECT message_id, {_BROKER_CODE_LABEL} AS broker_code
        FROM reports
        WHERE deleted = 0
          AND message_id IN ({placeholders})
    """
    try:
        rows = conn.execute(sql, ids).fetchall()
    finally:
        conn.close()

    return {str(row["message_id"]): str(row["broker_code"]) for row in rows}


def get_distinct_distributor_emails(
    filters: ReportFilters | None = None,
    *,
    db_path: str | Path | None = None,
) -> list[str]:
    """Backward-compatible alias for get_distinct_broker_codes()."""
    return get_distinct_broker_codes(filters, db_path=db_path)


def get_distinct_to_emails(
    filters: ReportFilters | None = None,
    *,
    db_path: str | Path | None = None,
) -> list[str]:
    """Backward-compatible alias for get_distinct_broker_codes()."""
    return get_distinct_broker_codes(filters, db_path=db_path)


def get_report_distributor_counts(
    filters: ReportFilters | None = None,
    *,
    db_path: str | Path | None = None,
) -> pd.DataFrame:
    """Report counts by broker code and report_no (stacked bar chart)."""
    f = _default_filters(filters)
    conn = connect_reports_readonly(db_path)
    if conn is None:
        return pd.DataFrame(columns=["broker_code", "report_no", "count"])

    where_sql, params = _where_clause(f)
    label_expr = (
        "CASE WHEN report_no IS NULL OR TRIM(report_no) = '' "
        "THEN 'Unknown' ELSE TRIM(report_no) END"
    )
    sql = f"""
        SELECT
            {_BROKER_CODE_LABEL} AS broker_code,
            {label_expr} AS report_no,
            COUNT(*) AS count
        FROM reports
        {where_sql}
        GROUP BY {_BROKER_CODE_LABEL}, {label_expr}
        ORDER BY count DESC, broker_code ASC, report_no ASC
    """
    try:
        df = pd.read_sql_query(sql, conn, params=params)
    finally:
        conn.close()

    if df.empty:
        return pd.DataFrame(columns=["broker_code", "report_no", "count"])
    return df


def query_local_email_preview_rows(
    filters: ReportFilters | None = None,
    *,
    db_path: str | Path | None = None,
) -> pd.DataFrame:
    """Raw local report rows for the Email Preview tab (reports table)."""
    f = _default_filters(filters)
    from services.mailback.storage.report_database import ensure_reports_schema

    preview_columns = _local_email_preview_columns()
    ensure_reports_schema(db_path)
    conn = connect_reports_readonly(db_path)
    if conn is None:
        return pd.DataFrame(columns=preview_columns)

    where_sql, params = _where_clause(f)
    registrar_expr = (
        f"CASE WHEN {_KFINTECH_ORIGIN_SQL} THEN '{FILE_ORIGIN_KFINTECH}' "
        f"ELSE '{FILE_ORIGIN_CAMS}' END"
    )
    sql = f"""
        SELECT
            message_id,
            mail_received_at AS received_at,
            subject,
            {registrar_expr} AS registrar,
            download_status,
            gmail_message_id,
            gmail_thread_id,
            rfc822_message_id,
            gmail_sender,
            gmail_to,
            snippet,
            report_no,
            distributor_email,
            distributor_email AS broker_name,
            report_title,
            from_date,
            to_date,
            funds,
            file_type,
            report_request_no,
            dispatch_date_time,
            request_status,
            file_size,
            download_url,
            NULLIF(TRIM(zip_path), '') AS zip_path,
            NULLIF(TRIM(extracted_path), '') AS extracted_path,
            NULLIF(TRIM(download_error), '') AS download_error
        FROM reports
        {where_sql}
        ORDER BY mail_received_at DESC, message_id ASC
    """
    try:
        df = pd.read_sql_query(sql, conn, params=params)
    finally:
        conn.close()

    if df.empty:
        return pd.DataFrame(columns=preview_columns)
    return df


def _local_email_preview_columns() -> list[str]:
    return [
        "message_id",
        "received_at",
        "subject",
        "registrar",
        "download_status",
        "gmail_message_id",
        "gmail_thread_id",
        "rfc822_message_id",
        "gmail_sender",
        "gmail_to",
        "snippet",
        "report_no",
        "distributor_email",
        "broker_name",
        "report_title",
        "from_date",
        "to_date",
        "funds",
        "file_type",
        "report_request_no",
        "dispatch_date_time",
        "request_status",
        "file_size",
        "download_url",
        "zip_path",
        "extracted_path",
        "download_error",
    ]


def _report_metadata_columns() -> list[str]:
    return [
        "message_id",
        "report_no",
        "distributor_email",
        "gmail_to",
        "broker_name",
        "report_title",
        "from_date",
        "to_date",
        "funds",
        "file_type",
        "report_request_no",
        "dispatch_date_time",
        "request_status",
        "file_size",
        "download_url",
        "download_error",
        "download_status",
    ]


def query_report_metadata_for_messages(
    message_ids: list[str],
    *,
    db_path: str | Path | None = None,
) -> pd.DataFrame:
    """Report metadata rows from reports.db for Email Preview enrichment."""
    columns = _report_metadata_columns()
    ids = [str(mid).strip() for mid in message_ids if str(mid).strip() and str(mid).strip() != "—"]
    if not ids:
        return pd.DataFrame(columns=columns)

    from services.mailback.storage.report_database import ensure_reports_schema

    ensure_reports_schema(db_path)
    conn = connect_reports_readonly(db_path)
    if conn is None:
        return pd.DataFrame(columns=columns)

    placeholders = ", ".join("?" * len(ids))
    sql = f"""
        SELECT
            message_id,
            report_no,
            distributor_email,
            distributor_email AS broker_name,
            gmail_to,
            report_title,
            from_date,
            to_date,
            funds,
            file_type,
            report_request_no,
            dispatch_date_time,
            request_status,
            file_size,
            download_url,
            NULLIF(TRIM(download_error), '') AS download_error,
            download_status
        FROM reports
        WHERE deleted = 0
          AND message_id IN ({placeholders})
    """
    try:
        df = pd.read_sql_query(sql, conn, params=ids)
    finally:
        conn.close()

    if df.empty:
        return pd.DataFrame(columns=columns)
    return df


def query_local_message_files(
    filters: ReportFilters | None = None,
    *,
    db_path: str | Path | None = None,
) -> pd.DataFrame:
    """Local message rows joined to snapshot files via v_local_email_files."""
    f = _default_filters(filters)
    from services.mailback.storage.report_database import ensure_reports_schema

    ensure_reports_schema(db_path)
    conn = connect_reports_readonly(db_path)
    if conn is None:
        return pd.DataFrame(
            columns=[
                "message_id",
                "subject",
                "mail_received_at",
                "distributor_email",
                "gmail_sender",
                "file_origin",
                "download_status",
                "filename",
                "file_local_path",
                "file_extracted_path",
                "file_download_status",
            ]
        )

    where_clauses: list[str] = []
    params: list[Any] = []

    if not f.include_deleted:
        where_clauses.append("deleted = 0")

    if f.exclude_no_content:
        where_clauses.append("download_status != ?")
        params.append(dl_status.NO_CONTENT)

    if f.download_status is not None:
        where_clauses.append("download_status = ?")
        params.append(f.download_status)

    if f.report_no is not None:
        where_clauses.append("report_no = ?")
        params.append(f.report_no)

    if f.registrar == FILE_ORIGIN_CAMS:
        where_clauses.append(_CAMS_ORIGIN_SQL)
    elif f.registrar == FILE_ORIGIN_KFINTECH:
        where_clauses.append(_KFINTECH_ORIGIN_SQL)

    broker_filter = f.broker_codes or f.to_emails
    if broker_filter:
        placeholders = ", ".join("?" * len(broker_filter))
        where_clauses.append(f"{_BROKER_CODE_LABEL} IN ({placeholders})")
        params.extend(broker_filter)

    where_sql = f"WHERE {' AND '.join(where_clauses)}" if where_clauses else ""

    sql = f"""
        SELECT
            message_id,
            subject,
            mail_received_at,
            distributor_email,
            gmail_sender,
            file_origin,
            download_status,
            filename,
            file_local_path,
            file_extracted_path,
            file_download_status
        FROM v_local_email_files
        {where_sql}
        ORDER BY mail_received_at DESC, message_id ASC, filename ASC
    """
    try:
        df = pd.read_sql_query(sql, conn, params=params)
    finally:
        conn.close()

    if df.empty:
        return pd.DataFrame(
            columns=[
                "message_id",
                "subject",
                "mail_received_at",
                "distributor_email",
                "gmail_sender",
                "file_origin",
                "download_status",
                "filename",
                "file_local_path",
                "file_extracted_path",
                "file_download_status",
            ]
        )
    return df


def get_historical_run_metrics(
    filters: ReportFilters | None = None,
    *,
    db_path: str | Path | None = None,
) -> pd.DataFrame:
    """SQLite ingestion timeline by created_at date and download_status (not Lambda manifests)."""
    f = _default_filters(filters)
    conn = connect_reports_readonly(db_path)
    if conn is None:
        return pd.DataFrame(columns=["bucket_date", "download_status", "count"])

    where_sql, params = _where_clause(f)
    sql = f"""
        SELECT
            DATE(created_at) AS bucket_date,
            download_status,
            COUNT(*) AS count
        FROM reports
        {where_sql}
        GROUP BY DATE(created_at), download_status
        ORDER BY bucket_date ASC, download_status ASC
    """
    try:
        df = pd.read_sql_query(sql, conn, params=params)
    finally:
        conn.close()

    if df.empty:
        return pd.DataFrame(columns=["bucket_date", "download_status", "count"])
    return df
