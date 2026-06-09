"""Mailback dashboard and pipeline use cases (Streamlit-free)."""

from services.mailback.use_cases.get_email_preview_rows import (
    NEEDS_VERIFICATION_TAB,
    PREVIEW_DISPLAY_COLUMNS,
    apply_registrar_to_preview,
    enrich_preview_rows_from_db,
    filter_lambda_preview_by_tab,
    filter_local_preview_by_tab,
    get_lambda_email_preview_rows,
    get_local_email_preview_rows,
)
from services.mailback.use_cases.get_gmail_message_inspector import (
    fetch_live_gmail_inspector,
    fetch_matching_gmail_messages,
)
from services.mailback.use_cases.get_lambda_run_history import (
    apply_registrar_filter,
    compute_lambda_run_kpis,
    filter_to_run,
    get_runs_cache_key,
    load_lambda_runs_data,
)
from services.mailback.queries.dashboard_queries import (
    ReportFilters,
    get_failed_reports,
    get_historical_run_metrics,
    get_recent_reports,
    get_registrar_counts,
    get_report_kpis,
    get_report_no_counts,
    get_report_status_counts,
)
from services.mailback.use_cases.get_reports_overview import (
    load_reports_dataframe,
    report_no_counts_filtered,
    reports_for_origin,
    reports_with_data,
)
from services.mailback.use_cases.run_local_sync import run_local_mailback_sync

__all__ = [
    "NEEDS_VERIFICATION_TAB",
    "PREVIEW_DISPLAY_COLUMNS",
    "ReportFilters",
    "apply_registrar_filter",
    "apply_registrar_to_preview",
    "compute_lambda_run_kpis",
    "enrich_preview_rows_from_db",
    "fetch_live_gmail_inspector",
    "fetch_matching_gmail_messages",
    "filter_lambda_preview_by_tab",
    "filter_local_preview_by_tab",
    "filter_to_run",
    "get_failed_reports",
    "get_historical_run_metrics",
    "get_lambda_email_preview_rows",
    "get_local_email_preview_rows",
    "get_recent_reports",
    "get_registrar_counts",
    "get_report_kpis",
    "get_report_no_counts",
    "get_report_status_counts",
    "get_runs_cache_key",
    "load_lambda_runs_data",
    "load_reports_dataframe",
    "report_no_counts_filtered",
    "reports_for_origin",
    "reports_with_data",
    "run_local_mailback_sync",
]
