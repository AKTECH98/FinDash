"""Unified email preview rows for the Email Preview dashboard tab."""

from __future__ import annotations

import pandas as pd

from services.mailback.config import FILE_ORIGIN_CAMS, FILE_ORIGIN_KFINTECH, GMAIL_ACCOUNT_INDEX
from services.mailback.gmail_links import build_gmail_verify_url
from services.mailback.manifest.dashboard_store import (
    build_email_review_df,
    format_manifest_datetime,
)
from services.mailback.queries.dashboard_queries import (
    ReportFilters,
    query_local_email_preview_rows as _query_local_email_preview_rows,
    query_report_metadata_for_messages,
)
from services.mailback.storage import status as dl_status

PREVIEW_DISPLAY_COLUMNS = [
    "Received Date",
    "Subject",
    "Broker code",
    "Category",
    "Report No",
]

PREVIEW_INTERNAL_COLUMNS = [
    "Registrar",
    "Sender",
]

PREVIEW_HIDDEN_COLUMNS = [
    "_message_id",
    "_gmail_message_id",
    "_snippet",
    "_gmail_thread_id",
    "_rfc822_message_id",
    "_gmail_url",
    "_reason",
    "_files_queued",
    "_downloaded_new",
    "_skipped_s3",
    "_failed",
    "_s3_key",
    "_source_name",
    "_zip_path",
    "_extracted_path",
    "_download_error",
    "_download_status",
    "_distributor_email",
    "_broker_code",
    "_report_title",
    "_from_date",
    "_to_date",
    "_funds",
    "_file_type",
    "_report_request_no",
    "_dispatch_date_time",
    "_request_status",
    "_file_size",
    "_download_url",
    "_gmail_to",
]

PREVIEW_ALL_COLUMNS = [
    *PREVIEW_DISPLAY_COLUMNS,
    *PREVIEW_INTERNAL_COLUMNS,
    *PREVIEW_HIDDEN_COLUMNS,
]

NEEDS_VERIFICATION_TAB = "Needs verification"

NEEDS_VERIFICATION_CATEGORIES = {
    "Failed",
    "No Content",
    "Already in S3",
    "Metadata Only",
    "Eligible (no file queued)",
}

LOCAL_NEEDS_VERIFICATION_CATEGORIES = {
    "Failed",
    "No Content",
    "Pending",
}

_ALL_NEEDS_VERIFICATION_CATEGORIES = (
    NEEDS_VERIFICATION_CATEGORIES | LOCAL_NEEDS_VERIFICATION_CATEGORIES
)

PREVIEW_FAILED_DISPLAY_COLUMNS = [
    *PREVIEW_DISPLAY_COLUMNS,
    "Failure reason",
]

_LAMBDA_REASON_LABELS = {
    "no_content": "Email had no usable download content",
    "cams_metadata": "CAMS metadata detected, no file queued",
    "has_downloadable": "Has downloadable attachment",
    "kfintech_click_here": "KFintech click-here link",
    "cams_report_download": "CAMS report download link",
}

_FAILURE_REASON_TABLE_MAX_LEN = 80

LAMBDA_NO_CONTENT_METADATA_TAB = "No content / Metadata"

LAMBDA_NO_CONTENT_METADATA_CATEGORIES = frozenset({
    "No Content",
    "Metadata Only",
})

PREVIEW_CATEGORY_TABS = [
    "All emails",
    "Downloaded",
    "Already in S3",
    LAMBDA_NO_CONTENT_METADATA_TAB,
    "Failed",
]

LOCAL_CATEGORY_TABS = [
    "All emails",
    "Downloaded",
    "Failed",
]

_LOCAL_STATUS_TO_CATEGORY = {
    dl_status.DOWNLOADED: "Downloaded",
    dl_status.EXTRACTED: "Downloaded",
    dl_status.FAILED: "Failed",
    dl_status.NO_CONTENT: "No Content",
    dl_status.PENDING: "Pending",
    dl_status.DOWNLOADING: "Pending",
    dl_status.SKIPPED: "Skipped",
}


def _local_category(download_status: object) -> str:
    key = str(download_status or "").strip().lower()
    return _LOCAL_STATUS_TO_CATEGORY.get(key, key.title() if key else "Other")


def _display_metadata(value: object) -> str:
    text = str(value or "").strip()
    return text if text else "—"


def _preview_gmail_url(
    *,
    subject: str,
    sender: str = "",
    received_at: str = "",
    gmail_thread_id: str = "",
    rfc822_message_id: str = "",
) -> str:
    return build_gmail_verify_url(
        subject=subject,
        sender=sender,
        received_at=received_at,
        gmail_thread_id=gmail_thread_id,
        rfc822_message_id=rfc822_message_id,
        account_index=GMAIL_ACCOUNT_INDEX,
    )


def _file_fields_for_message(
    message_id: str,
    files_df: pd.DataFrame,
) -> tuple[str, str]:
    if files_df.empty or not message_id or message_id == "—":
        return "", ""
    matched = files_df[files_df["message_id"] == message_id]
    if matched.empty:
        return "", ""
    first = matched.iloc[0]
    return str(first.get("s3_key") or ""), str(first.get("source_name") or "")


def _broker_code_display(value: object) -> str:
    text = str(value or "").strip()
    return text if text else "Unknown"


def _normalize_mailbox_value(value: object) -> str:
    text = str(value or "").strip()
    return text if text else "Unknown"


def _metadata_hidden_fields(source: pd.Series | dict[str, object]) -> dict[str, str]:
    def _get(key: str) -> str:
        if isinstance(source, pd.Series):
            return str(source.get(key) or "")
        return str(source.get(key) or "")

    gmail_to = _normalize_mailbox_value(_get("gmail_to"))
    broker_code = _normalize_mailbox_value(
        _get("distributor_email") or _get("broker_name") or _get("broker_code")
    )
    return {
        "_broker_code": broker_code,
        "_distributor_email": broker_code,
        "_gmail_to": gmail_to,
        "_report_title": _get("report_title"),
        "_from_date": _get("from_date"),
        "_to_date": _get("to_date"),
        "_funds": _get("funds"),
        "_file_type": _get("file_type"),
        "_report_request_no": _get("report_request_no"),
        "_dispatch_date_time": _get("dispatch_date_time"),
        "_request_status": _get("request_status"),
        "_file_size": _get("file_size"),
        "_download_url": _get("download_url"),
    }


def _metadata_display_fields(source: pd.Series | dict[str, object]) -> tuple[str, str]:
    hidden = _metadata_hidden_fields(source)
    report_no = _display_metadata(
        source.get("report_no") if isinstance(source, pd.Series) else source.get("report_no")
    )
    return report_no, _broker_code_display(hidden["_broker_code"])


def enrich_preview_rows_from_db(
    preview_df: pd.DataFrame,
    *,
    db_path: str | None = None,
) -> pd.DataFrame:
    """Merge report metadata from reports.db into preview rows by message_id."""
    if preview_df.empty:
        return preview_df

    message_ids = [
        str(mid).strip()
        for mid in preview_df["_message_id"].tolist()
        if str(mid).strip() and str(mid).strip() != "—"
    ]
    meta_df = query_report_metadata_for_messages(message_ids, db_path=db_path)
    if meta_df.empty:
        return preview_df

    meta_lookup = meta_df.set_index("message_id")
    rows: list[dict[str, object]] = []
    for _, row in preview_df.iterrows():
        updated = row.to_dict()
        message_id = str(updated.get("_message_id") or "")
        if message_id in meta_lookup.index:
            meta = meta_lookup.loc[message_id]
            report_no, distributor_label = _metadata_display_fields(meta)
            updated["Report No"] = report_no
            updated["Broker code"] = distributor_label
            updated.update(_metadata_hidden_fields(meta))
            if str(meta.get("download_error") or "").strip():
                updated["_download_error"] = str(meta.get("download_error") or "")
            if str(meta.get("download_status") or "").strip():
                updated["_download_status"] = str(meta.get("download_status") or "")
        rows.append(updated)
    return pd.DataFrame(rows)


def filter_needs_verification(
    df: pd.DataFrame,
    *,
    categories: set[str],
) -> pd.DataFrame:
    if df.empty:
        return df
    return df[df["Category"].astype(str).isin(categories)]


def get_lambda_email_preview_rows(
    emails_df: pd.DataFrame,
    files_df: pd.DataFrame,
) -> pd.DataFrame:
    """Lambda manifest emails formatted for the Email Preview tab."""
    review = build_email_review_df(emails_df, files_df)
    if review.empty:
        return pd.DataFrame(columns=PREVIEW_ALL_COLUMNS)

    email_lookup = (
        emails_df.set_index("message_id")
        if not emails_df.empty and "message_id" in emails_df.columns
        else pd.DataFrame()
    )
    rows: list[dict[str, object]] = []
    for _, row in review.iterrows():
        message_id = str(row.get("Message ID") or "—")
        email_row = (
            email_lookup.loc[message_id]
            if not email_lookup.empty and message_id in email_lookup.index
            else None
        )
        subject = str(row.get("Subject") or "")
        received_at = ""
        thread_id = ""
        rfc822_id = ""
        sender = ""
        to_address = ""
        snippet = ""
        registrar = FILE_ORIGIN_CAMS
        reason = ""
        files_queued = 0
        downloaded_new = 0
        skipped_s3 = 0
        failed = 0
        gmail_message_id = ""
        if email_row is not None:
            received_at = str(email_row.get("mail_received_at") or "")
            thread_id = str(email_row.get("gmail_thread_id") or "")
            rfc822_id = str(email_row.get("rfc822_message_id") or "")
            gmail_message_id = str(
                email_row.get("gmail_message_id") or email_row.get("message_id") or ""
            )
            sender = str(email_row.get("sender") or "")
            to_address = str(email_row.get("to_address") or "")
            snippet = str(email_row.get("snippet") or "")
            registrar = str(email_row.get("registrar") or FILE_ORIGIN_CAMS)
            reason = str(email_row.get("reason") or "")
            files_queued = int(email_row.get("files_queued") or 0)
            downloaded_new = int(email_row.get("downloaded_new") or 0)
            skipped_s3 = int(email_row.get("skipped_s3") or 0)
            failed = int(email_row.get("failed") or 0)
        s3_key, source_name = _file_fields_for_message(message_id, files_df)
        to_address = _normalize_mailbox_value(to_address)
        rows.append(
            {
                "Received Date": row.get("Received", "—"),
                "Subject": subject,
                "Broker code": "Unknown",
                "Category": str(row.get("Category") or "Other"),
                "Report No": "—",
                "Registrar": registrar,
                "Sender": sender or "—",
                "_message_id": message_id,
                "_gmail_message_id": gmail_message_id or message_id,
                "_snippet": snippet,
                "_gmail_thread_id": thread_id,
                "_rfc822_message_id": rfc822_id,
                "_gmail_url": _preview_gmail_url(
                    subject=subject,
                    sender=sender,
                    received_at=received_at,
                    gmail_thread_id=thread_id,
                    rfc822_message_id=rfc822_id,
                ),
                "_reason": reason,
                "_files_queued": files_queued,
                "_downloaded_new": downloaded_new,
                "_skipped_s3": skipped_s3,
                "_failed": failed,
                "_s3_key": s3_key,
                "_source_name": source_name,
                "_zip_path": "",
                "_extracted_path": "",
                "_download_error": "",
                "_download_status": "",
                **_metadata_hidden_fields({"gmail_to": to_address, "distributor_email": ""}),
            }
        )
    return pd.DataFrame(rows)


def build_local_email_preview_rows(raw: pd.DataFrame) -> pd.DataFrame:
    """Format raw local preview query rows for the Email Preview tab."""
    if raw.empty:
        return pd.DataFrame(columns=PREVIEW_ALL_COLUMNS)

    rows: list[dict[str, object]] = []
    for _, row in raw.iterrows():
        subject = str(row.get("subject") or "")
        received_at = str(row.get("received_at") or "")
        sender = str(row.get("gmail_sender") or "").strip()
        to_address = str(row.get("gmail_to") or "").strip()
        message_id = str(row.get("message_id") or "—")
        to_address = _normalize_mailbox_value(to_address)
        report_no, distributor_label = _metadata_display_fields(row)
        rows.append(
            {
                "Received Date": format_manifest_datetime(received_at),
                "Subject": subject,
                "Broker code": distributor_label,
                "Category": _local_category(row.get("download_status")),
                "Report No": report_no,
                "Registrar": str(row.get("registrar") or FILE_ORIGIN_CAMS),
                "Sender": sender or "—",
                "_message_id": message_id,
                "_gmail_message_id": str(row.get("gmail_message_id") or message_id),
                "_snippet": str(row.get("snippet") or ""),
                "_gmail_thread_id": str(row.get("gmail_thread_id") or ""),
                "_rfc822_message_id": str(row.get("rfc822_message_id") or ""),
                "_gmail_url": _preview_gmail_url(
                    subject=subject,
                    sender=sender,
                    received_at=received_at,
                    gmail_thread_id=str(row.get("gmail_thread_id") or ""),
                    rfc822_message_id=str(row.get("rfc822_message_id") or ""),
                ),
                "_reason": "",
                "_files_queued": "",
                "_downloaded_new": "",
                "_skipped_s3": "",
                "_failed": "",
                "_s3_key": "",
                "_source_name": "",
                "_zip_path": str(row.get("zip_path") or ""),
                "_extracted_path": str(row.get("extracted_path") or ""),
                "_download_error": str(row.get("download_error") or ""),
                "_download_status": str(row.get("download_status") or ""),
                **_metadata_hidden_fields(row),
            }
        )
    return pd.DataFrame(rows)


def get_local_email_preview_rows(
    filters: ReportFilters | None = None,
    *,
    db_path: str | None = None,
) -> pd.DataFrame:
    """Local reports.db emails formatted for the Email Preview tab."""
    raw = _query_local_email_preview_rows(filters, db_path=db_path)
    return build_local_email_preview_rows(raw)


def filter_lambda_preview_by_tab(df: pd.DataFrame, tab: str) -> pd.DataFrame:
    if df.empty:
        return df
    if tab == NEEDS_VERIFICATION_TAB:
        return filter_needs_verification(df, categories=NEEDS_VERIFICATION_CATEGORIES)
    if tab == "All emails":
        return df
    if tab == LAMBDA_NO_CONTENT_METADATA_TAB:
        return df[df["Category"].astype(str).isin(LAMBDA_NO_CONTENT_METADATA_CATEGORIES)]
    return df[df["Category"] == tab]


def filter_local_preview_by_tab(df: pd.DataFrame, tab: str) -> pd.DataFrame:
    if df.empty:
        return df
    if tab == NEEDS_VERIFICATION_TAB:
        return filter_needs_verification(df, categories=LOCAL_NEEDS_VERIFICATION_CATEGORIES)
    if tab == "All emails":
        return df
    return df[df["Category"] == tab]


def apply_registrar_to_preview(
    df: pd.DataFrame,
    registrars: list[str],
) -> pd.DataFrame:
    if df.empty or not registrars:
        return df
    allowed = {r.upper() for r in registrars}
    if allowed >= {FILE_ORIGIN_CAMS, FILE_ORIGIN_KFINTECH}:
        return df
    return df[df["Registrar"].astype(str).str.upper().isin(allowed)]


def apply_broker_filter_to_preview(
    df: pd.DataFrame,
    broker_codes: list[str],
) -> pd.DataFrame:
    if df.empty or not broker_codes:
        return df
    if "_broker_code" not in df.columns:
        return df
    allowed = {str(value) for value in broker_codes}
    return df[df["_broker_code"].astype(str).isin(allowed)]


def apply_to_filter_to_preview(
    df: pd.DataFrame,
    to_emails: list[str],
) -> pd.DataFrame:
    """Backward-compatible alias for apply_broker_filter_to_preview()."""
    return apply_broker_filter_to_preview(df, to_emails)


def _row_field(row: pd.Series | dict[str, object], key: str, default: str = "") -> str:
    if isinstance(row, pd.Series):
        value = row.get(key, default)
    else:
        value = row.get(key, default)
    if value is None or (isinstance(value, float) and pd.isna(value)):
        return default
    text = str(value).strip()
    return text if text else default


def _humanize_lambda_reason(reason: str) -> str:
    key = reason.strip().lower()
    if not key:
        return ""
    if key in _LAMBDA_REASON_LABELS:
        return _LAMBDA_REASON_LABELS[key]
    return reason.replace("_", " ").strip().title()


def failure_reason_for_row(
    row: pd.Series | dict[str, object],
    *,
    source: str,
    truncate: bool = False,
) -> str:
    """Return failure explanation from DB or manifest fields."""
    download_error = _row_field(row, "_download_error")
    if download_error:
        reason = download_error
    elif source == "Lambda runs":
        reason = _humanize_lambda_reason(_row_field(row, "_reason"))
    else:
        reason = ""

    if not reason:
        return "—"
    if truncate and len(reason) > _FAILURE_REASON_TABLE_MAX_LEN:
        return f"{reason[: _FAILURE_REASON_TABLE_MAX_LEN - 1]}…"
    return reason


def attach_failure_reason_column(
    df: pd.DataFrame,
    *,
    source: str,
) -> pd.DataFrame:
    """Add Failure reason column for the Failed category tab."""
    if df.empty:
        return df

    rows: list[dict[str, object]] = []
    for _, row in df.iterrows():
        updated = row.to_dict()
        updated["Failure reason"] = failure_reason_for_row(
            row,
            source=source,
            truncate=True,
        )
        rows.append(updated)
    return pd.DataFrame(rows)


def count_needs_verification_items(df: pd.DataFrame) -> int:
    """Rows in Needs verification categories."""
    if df.empty:
        return 0
    needs = df[df["Category"].astype(str).isin(_ALL_NEEDS_VERIFICATION_CATEGORIES)]
    return len(needs)
