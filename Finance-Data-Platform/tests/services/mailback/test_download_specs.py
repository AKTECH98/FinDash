"""Tests for collect_download_specs (KFintech Click Here)."""

from __future__ import annotations

import base64

from services.mailback.gmail.downloadables import collect_download_specs, iter_downloadables
from services.mailback.pipeline.eligibility import classify_message

KFINTECH_HTML = """
<html><body>
<a href="https://scdelivery.kfintech.com/c/?u=test">Click Here</a>
<table><tr><th>Parameters Selected For Requested Report</th></tr>
<tr><td>Report No</td><td>MFSD311</td></tr></table>
<a href="https://example.com/products">please click here</a>
</body></html>
"""


def _kfintech_msg():
    return {
        "id": "kf1",
        "payload": {
            "headers": [
                {
                    "name": "From",
                    "value": "distributorcare@kfintech.com",
                },
                {"name": "Subject", "value": "Report WBMST8792016"},
            ],
            "mimeType": "text/html",
            "body": {
                "data": base64.urlsafe_b64encode(KFINTECH_HTML.encode()).decode(),
            },
        },
    }


def test_collect_download_specs_kfintech_click_here():
    msg = _kfintech_msg()
    # Heuristic links may match footer anchors; KFintech path uses strict Click Here only.
    specs = collect_download_specs(msg)
    assert len(specs) == 1
    assert specs[0].kind == "link"
    assert specs[0].link_url and "scdelivery.kfintech.com" in specs[0].link_url


def test_classify_kfintech_click_here():
    msg = _kfintech_msg()
    result = classify_message(msg, gmail=None)  # type: ignore[arg-type]
    assert result.eligible
    assert result.reason == "kfintech_click_here"
    assert result.files_count == 1


def test_kfintech_click_here_wins_over_inline_attachment():
    """Logo/inline attachments must not block the report Click Here link."""
    msg = {
        "id": "kf1",
        "payload": {
            "headers": _kfintech_msg()["payload"]["headers"],
            "mimeType": "multipart/mixed",
            "parts": [
                {
                    "filename": "logo.png",
                    "mimeType": "image/png",
                    "body": {"attachmentId": "att-logo"},
                },
                {
                    "mimeType": "text/html",
                    "body": _kfintech_msg()["payload"]["body"],
                },
            ],
        },
    }
    specs = collect_download_specs(msg)
    assert len(specs) == 1
    assert specs[0].kind == "link"
    assert specs[0].source_name == "click_here_report"
    assert "scdelivery.kfintech.com" in (specs[0].link_url or "")
