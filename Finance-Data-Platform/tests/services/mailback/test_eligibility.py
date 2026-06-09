"""Tests for Gmail message eligibility classification."""

from __future__ import annotations

import base64

from services.mailback.gmail.downloadables import collect_download_specs, iter_downloadables
from services.mailback.pipeline.eligibility import classify_message

CAMS_HTML = """
<html><body>
<table>
<tr><th colspan="2">Parameters Selected for Requested Report</th></tr>
<tr><td>Report No</td><td>12345</td></tr>
</table>
</body></html>
"""


def _msg(*, subject: str = "Report", body: str = "", parts=None):
    payload: dict = {
        "headers": [{"name": "Subject", "value": subject}],
        "mimeType": "text/html",
    }
    if parts is not None:
        payload["parts"] = parts
    elif body:
        payload["body"] = {
            "data": base64.urlsafe_b64encode(body.encode()).decode(),
        }
    return {"id": "msg1", "payload": payload}


def test_receipt_excluded():
    msg = _msg(subject="CAMS Mailback Receipt")
    result = classify_message(msg, gmail=None)  # type: ignore[arg-type]
    assert not result.eligible
    assert result.reason == "excluded_subject"


def test_zip_attachment_eligible():
    msg = _msg(
        parts=[
            {
                "filename": "report.zip",
                "mimeType": "application/zip",
                "body": {"attachmentId": "att1"},
            }
        ]
    )
    result = classify_message(msg, gmail=None)  # type: ignore[arg-type]
    assert result.eligible
    assert result.files_count == 1


def test_pdf_skipped_zip_kept():
    msg = _msg(
        parts=[
            {
                "filename": "notice.pdf",
                "mimeType": "application/pdf",
                "body": {"attachmentId": "pdf1"},
            },
            {
                "filename": "report.zip",
                "mimeType": "application/zip",
                "body": {"attachmentId": "zip1"},
            },
        ]
    )
    specs = iter_downloadables(msg)
    assert len(specs) == 1
    assert specs[0].source_name.endswith(".zip")
    result = classify_message(msg, gmail=None)  # type: ignore[arg-type]
    assert result.eligible
    assert result.files_count == 1


def test_cams_metadata_only_eligible():
    msg = _msg(body=CAMS_HTML)
    result = classify_message(msg, gmail=None)  # type: ignore[arg-type]
    assert result.eligible
    assert result.reason == "cams_metadata"
    assert result.files_count == 0


def test_no_content_ineligible():
    msg = _msg(body="<html><body>Hello</body></html>")
    result = classify_message(msg, gmail=None)  # type: ignore[arg-type]
    assert not result.eligible
    assert result.reason == "no_content"


def test_kfintech_with_click_here_eligible():
    html = """
    <html><body>
    <a href="https://scdelivery.kfintech.com/c/?u=x">Click Here</a>
    <table><tr><th>Parameters Selected For Requested Report</th></tr>
    <tr><td>Report No</td><td>MFSD311</td></tr></table>
    </body></html>
    """
    msg = {
        "id": "kf2",
        "payload": {
            "headers": [
                {"name": "From", "value": "distributorcare@kfintech.com"},
                {"name": "Subject", "value": "WBMST8792016"},
            ],
            "mimeType": "text/html",
            "body": {
                "data": base64.urlsafe_b64encode(html.encode()).decode(),
            },
        },
    }
    result = classify_message(msg, gmail=None)  # type: ignore[arg-type]
    assert result.eligible
    assert result.reason == "kfintech_click_here"
    assert len(collect_download_specs(msg)) == 1
