"""Dashboard-specific Streamlit components."""

from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

from apps.streamlit.shared.components import render_kpi_row, render_plotly, render_section_header
from apps.streamlit.warehouse_ingestion_dashboard.coverage import (
    GAP_STATUS_AVAILABLE,
    GAP_STATUS_NO_CATALOG,
    CoverageGap,
    CoverageSegment,
)
from apps.streamlit.warehouse_ingestion_dashboard.queries import (
    BrokerCoverageAnalysis,
    RunHistoryMetrics,
    RunProgress,
    RunRow,
)


def _parse_dt(value: str | None) -> datetime | None:
    if not value:
        return None
    try:
        return datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None


def format_run_option(run: RunRow, kind_label: str) -> str:
    started = run.started_at.replace("T", " ").split("+")[0]
    return f"{started} · {kind_label} · {run.status} · {run.run_id}"


def format_run_timestamp(value: str | None) -> str:
    if not value:
        return "—"
    return value.replace("T", " ").split("+")[0]


def format_run_duration(run: RunRow) -> str:
    if run.status == "running":
        return "In progress"
    started = _parse_dt(run.started_at)
    finished = _parse_dt(run.finished_at)
    if started and finished:
        return str(finished - started)
    return "—"


def gap_severity(days: int) -> str:
    if days >= 180:
        return "Critical"
    if days >= 31:
        return "Large"
    if days >= 8:
        return "Medium"
    if days >= 1:
        return "Small"
    return "Small"


def format_catalog_status_label(gap_status: str) -> str:
    if gap_status == GAP_STATUS_NO_CATALOG:
        return "Missing in catalog"
    return "Available in catalog"


def filter_coverage_gaps(
    gaps: list[CoverageGap] | tuple[CoverageGap, ...],
    *,
    severity_filter: str,
    catalog_status_filter: str,
) -> list[CoverageGap]:
    filtered = list(gaps)
    if severity_filter != "All":
        filtered = [gap for gap in filtered if gap_severity(gap.days) == severity_filter]
    if catalog_status_filter == "Missing in catalog":
        filtered = [gap for gap in filtered if gap.status == GAP_STATUS_NO_CATALOG]
    elif catalog_status_filter == "Available in catalog":
        filtered = [gap for gap in filtered if gap.status == GAP_STATUS_AVAILABLE]
    return filtered


def render_broker_coverage_summary(
    txn_analysis: BrokerCoverageAnalysis,
    aum_analysis: BrokerCoverageAnalysis,
) -> None:
    with st.container(border=True):
        st.subheader("Broker summary")
        st.caption("Compare Transactions and AUM coverage before drilling into a tab.")
        render_kpi_row(
            [
                ("Transaction coverage %", f"{txn_analysis.coverage_pct:.1f}%"),
                ("Transaction gap count", str(len(txn_analysis.gaps))),
                ("Transaction un-ingested files", str(txn_analysis.uningested_catalog_count)),
            ],
            max_columns=3,
        )
        render_kpi_row(
            [
                ("AUM coverage %", f"{aum_analysis.coverage_pct:.1f}%"),
                ("AUM gap count", str(len(aum_analysis.gaps))),
                ("AUM un-ingested files", str(aum_analysis.uningested_catalog_count)),
            ],
            max_columns=3,
        )


def render_coverage_gaps_table(
    gaps: tuple[CoverageGap, ...] | list[CoverageGap],
    *,
    key_prefix: str,
) -> None:
    if not gaps:
        st.success("No gaps — ingested coverage spans the full window for this broker.")
        return

    severity_col, status_col = st.columns(2)
    with severity_col:
        severity_filter = st.selectbox(
            "Severity",
            ["All", "Small", "Medium", "Large", "Critical"],
            key=f"{key_prefix}_severity_filter",
        )
    with status_col:
        catalog_status_filter = st.selectbox(
            "Catalog Status",
            ["All", "Missing in catalog", "Available in catalog"],
            key=f"{key_prefix}_catalog_status_filter",
        )

    filtered_gaps = filter_coverage_gaps(
        gaps,
        severity_filter=severity_filter,
        catalog_status_filter=catalog_status_filter,
    )

    st.caption("Gaps are sorted by date. Severity is based on gap length in days only.")
    if not filtered_gaps:
        st.info("No gaps match the current filters.")
        return

    gap_rows = [
        {
            "From": gap.start.strftime("%Y-%m-%d"),
            "To": gap.end.strftime("%Y-%m-%d"),
            "Days": gap.days,
            "Severity": gap_severity(gap.days),
            "Catalog Status": format_catalog_status_label(gap.status),
        }
        for gap in filtered_gaps
    ]
    st.dataframe(gap_rows, use_container_width=True, hide_index=True)


def render_uningested_files_table(files: list) -> None:
    render_section_header("Un-ingested files")
    if not files:
        st.info("All catalog files for this broker and report family are ingested.")
        return

    sorted_files = sorted(
        files,
        key=lambda row: row.mail_received_at or "",
        reverse=True,
    )
    rows = []
    for row in sorted_files:
        local_path = row.local_path or ""
        short_file = row.filename or Path(local_path).name or "—"
        rows.append(
            {
                "Report": row.report_no,
                "From": row.from_date,
                "To": row.to_date,
                "File": short_file,
                "Mail Received": row.mail_received_at,
                "Message ID": row.message_id,
                "Local Path": local_path or "—",
            }
        )

    st.dataframe(
        rows,
        use_container_width=True,
        hide_index=True,
        column_config={
            "Report": st.column_config.TextColumn("Report", width="small"),
            "From": st.column_config.TextColumn("From", width="small"),
            "To": st.column_config.TextColumn("To", width="small"),
            "File": st.column_config.TextColumn("File", width="medium"),
            "Mail Received": st.column_config.TextColumn("Mail Received", width="medium"),
            "Message ID": st.column_config.TextColumn("Message ID", width="medium"),
            "Local Path": st.column_config.TextColumn("Local Path", width="large"),
        },
    )


def _compact_list_label(values: list[str], *, empty_label: str, max_shown: int = 2) -> str:
    if not values:
        return empty_label
    if len(values) <= max_shown:
        return ", ".join(values)
    shown = ", ".join(values[:max_shown])
    return f"{shown} (+{len(values) - max_shown} more)"


def _history_row_style(row: pd.Series) -> list[str]:
    status = str(row.get("Status", ""))
    if status == "failed":
        return ["background-color: #fef2f2"] * len(row)
    if status == "running":
        return ["background-color: #eff6ff"] * len(row)
    return [""] * len(row)


def _history_count_style(val: object) -> str:
    if isinstance(val, (int, float)) and val > 0:
        return "background-color: #fff7ed; color: #c2410c; font-weight: 600"
    return ""


def _history_error_style(val: object) -> str:
    if isinstance(val, (int, float)) and val > 0:
        return "background-color: #fef2f2; color: #b91c1c; font-weight: 600"
    return ""


_LEVEL_SORT_ORDER = {"ERROR": 0, "WARN": 1, "INFO": 2}


def build_file_event_lookup(events: list) -> dict[str, str]:
    lookup: dict[str, str] = {}
    for row in events:
        if row["level"] not in {"WARN", "ERROR"}:
            continue
        ctx = json.loads(row["context_json"]) if row["context_json"] else {}
        message_id = ctx.get("message_id")
        if message_id and message_id not in lookup:
            lookup[str(message_id)] = row["message"]
    return lookup


def filter_history_runs(
    runs: list[RunRow],
    kind_labels: dict[str, str],
    metrics: dict[str, RunHistoryMetrics],
    *,
    status_filter: str,
    date_range: str,
    issues_filter: str,
    search: str,
) -> list[RunRow]:
    now = datetime.now(timezone.utc)
    search_text = search.strip().casefold()
    filtered: list[RunRow] = []

    for run in runs:
        run_metrics = metrics.get(run.run_id)
        if run_metrics is None:
            continue

        if status_filter != "All" and run.status != status_filter.lower():
            continue

        started = _parse_dt(run.started_at)
        if started is not None:
            if started.tzinfo is None:
                started = started.replace(tzinfo=timezone.utc)
            if date_range == "Last 7 days" and started < now - timedelta(days=7):
                continue
            if date_range == "Last 30 days" and started < now - timedelta(days=30):
                continue

        if issues_filter == "Errors only":
            if run_metrics.errors <= 0 and run.status != "failed":
                continue
        elif issues_filter == "Warnings only":
            if run_metrics.warnings <= 0:
                continue
        elif issues_filter == "Conflicts only":
            if run_metrics.conflicts <= 0:
                continue

        if search_text:
            haystack = " ".join(
                [
                    run.run_id,
                    run.status,
                    run.trigger_mode,
                    kind_labels.get(run.run_id, ""),
                ]
            ).casefold()
            if search_text not in haystack:
                continue

        filtered.append(run)

    return filtered


def _derive_file_status(errors: int, rows_inserted: int, rows_updated: int, rows_skipped: int) -> str:
    if errors > 0:
        return "Error"
    has_loaded = rows_inserted + rows_updated > 0
    has_skipped = rows_skipped > 0
    if has_loaded and has_skipped:
        return "Loaded with skips"
    if has_skipped:
        return "Skipped only"
    if has_loaded:
        return "Loaded"
    return "No rows"


def _file_sort_key(row: dict) -> tuple[int, str]:
    status_order = {
        "Error": 0,
        "Skipped only": 1,
        "Loaded with skips": 2,
        "Loaded": 3,
        "No rows": 4,
    }
    return (status_order.get(row["status"], 9), row["file"])


def _date_range_label(from_date: str | None, to_date: str | None) -> str:
    from_label = from_date or "—"
    to_label = to_date or "—"
    return f"{from_label} → {to_label}"


def _format_overlap_warning_line(created_at: str, message: str, ctx: dict) -> str | None:
    if not message.startswith("Skipped overlapping"):
        return None

    report_no = message.removeprefix("Skipped overlapping").strip()
    skipped_range = _date_range_label(ctx.get("from_date"), ctx.get("to_date"))
    overlapping_id = ctx.get("overlapping_message_id")
    overlapping_from = ctx.get("overlapping_from_date")
    overlapping_to = ctx.get("overlapping_to_date")

    if overlapping_id and overlapping_from is not None and overlapping_to is not None:
        overlapping_range = _date_range_label(overlapping_from, overlapping_to)
        return (
            f"{created_at} Skipped overlapping {report_no} {skipped_range} · "
            f"Because of {overlapping_id} — {overlapping_range} already ingested."
        )

    return (
        f"{created_at} Skipped overlapping {report_no} {skipped_range} · "
        "overlap skip (no ingested-file reference recorded)"
    )


def _format_warning_display_line(row) -> str:
    ctx = json.loads(row["context_json"]) if row["context_json"] else {}
    overlap_line = _format_overlap_warning_line(row["created_at"], row["message"], ctx)
    if overlap_line:
        return overlap_line
    return f"`{row['created_at']}` {row['message']}"


def render_run_issue_summary(
    run: RunRow,
    *,
    event_stats: dict[str, int],
    conflicts: int,
    events: list | None = None,
) -> None:
    warn_count = int(event_stats.get("WARN", 0))
    error_count = int(event_stats.get("ERROR", 0))
    conflict_count = int(conflicts)

    render_section_header("Issue summary")
    st.caption("Errors and warnings listed here before the full event log below.")

    if run.status == "running":
        st.info("This run is still in progress. Metrics and events may change.")
        return

    error_events = [row for row in (events or []) if row["level"] == "ERROR"]
    warn_events = [row for row in (events or []) if row["level"] == "WARN"]

    if run.status == "failed":
        st.error("Run finished with failed status.")

    if conflict_count > 0:
        st.warning(f"{conflict_count} investor field conflict(s) recorded at run level.")

    if error_events or error_count > 0:
        st.markdown("**Errors**")
        if error_events:
            preview = error_events[:10]
            for row in preview:
                ctx = json.loads(row["context_json"]) if row["context_json"] else {}
                reason = ctx.get("reason")
                detail = f" — {reason}" if reason else ""
                st.error(f"`{row['created_at']}` {row['message']}{detail}")
            if len(error_events) > 10:
                with st.expander(f"Show all {len(error_events)} errors"):
                    for row in error_events[10:]:
                        st.write(f"`{row['created_at']}` {row['message']}")
        elif error_count > 0:
            st.error(f"{error_count} ERROR event(s) recorded.")

    if warn_events or warn_count > 0:
        st.markdown("**Warnings**")
        if warn_events:
            preview = warn_events[:10]
            for row in preview:
                st.warning(_format_warning_display_line(row))
            if len(warn_events) > 10:
                with st.expander(f"Show all {len(warn_events)} warnings"):
                    for row in warn_events[10:]:
                        st.write(_format_warning_display_line(row))
        elif warn_count > 0:
            st.warning(f"{warn_count} WARN event(s) recorded.")

    if (
        run.status == "success"
        and error_count == 0
        and warn_count == 0
        and conflict_count == 0
    ):
        st.success("No warnings, errors, or conflicts detected for this run.")


def render_run_config_summary(
    *,
    run_mode: str,
    single_stage: int,
    multi_stages: list[int],
    filter_brokers: list[str],
    filter_reports: list[str],
    filtered_files: list,
    selected_message_ids: list[str],
    strict: bool,
) -> None:
    st.subheader("Run Config")
    st.caption(
        "Confirm the resolved scope below. Checked files take priority over broker/report filters."
    )

    if run_mode == "Single stage":
        mode_label = f"Single stage ({single_stage})"
    elif run_mode == "Multiple stages":
        stages = ", ".join(str(stage) for stage in sorted(multi_stages)) if multi_stages else "—"
        mode_label = f"Multiple stages ({stages})"
    else:
        mode_label = run_mode

    brokers_label = _compact_list_label(filter_brokers, empty_label="All brokers")
    reports_label = _compact_list_label(
        filter_reports,
        empty_label="All warehouse report types",
    )
    not_ingested = sum(1 for file_row in filtered_files if not file_row.ingested)

    render_kpi_row(
        [
            ("Run mode", mode_label),
            ("Brokers", brokers_label),
            ("Report types", reports_label),
            ("Matching files", str(len(filtered_files))),
        ],
        max_columns=4,
    )
    render_kpi_row(
        [
            ("Not ingested", str(not_ingested)),
            ("Selected files", str(len(selected_message_ids))),
            ("Strict FK", "On" if strict else "Off"),
        ],
        max_columns=3,
    )


def render_run_history_table(
    runs: list[RunRow],
    kind_labels: dict[str, str],
    metrics: dict[str, RunHistoryMetrics],
    *,
    limit: int = 100,
) -> None:
    if not runs:
        st.info("No runs match the current filters.")
        return

    rows = []
    for run in runs[:limit]:
        run_metrics = metrics.get(run.run_id)
        if run_metrics is None:
            continue
        files = run_metrics.files
        if files == 0:
            summary_files = run.summary.get("files_processed")
            if summary_files is not None:
                files = int(summary_files)
        rows.append(
            {
                "Started At": format_run_timestamp(run.started_at),
                "Status": run.status,
                "Mode": kind_labels.get(run.run_id, "Unknown"),
                "Duration": format_run_duration(run),
                "Files": files,
                "Rows Inserted": run_metrics.rows_inserted,
                "Rows Updated": run_metrics.rows_updated,
                "Conflicts": run_metrics.conflicts,
                "Warnings": run_metrics.warnings,
                "Errors": run_metrics.errors,
                "Run ID": run.run_id,
            }
        )

    df = pd.DataFrame(rows)
    styled = (
        df.style.apply(_history_row_style, axis=1)
        .map(_history_count_style, subset=["Warnings"])
        .map(_history_error_style, subset=["Errors"])
    )
    st.caption(
        f"Showing {len(rows)} run(s). Failed runs are highlighted; non-zero warnings/errors are emphasized."
    )
    st.dataframe(styled, use_container_width=True, hide_index=True)


def render_selected_run_header(run: RunRow, kind_label: str, metrics: RunHistoryMetrics) -> None:
    duration = format_run_duration(run)
    started = format_run_timestamp(run.started_at)
    finished = format_run_timestamp(run.finished_at) if run.finished_at else "—"
    status_label = run.status.capitalize()
    headline = (
        f"Run {run.status} · {started} · Duration {duration} · "
        f"{kind_label} via {run.trigger_mode}"
    )

    if run.status == "failed":
        st.error(headline)
    elif run.status == "running":
        st.info(headline)
    elif metrics.warnings > 0 or metrics.errors > 0:
        st.warning(headline)
    else:
        st.success(headline)

    st.caption(f"Run ID `{run.run_id}` · Started {started} · Finished {finished}")


def render_selected_run_summary_cards(metrics: RunHistoryMetrics, event_stats: dict[str, int]) -> None:
    render_kpi_row(
        [
            ("Files processed", str(metrics.files)),
            ("Rows inserted", str(metrics.rows_inserted)),
            ("Rows updated", str(metrics.rows_updated)),
            ("Rows skipped", str(metrics.rows_skipped)),
        ],
        max_columns=4,
    )
    render_kpi_row(
        [
            ("Warnings", str(event_stats.get("WARN", metrics.warnings))),
            ("Errors", str(event_stats.get("ERROR", metrics.errors))),
            ("Conflicts", str(metrics.conflicts)),
        ],
        max_columns=3,
    )


def render_run_files_table(files: list, events: list) -> None:
    if not files:
        st.info("No per-file records for this run.")
        return

    event_lookup = build_file_event_lookup(events)
    rows = []
    for row in files:
        local_path = row["local_path"] or ""
        filename = Path(local_path).name if local_path else "—"
        errors = int(row["errors"] or 0)
        rows_inserted = int(row["rows_inserted"] or 0)
        rows_updated = int(row["rows_updated"] or 0)
        rows_skipped = int(row["rows_skipped"] or 0)
        status = _derive_file_status(errors, rows_inserted, rows_updated, rows_skipped)
        message_id = row["message_id"]
        error_message = event_lookup.get(message_id, "—")
        if error_message == "—" and errors > 0:
            error_message = f"{errors} row error(s)"

        rows.append(
            {
                "file": filename,
                "path": local_path or "—",
                "broker_code": row["broker_code"] or "—",
                "report_no": row["report_no"],
                "status": status,
                "rows_inserted": rows_inserted,
                "rows_updated": rows_updated,
                "rows_skipped": rows_skipped,
                "error_message": error_message,
            }
        )

    rows.sort(key=_file_sort_key)
    st.caption(
        "Status: Error · Loaded with skips · Skipped only · Loaded · No rows "
        "(problematic files sorted first)."
    )
    st.dataframe(
        rows,
        use_container_width=True,
        hide_index=True,
        column_config={
            "file": st.column_config.TextColumn("File", width="medium"),
            "path": st.column_config.TextColumn("Path", width="large"),
            "broker_code": st.column_config.TextColumn("Broker", width="small"),
            "report_no": st.column_config.TextColumn("Report", width="small"),
            "status": st.column_config.TextColumn("Status", width="small"),
            "rows_inserted": st.column_config.NumberColumn("Rows inserted", width="small"),
            "rows_updated": st.column_config.NumberColumn("Rows updated", width="small"),
            "rows_skipped": st.column_config.NumberColumn("Rows skipped", width="small"),
            "error_message": st.column_config.TextColumn("Error message", width="large"),
        },
    )


def render_run_kind_badge(kind_label: str, trigger_mode: str) -> None:
    st.markdown(
        f"""
        <span style="background:#e0e7ff;color:#3730a3;padding:0.25rem 0.6rem;border-radius:6px;
        font-weight:600;font-size:0.85rem;">{kind_label}</span>
        <span style="color:#64748b;font-size:0.85rem;margin-left:0.5rem;">via {trigger_mode}</span>
        """,
        unsafe_allow_html=True,
    )


def _events_to_dataframe(events: list) -> pd.DataFrame:
    rows = []
    for row in events:
        ctx = json.loads(row["context_json"]) if row["context_json"] else {}
        overlap_detail = _format_overlap_warning_line(row["created_at"], row["message"], ctx) or ""
        rows.append(
            {
                "time": row["created_at"],
                "level": row["level"],
                "overlap_detail": overlap_detail,
                "message": row["message"],
                "reason": ctx.get("reason"),
                "message_id": ctx.get("message_id"),
                "broker_code": ctx.get("broker_code"),
                "from_date": ctx.get("from_date"),
                "to_date": ctx.get("to_date"),
                "overlapping_message_id": ctx.get("overlapping_message_id"),
                "overlapping_from_date": ctx.get("overlapping_from_date"),
                "overlapping_to_date": ctx.get("overlapping_to_date"),
            }
        )
    return pd.DataFrame(rows)


def render_event_log(events: list, *, event_stats: dict[str, int] | None = None, run_id: str = "") -> None:
    if not events:
        st.info("No events recorded.")
        return

    if event_stats is None:
        stats: dict[str, int] = {"INFO": 0, "WARN": 0, "ERROR": 0}
        for row in events:
            level = row["level"]
            stats[level] = stats.get(level, 0) + 1
    else:
        stats = event_stats

    render_kpi_row(
        [
            ("INFO", str(stats.get("INFO", 0))),
            ("WARN", str(stats.get("WARN", 0))),
            ("ERROR", str(stats.get("ERROR", 0))),
        ]
    )

    df = _events_to_dataframe(events)
    filter_col, search_col = st.columns([1, 2])
    with filter_col:
        level_filter = st.selectbox(
            "Level",
            ["All", "INFO", "WARN", "ERROR"],
            key=f"event_level_filter_{run_id}",
        )
    with search_col:
        search = st.text_input("Search messages", key=f"event_search_{run_id}")

    filtered = df.copy()
    if level_filter != "All":
        filtered = filtered[filtered["level"] == level_filter]
    if search.strip():
        needle = search.strip()
        filtered = filtered[
            filtered["message"].str.contains(needle, case=False, na=False)
            | filtered["overlap_detail"].str.contains(needle, case=False, na=False)
        ]

    if level_filter == "All":
        filtered = filtered.assign(
            _level_order=filtered["level"].map(lambda value: _LEVEL_SORT_ORDER.get(value, 99))
        ).sort_values(["_level_order", "time"], kind="stable").drop(columns="_level_order")
    else:
        filtered = filtered.sort_values("time", kind="stable")

    display_cols = [
        "time",
        "level",
        "overlap_detail",
        "message",
        "reason",
        "message_id",
        "from_date",
        "to_date",
        "overlapping_message_id",
        "overlapping_from_date",
        "overlapping_to_date",
        "broker_code",
    ]
    st.dataframe(
        filtered[display_cols],
        use_container_width=True,
        hide_index=True,
        column_config={
            "time": st.column_config.TextColumn("Time", width="small"),
            "level": st.column_config.TextColumn("Level", width="small"),
            "overlap_detail": st.column_config.TextColumn("Overlap detail", width="large"),
            "message": st.column_config.TextColumn("Message", width="medium"),
            "reason": st.column_config.TextColumn("Reason", width="medium"),
            "message_id": st.column_config.TextColumn("Skipped message ID", width="medium"),
            "broker_code": st.column_config.TextColumn("Broker", width="small"),
            "from_date": st.column_config.TextColumn("Skipped from", width="small"),
            "to_date": st.column_config.TextColumn("Skipped to", width="small"),
            "overlapping_message_id": st.column_config.TextColumn("Overlapping message ID", width="medium"),
            "overlapping_from_date": st.column_config.TextColumn("Overlapping from", width="small"),
            "overlapping_to_date": st.column_config.TextColumn("Overlapping to", width="small"),
        },
    )


def render_run_progress(progress: RunProgress) -> None:
    if progress.broker_total and progress.broker_index:
        fraction = min(progress.broker_index / progress.broker_total, 1.0)
        label = f"Broker {progress.broker_index} of {progress.broker_total}"
        if progress.current_broker:
            label += f" — {progress.current_broker}"
    elif progress.file_count:
        fraction = min(progress.file_count / max(progress.file_count + 1, 1), 0.95)
        label = f"Processed {progress.file_count} file(s)"
    else:
        fraction = 0.05 if progress.status == "running" else 1.0
        label = progress.latest_message or "Starting..."

    st.progress(fraction, text=label)
    render_kpi_row(
        [
            ("Status", progress.status),
            ("Events", str(progress.event_count)),
            ("Files", str(progress.file_count)),
            ("Inserted", str(progress.rows_inserted)),
        ],
        max_columns=4,
    )
    render_kpi_row(
        [
            ("Updated", str(progress.rows_updated)),
            ("Conflicts", str(progress.conflicts)),
        ],
        max_columns=2,
    )
    if progress.latest_message:
        st.caption(f"Latest ({progress.latest_level}): {progress.latest_message}")


def _render_files_by_report_type_chart(df_files: pd.DataFrame) -> None:
    file_counts = (
        df_files.groupby("report_no")
        .size()
        .reset_index(name="files")
        .sort_values("files", ascending=True)
    )
    if file_counts.empty:
        st.info("No files to display.")
        return

    fig = px.bar(
        file_counts,
        x="files",
        y="report_no",
        orientation="h",
        title="Files by report type",
        text="files",
    )
    fig.update_traces(textposition="outside")
    render_plotly(fig)


def _render_run_summary_charts(df_files: pd.DataFrame) -> None:
    col1, col2 = st.columns(2)
    with col1:
        totals = df_files.groupby("report_no", as_index=False).agg(
            rows_inserted=("rows_inserted", "sum"),
            rows_updated=("rows_updated", "sum"),
        )
        totals_melt = totals.melt(
            id_vars="report_no",
            value_vars=["rows_inserted", "rows_updated"],
            var_name="metric",
            value_name="rows",
        )
        fig = px.bar(
            totals_melt,
            x="report_no",
            y="rows",
            color="metric",
            barmode="group",
            title="Rows by report type",
        )
        render_plotly(fig)
    with col2:
        _render_files_by_report_type_chart(df_files)

    st.markdown('<div class="chart-section-spacer"></div>', unsafe_allow_html=True)

    outcomes = {
        "inserted": int(df_files["rows_inserted"].sum()),
        "updated": int(df_files["rows_updated"].sum()),
        "skipped": int(df_files["rows_skipped"].sum()),
    }
    fig = go.Figure(
        data=[
            go.Bar(
                x=list(outcomes.keys()),
                y=list(outcomes.values()),
                marker_color=["#2563eb", "#7c3aed", "#64748b"],
            )
        ]
    )
    fig.update_layout(title="Row outcomes")
    render_plotly(fig)


def _render_run_history_charts(df_files: pd.DataFrame) -> None:
    _render_run_summary_charts(df_files)

    if "broker_code" not in df_files.columns or df_files["broker_code"].isna().all():
        return

    broker_totals = df_files.groupby("broker_code", as_index=False).agg(
        rows_inserted=("rows_inserted", "sum"),
        rows_updated=("rows_updated", "sum"),
    )
    broker_totals = broker_totals[broker_totals["broker_code"].notna()]
    if broker_totals.empty:
        return

    broker_melt = broker_totals.melt(
        id_vars="broker_code",
        value_vars=["rows_inserted", "rows_updated"],
        var_name="metric",
        value_name="rows",
    )
    fig = px.bar(
        broker_melt,
        x="broker_code",
        y="rows",
        color="metric",
        barmode="group",
        title="Rows by broker",
    )
    render_plotly(fig)


def render_run_history_detail(
    conn,
    run: RunRow,
    kind_label: str,
) -> None:
    from apps.streamlit.warehouse_ingestion_dashboard.queries import (
        fetch_run_event_stats,
        fetch_run_events,
        fetch_run_files,
        fetch_run_metrics_batch,
    )

    events = fetch_run_events(conn, run.run_id)
    event_stats = fetch_run_event_stats(conn, run.run_id)
    metrics_map = fetch_run_metrics_batch(conn, [run])
    metrics = metrics_map[run.run_id]
    files = fetch_run_files(conn, run.run_id)
    df_files = pd.DataFrame([dict(row) for row in files]) if files else pd.DataFrame()

    st.subheader("Selected Run")
    render_selected_run_header(run, kind_label, metrics)
    st.markdown('<div class="kpi-row-spacer"></div>', unsafe_allow_html=True)
    render_selected_run_summary_cards(metrics, event_stats)

    st.markdown('<div class="kpi-row-spacer"></div>', unsafe_allow_html=True)

    render_section_header("Files in this run")
    st.caption("Problematic files are sorted first. Error text comes from matching WARN/ERROR events when available.")
    render_run_files_table(files, events)

    if not df_files.empty:
        render_section_header("Charts")
        _render_run_history_charts(df_files)

    render_section_header("Event log")
    st.caption("Use level filter and search to narrow the log. With All selected, ERROR and WARN appear before INFO.")
    render_event_log(events, event_stats=event_stats, run_id=run.run_id)


def render_broker_coverage_chart(
    family_label: str,
    segments: list[CoverageSegment],
    gaps: list[CoverageGap],
) -> None:
    y_label = "Coverage"
    fig = go.Figure()

    layer_styles = {
        "ingested": {"color": "#2563eb", "dash": "solid", "label": "Ingested"},
        "catalog_only": {"color": "#d97706", "dash": "solid", "label": "Catalog only"},
    }
    legend_shown: set[str] = set()

    for segment in segments:
        style = layer_styles[segment.layer]
        start_str = segment.start.strftime("%Y-%m-%d")
        end_str = segment.end.strftime("%Y-%m-%d")
        show = style["label"] not in legend_shown
        if show:
            legend_shown.add(style["label"])
        fig.add_trace(
            go.Scatter(
                x=[segment.start, segment.end],
                y=[y_label, y_label],
                mode="lines",
                line=dict(width=8, color=style["color"], dash=style["dash"]),
                name=style["label"],
                legendgroup=style["label"],
                showlegend=show,
                hovertemplate=f"{style['label']}<br>{start_str} → {end_str}<extra></extra>",
            )
        )

    for gap in gaps:
        start_str = gap.start.strftime("%Y-%m-%d")
        end_str = gap.end.strftime("%Y-%m-%d")
        show = "Gap" not in legend_shown
        if show:
            legend_shown.add("Gap")
        fig.add_trace(
            go.Scatter(
                x=[gap.start, gap.end],
                y=[y_label, y_label],
                mode="lines",
                line=dict(width=6, color="#dc2626", dash="dash"),
                name="Gap",
                legendgroup="Gap",
                showlegend=show,
                hovertemplate=(
                    f"Gap<br>{start_str} → {end_str}<br>{gap.days} days"
                    f"<br>{gap.status_label}<extra></extra>"
                ),
            )
        )

    fig.update_yaxes(title="", categoryorder="array", categoryarray=[y_label])
    fig.update_xaxes(title="Date", type="date")
    fig.update_layout(
        title=f"{family_label} coverage (1990 – today)",
        height=220,
        legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="left", x=0),
    )
    render_plotly(fig)
