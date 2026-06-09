"""Classify Gmail messages before download."""

from __future__ import annotations

from dataclasses import dataclass

from services.mailback.config import FILE_ORIGIN_KFINTECH, is_excluded_subject
from services.mailback.gmail.downloadables import collect_download_specs
from services.mailback.gmail.gmail import GmailClient
from services.mailback.gmail.origin import detect_file_origin
from services.mailback.storage.metadata_parser import parse_report_metadata


@dataclass(frozen=True)
class EligibilityResult:
    eligible: bool
    reason: str
    files_count: int = 0


def message_subject(msg: dict) -> str:
    headers = {
        h["name"].lower(): h["value"]
        for h in msg.get("payload", {}).get("headers", [])
    }
    return headers.get("subject", "(no subject)")


def classify_message(msg: dict, *, gmail: GmailClient) -> EligibilityResult:
    """
    Decide if a message should be processed.

    Eligible when collect_download_specs finds files (attachments, heuristic links,
    CAMS metadata URL / Click Here, or KFintech Click Here), or CAMS metadata-only
    (legacy: no download URL). Receipt subjects are ineligible.
    """
    subject = message_subject(msg)
    if is_excluded_subject(subject):
        return EligibilityResult(eligible=False, reason="excluded_subject")

    specs = collect_download_specs(msg)
    if specs:
        origin = detect_file_origin(msg)
        reason = "has_downloadable"
        if len(specs) == 1 and specs[0].kind == "link":
            if origin == FILE_ORIGIN_KFINTECH and specs[0].source_name == "click_here_report":
                reason = "kfintech_click_here"
            elif specs[0].source_name == "cams_report_download":
                reason = "cams_report_link"
        return EligibilityResult(
            eligible=True,
            reason=reason,
            files_count=len(specs),
        )

    html_body, _ = GmailClient.get_body(msg["payload"])
    if parse_report_metadata(html_body):
        return EligibilityResult(eligible=True, reason="cams_metadata", files_count=0)

    return EligibilityResult(eligible=False, reason="no_content")
