"""Mailback dashboard SQL queries."""

from services.mailback.queries.dashboard_queries import (
    ReportFilters,
    catalog_filters,
    connect_reports_readonly,
    get_failed_reports,
    get_historical_run_metrics,
    get_recent_reports,
    get_registrar_counts,
    get_report_kpis,
    get_report_mail_received_frequency,
    get_report_no_counts,
    query_local_email_preview_rows,
    query_local_message_files,
    get_report_status_counts,
)

__all__ = [
    "ReportFilters",
    "catalog_filters",
    "connect_reports_readonly",
    "get_failed_reports",
    "get_historical_run_metrics",
    "get_recent_reports",
    "get_registrar_counts",
    "get_report_kpis",
    "get_report_mail_received_frequency",
    "get_report_no_counts",
    "query_local_email_preview_rows",
    "query_local_message_files",
    "get_report_status_counts",
]
