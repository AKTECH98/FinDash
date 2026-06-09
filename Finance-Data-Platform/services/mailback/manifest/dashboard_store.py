"""Load and flatten Lambda run summary JSON manifests into dashboard DataFrames."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import pandas as pd

from services.mailback.analytics.period_aggregation import aggregate_by_period_buckets
from services.mailback.analytics.period_buckets import (
    HistoricalPeriod,
    anchor_date,
    normalize_bucket_ts,
    period_bucket_label,
)
from services.mailback.aws.run_summary import EmailRunRow, FileRunRow, RunSummary, local_runs_dir
from services.mailback.config import FILE_ORIGIN_CAMS, FILE_ORIGIN_KFINTECH

LATEST_ALIAS = "latest.json"


def infer_registrar_from_email(
    *,
    reason: str,
    subject: str,
) -> str:
    r = (reason or "").lower()
    if r.startswith("kfintech"):
        return FILE_ORIGIN_KFINTECH
    if r.startswith("cams") or r == "has_downloadable":
        return FILE_ORIGIN_CAMS
    if "subscribed" in (subject or "").lower() or "ref. no" in (subject or "").lower():
        return FILE_ORIGIN_KFINTECH
    return FILE_ORIGIN_CAMS


def infer_registrar_from_s3_key(s3_key: str) -> str:
    key = (s3_key or "").upper()
    if "/KFINTECH/" in key:
        return FILE_ORIGIN_KFINTECH
    if "/CAMS/" in key:
        return FILE_ORIGIN_CAMS
    return FILE_ORIGIN_CAMS


def email_category(
    *,
    reason: str,
    eligible: bool,
    files_queued: int,
    downloaded_new: int,
    skipped_s3: int,
    failed: int,
) -> str:
    r = (reason or "").lower()
    if failed > 0:
        return "Failed"
    if r == "no_content":
        return "No Content"
    if downloaded_new > 0:
        return "Downloaded"
    if skipped_s3 > 0 and downloaded_new == 0:
        return "Already in S3"
    if r == "cams_metadata" and files_queued == 0:
        return "Metadata Only"
    if r == "kfintech_click_here":
        return "KFintech click link"
    if r == "has_downloadable":
        return "Has downloadable"
    if r == "cams_report_download":
        return "CAMS report link"
    if eligible and files_queued == 0:
        return "Eligible (no file queued)"
    if not eligible:
        return "Ineligible"
    return "Other"


def _parse_iso(ts: str) -> pd.Timestamp:
    if not ts:
        return pd.NaT
    return pd.to_datetime(ts, utc=True, errors="coerce")


def _duration_seconds(started_at: str, finished_at: str) -> float | None:
    start = _parse_iso(started_at)
    end = _parse_iso(finished_at)
    if pd.isna(start) or pd.isna(end):
        return None
    return float((end - start).total_seconds())


def _manifest_paths(directory: Path) -> list[Path]:
    if not directory.is_dir():
        return []
    return sorted(
        (p for p in directory.glob("*.json") if p.name != LATEST_ALIAS),
        key=lambda p: p.name,
    )


def folder_cache_key(directory: Path) -> str:
    if not directory.is_dir():
        return str(directory)
    mtimes = [p.stat().st_mtime for p in directory.glob("*.json") if p.is_file()]
    return f"{directory}|{max(mtimes) if mtimes else 0}"


def load_manifest_file(path: Path) -> RunSummary | None:
    from services.mailback.models.run_manifest import (
        load_run_manifest_with_raw,
        manifest_to_run_summary,
    )

    loaded = load_run_manifest_with_raw(path)
    if loaded is None:
        return None
    manifest, data = loaded
    return manifest_to_run_summary(manifest, data)


def build_runs_df(
    summaries: list[
        tuple[str, RunSummary]
        | tuple[str, RunSummary, dict[str, Any] | None]
    ],
) -> pd.DataFrame:
    rows: list[dict[str, Any]] = []
    for item in summaries:
        if len(item) == 2:
            run_file, summary = item
            raw: dict[str, Any] = {}
        else:
            run_file, summary, raw = item
            raw = raw or {}
        run_status = str(raw.get("status") or "success")
        source = str(raw.get("source") or "lambda")
        rows.append(
            {
                "run_file": run_file,
                "source": source,
                "started_at": summary.started_at,
                "finished_at": summary.finished_at,
                "run_finished_at": _parse_iso(summary.finished_at),
                "run_started_at": _parse_iso(summary.started_at),
                "duration_sec": _duration_seconds(summary.started_at, summary.finished_at),
                "search_window": summary.search_window,
                "gmail_fetched": summary.gmail_fetched,
                "emails_with_files": summary.emails_with_files,
                "files_matched": summary.files_matched,
                "downloaded_new": summary.downloaded_new,
                "skipped_s3": summary.skipped_s3,
                "failed": summary.failed,
                "uploaded_total": summary.uploaded_total,
                "uploaded_zips": summary.uploaded_zips,
                "uploaded_sidecars": summary.uploaded_sidecars,
                "run_status": run_status,
                "error_type": str(raw.get("error_type") or ""),
                "error_message": str(raw.get("error_message") or ""),
                "stage": str(raw.get("stage") or ""),
            }
        )
    if not rows:
        return pd.DataFrame()
    return pd.DataFrame(rows).sort_values("run_finished_at", na_position="last")


def build_emails_df(summaries: list[tuple[str, RunSummary]]) -> pd.DataFrame:
    rows: list[dict[str, Any]] = []
    for run_file, summary in summaries:
        run_finished_at = _parse_iso(summary.finished_at)
        for email in summary.emails:
            registrar = infer_registrar_from_email(
                reason=email.reason,
                subject=email.subject,
            )
            category = email_category(
                reason=email.reason,
                eligible=email.eligible,
                files_queued=email.files_queued,
                downloaded_new=email.downloaded_new,
                skipped_s3=email.skipped_s3,
                failed=email.failed,
            )
            rows.append(
                {
                    "run_file": run_file,
                    "run_finished_at": run_finished_at,
                    "message_id": email.message_id,
                    "gmail_message_id": email.gmail_message_id or email.message_id,
                    "subject": email.subject,
                    "mail_received_at": email.mail_received_at,
                    "sender": email.sender,
                    "to_address": email.to_address,
                    "snippet": email.snippet,
                    "gmail_thread_id": email.gmail_thread_id,
                    "rfc822_message_id": email.rfc822_message_id,
                    "eligible": email.eligible,
                    "reason": email.reason,
                    "files_queued": email.files_queued,
                    "downloaded_new": email.downloaded_new,
                    "skipped_s3": email.skipped_s3,
                    "failed": email.failed,
                    "registrar": registrar,
                    "category": category,
                }
            )
    if not rows:
        return pd.DataFrame()
    return pd.DataFrame(rows)


def build_files_df(summaries: list[tuple[str, RunSummary]]) -> pd.DataFrame:
    rows: list[dict[str, Any]] = []
    for run_file, summary in summaries:
        run_finished_at = _parse_iso(summary.finished_at)
        for file_row in summary.files:
            rows.append(
                {
                    "run_file": run_file,
                    "run_finished_at": run_finished_at,
                    "message_id": file_row.message_id,
                    "subject": file_row.subject,
                    "source_name": file_row.source_name,
                    "s3_key": file_row.s3_key,
                    "outcome": file_row.outcome,
                    "registrar": infer_registrar_from_s3_key(file_row.s3_key),
                }
            )
    if not rows:
        return pd.DataFrame()
    return pd.DataFrame(rows)


def load_runs_directory(
    directory: str | Path | None = None,
) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    from services.mailback.models.run_manifest import (
        load_run_manifest_with_raw,
        manifest_to_run_summary,
    )
    from services.mailback.manifest.sidecar_enrich import enrich_run_summary

    root = Path(directory) if directory else local_runs_dir()
    paths = _manifest_paths(root)
    summaries: list[tuple[str, RunSummary, dict[str, Any] | None]] = []
    for path in paths:
        loaded = load_run_manifest_with_raw(path)
        if loaded is None:
            continue
        manifest, data = loaded
        summary = enrich_run_summary(manifest_to_run_summary(manifest, data))
        summaries.append((path.name, summary, data))
    runs_df = build_runs_df(summaries)
    email_summaries = [(name, summary) for name, summary, _raw in summaries]
    emails_df = build_emails_df(email_summaries)
    files_df = build_files_df(email_summaries)
    return runs_df, emails_df, files_df


def format_search_window_display(search_window: str) -> str:
    """Display search window like the Run History mockup."""
    text = (search_window or "").strip()
    if not text:
        return "—"
    text = text.replace("/", "-")
    for sep in (" - ", " to ", "–", "—"):
        if sep in text:
            parts = [p.strip() for p in text.split(sep) if p.strip()]
            if len(parts) == 2:
                return f"{parts[0]} -> {parts[1]}"
    return text


def order_runs_for_history(runs_df: pd.DataFrame) -> pd.DataFrame:
    """Newest run first (by finished_at)."""
    if runs_df.empty:
        return runs_df
    return runs_df.sort_values("run_finished_at", ascending=False, na_position="last")


def order_runs_chronological(runs_df: pd.DataFrame) -> pd.DataFrame:
    """Oldest run first (by finished_at). For historical time-series charts."""
    if runs_df.empty:
        return runs_df
    return runs_df.sort_values("run_finished_at", ascending=True, na_position="last")


def _run_file_short_id(run_file: object) -> str:
    name = str(run_file or "").strip()
    if name.endswith(".json"):
        name = name[:-5]
    if "T" in name:
        return name.split("T", 1)[-1]
    return name


def run_select_label(row: pd.Series) -> str:
    """Human-readable label for the Select Run Log dropdown."""
    finished = format_manifest_datetime(row.get("finished_at"))
    if finished != "—":
        base = finished
    else:
        started = format_manifest_datetime(row.get("started_at"))
        base = started if started != "—" else str(row.get("run_file") or "—")

    short_id = _run_file_short_id(row.get("run_file"))
    source = str(row.get("source") or "").strip()
    if source and short_id:
        base = f"{base} · {source} {short_id}"
    elif short_id:
        base = f"{base} · {short_id}"

    if str(row.get("run_status") or "") == "failed":
        stage = str(row.get("stage") or "").strip()
        err = str(row.get("error_message") or "").strip()
        parts = ["Failed"]
        if stage:
            parts.append(stage)
        if err:
            short = err if len(err) <= 36 else f"{err[:33]}..."
            parts.append(short)
        return f"{base} — {' · '.join(parts)}"
    return base


def build_run_select_options(runs_df: pd.DataFrame) -> list[tuple[str, str]]:
    """(display label, run_file) pairs, newest run first."""
    ordered = order_runs_for_history(runs_df)
    return [(run_select_label(row), str(row["run_file"])) for _, row in ordered.iterrows()]


def _display_tzinfo():
    """Local timezone of the machine running Streamlit (for UI display only)."""
    return datetime.now(timezone.utc).astimezone().tzinfo


def _tz_abbrev(dt: datetime) -> str:
    name = dt.strftime("%Z").strip()
    if name:
        return name
    tzname = dt.tzname()
    if tzname:
        return tzname
    offset = dt.strftime("%z")
    if offset and len(offset) >= 5:
        return f"UTC{offset[:3]}:{offset[3:]}"
    return "local"


def format_manifest_datetime(value: object, *, include_tz: bool = True) -> str:
    """Human-readable date/time in the viewer's local timezone (manifest values are UTC)."""
    if value is None or (isinstance(value, float) and pd.isna(value)):
        return "—"
    text = str(value).strip()
    if not text:
        return "—"
    ts = pd.to_datetime(text, utc=True, errors="coerce")
    if pd.isna(ts):
        return text
    local = ts.to_pydatetime().astimezone(_display_tzinfo())
    base = local.strftime("%b %d, %Y · %H:%M:%S")
    if not include_tz:
        return base
    return f"{base} {_tz_abbrev(local)}"


def build_run_history_df(runs_df: pd.DataFrame) -> pd.DataFrame:
    """Table rows for Run History (includes hidden run_file column)."""
    ordered = order_runs_for_history(runs_df)
    rows: list[dict[str, Any]] = []
    for _, row in ordered.iterrows():
        duration = row.get("duration_sec")
        duration_display = int(round(duration)) if pd.notna(duration) else "—"
        rows.append(
            {
                "_run_file": row["run_file"],
                "File": row["run_file"],
                "Started": format_manifest_datetime(row.get("started_at")),
                "Finished": format_manifest_datetime(row.get("finished_at")),
                "Search Window": format_search_window_display(str(row.get("search_window") or "")),
                "Fetched": int(row.get("gmail_fetched") or 0),
                "New": int(row.get("downloaded_new") or 0),
                "Skipped": int(row.get("skipped_s3") or 0),
                "Failed": int(row.get("failed") or 0),
                "Duration": duration_display,
            }
        )
    return pd.DataFrame(rows)


def default_run_file(runs_df: pd.DataFrame) -> str:
    """Default selection: newest successful run with data, else newest with scans, else newest."""
    if runs_df.empty:
        return ""
    ordered = order_runs_for_history(runs_df)
    for _, row in ordered.iterrows():
        status = str(row.get("run_status") or "success")
        fetched = int(row.get("gmail_fetched") or 0)
        if status == "success" and fetched > 0:
            return str(row["run_file"])
    for _, row in ordered.iterrows():
        if int(row.get("gmail_fetched") or 0) > 0:
            return str(row["run_file"])
    return str(ordered.iloc[0]["run_file"])


def funnel_display_stages(runs_df: pd.DataFrame) -> list[tuple[str, int, str]]:
    """Four-step funnel for the Lambda dashboard (label, count, css_class)."""
    if runs_df.empty:
        return []
    return [
        ("Emails fetched", int(runs_df["gmail_fetched"].sum()), "funnel-blue"),
        ("Emails with files", int(runs_df["emails_with_files"].sum()), "funnel-purple"),
        ("Files matched", int(runs_df["files_matched"].sum()), "funnel-slate"),
        ("Downloaded to S3", int(runs_df["downloaded_new"].sum()), "funnel-green"),
    ]


def reason_counts(emails_df: pd.DataFrame) -> dict[str, int]:
    if emails_df.empty or "reason" not in emails_df.columns:
        return {}
    counts = emails_df["reason"].fillna("unknown").astype(str).value_counts()
    return {str(k): int(v) for k, v in counts.items()}


def _run_chart_label(row: pd.Series) -> str:
    run_file = str(row.get("run_file") or "")
    short_id = _run_file_short_id(run_file)
    finished = row.get("finished_at") or row.get("run_finished_at")
    if finished is not None and not (isinstance(finished, float) and pd.isna(finished)):
        label = format_manifest_datetime(finished, include_tz=False)
        if short_id:
            return f"{label} ({short_id})"
        return label
    return short_id or run_file


_HISTORICAL_STACK_COLS = ("downloaded", "skipped", "no_content", "failed")


def _no_content_by_run(emails_df: pd.DataFrame) -> dict[str, int]:
    if emails_df.empty or "run_file" not in emails_df.columns or "reason" not in emails_df.columns:
        return {}
    mask = emails_df["reason"] == "no_content"
    return emails_df.loc[mask].groupby("run_file").size().astype(int).to_dict()


def _historical_run_metric_rows(
    runs_df: pd.DataFrame,
    emails_df: pd.DataFrame,
) -> pd.DataFrame:
    if runs_df.empty:
        return pd.DataFrame(
            columns=["run_file", "run_finished_at", *_HISTORICAL_STACK_COLS],
        )

    no_content_by_run = _no_content_by_run(emails_df)
    ordered = order_runs_chronological(runs_df)
    rows: list[dict[str, Any]] = []
    for _, row in ordered.iterrows():
        run_file = str(row["run_file"])
        finished = row.get("run_finished_at")
        if finished is None or (isinstance(finished, float) and pd.isna(finished)):
            finished = _parse_iso(str(row.get("finished_at") or ""))
        rows.append(
            {
                "run_file": run_file,
                "run_finished_at": finished,
                "downloaded": int(row.get("downloaded_new") or 0),
                "skipped": int(row.get("skipped_s3") or 0),
                "no_content": int(no_content_by_run.get(run_file, 0)),
                "failed": int(row.get("failed") or 0),
            }
        )
    return pd.DataFrame(rows)


def historical_run_stacks(runs_df: pd.DataFrame, emails_df: pd.DataFrame) -> pd.DataFrame:
    """Per-manifest stacks for the Historical Runs chart."""
    metric_rows = _historical_run_metric_rows(runs_df, emails_df)
    if metric_rows.empty:
        return pd.DataFrame(columns=["label", *_HISTORICAL_STACK_COLS])

    ordered = order_runs_chronological(runs_df)
    rows: list[dict[str, Any]] = []
    for _, row in ordered.iterrows():
        run_file = str(row["run_file"])
        match = metric_rows[metric_rows["run_file"] == run_file]
        if match.empty:
            continue
        metrics = match.iloc[0]
        rows.append(
            {
                "label": _run_chart_label(row),
                "downloaded": int(metrics["downloaded"]),
                "skipped": int(metrics["skipped"]),
                "no_content": int(metrics["no_content"]),
                "failed": int(metrics["failed"]),
            }
        )
    return pd.DataFrame(rows)


def historical_run_stacks_by_period(
    runs_df: pd.DataFrame,
    emails_df: pd.DataFrame,
    period: HistoricalPeriod = "daily",
    *,
    anchor: date | None = None,
) -> pd.DataFrame:
    """Aggregate manifest outcomes into fixed rolling period buckets."""
    anchor_d = anchor_date(anchor)
    empty = pd.DataFrame(columns=["label", *_HISTORICAL_STACK_COLS])

    metric_rows = _historical_run_metric_rows(runs_df, emails_df)
    if metric_rows.empty:
        return empty

    buckets, aggregated = aggregate_by_period_buckets(
        metric_rows,
        period,
        date_column="run_finished_at",
        value_columns=list(_HISTORICAL_STACK_COLS),
        anchor=anchor_d,
    )

    rows: list[dict[str, Any]] = []
    for bucket in buckets:
        bucket_norm = normalize_bucket_ts(bucket)
        match = aggregated[aggregated["bucket"] == bucket_norm]
        if match.empty:
            metrics = {col: 0 for col in _HISTORICAL_STACK_COLS}
        else:
            metrics = {col: int(match.iloc[0][col]) for col in _HISTORICAL_STACK_COLS}
        rows.append({"label": period_bucket_label(bucket_norm, period), **metrics})
    return pd.DataFrame(rows)


CATEGORY_BADGE_CLASS: dict[str, str] = {
    "Downloaded": "b-green",
    "Already in S3": "b-amber",
    "No Content": "b-slate",
    "Metadata Only": "b-slate",
    "Failed": "b-red",
    "KFintech click link": "b-green",
    "Has downloadable": "b-amber",
    "CAMS report link": "b-amber",
    "Eligible (no file queued)": "b-slate",
    "Ineligible": "b-slate",
    "Other": "b-slate",
}


def format_run_date_time(started: str, finished: str) -> str:
    """Display line for report header from formatted local timestamps."""
    if started == "—" and finished == "—":
        return "—"
    if started == "—":
        return finished
    if finished == "—" or started == finished:
        return started
    return f"{started} – {finished}"


def _files_summary(row: pd.Series) -> str:
    parts: list[str] = []
    dn = int(row.get("downloaded_new") or 0)
    sk = int(row.get("skipped_s3") or 0)
    fq = int(row.get("files_queued") or 0)
    if dn:
        parts.append(f"{dn} downloaded")
    if sk:
        parts.append(f"{sk} skipped")
    if fq and not dn and not sk:
        parts.append(f"{fq} queued")
    return ", ".join(parts) if parts else "0"


def _s3_or_reason_for_email(
    email_row: pd.Series,
    files_df: pd.DataFrame,
) -> str:
    message_id = email_row.get("message_id")
    if not files_df.empty and message_id:
        matched = files_df[files_df["message_id"] == message_id]
        if not matched.empty and "s3_key" in matched.columns:
            key = str(matched.iloc[0]["s3_key"] or "")
            if key:
                return key if len(key) <= 72 else f"{key[:69]}..."
    reason = str(email_row.get("reason") or "")
    if reason == "no_content":
        return "Email had no usable download content"
    if reason == "cams_metadata" and int(email_row.get("files_queued") or 0) == 0:
        return "CAMS metadata detected, no file queued"
    if int(email_row.get("skipped_s3") or 0) > 0:
        return "Duplicate S3 key found"
    return reason or "—"


def build_email_review_df(
    emails_df: pd.DataFrame,
    files_df: pd.DataFrame,
) -> pd.DataFrame:
    if emails_df.empty:
        return pd.DataFrame(
            columns=[
                "Received",
                "Message ID",
                "Subject",
                "Category",
                "Files",
                "S3 / reason",
                "_category_badge",
            ]
        )

    rows: list[dict[str, Any]] = []
    for _, email in emails_df.iterrows():
        received = email.get("mail_received_at")
        received_display = format_manifest_datetime(received)
        category = str(email.get("category") or "Other")
        rows.append(
            {
                "Received": received_display,
                "Message ID": str(email.get("message_id") or "—"),
                "Subject": str(email.get("subject") or ""),
                "Category": category,
                "_category_badge": CATEGORY_BADGE_CLASS.get(category, "b-slate"),
                "Files": _files_summary(email),
                "S3 / reason": _s3_or_reason_for_email(email, files_df),
            }
        )
    return pd.DataFrame(rows)


def filter_email_review_tab(df: pd.DataFrame, tab: str) -> pd.DataFrame:
    if df.empty:
        return df
    if tab == "All emails":
        return df
    mapping = {
        "Downloaded": "Downloaded",
        "Already in S3": "Already in S3",
        "No Content": "No Content",
        "Failed": "Failed",
    }
    target = mapping.get(tab)
    if target:
        return df[df["Category"] == target]
    return df
