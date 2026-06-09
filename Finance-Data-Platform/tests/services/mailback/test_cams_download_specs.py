"""Tests for CAMS metadata / Click Here download specs."""

from __future__ import annotations

import base64

from services.mailback.gmail.downloadables import collect_download_specs

CAMS_HTML_WITH_URL = """
<html><body>
<table>
<tr><th colspan="2">Parameters Selected for Requested Report</th></tr>
<tr><td>DownloadURL</td><td><a href="https://mailback.camsonline.com/r/abc123">here</a></td></tr>
</table>
</body></html>
"""


def _cams_msg(*, body: str = CAMS_HTML_WITH_URL):
    return {
        "id": "cams1",
        "payload": {
            "headers": [
                {"name": "From", "value": "donotreply@camsonline.com"},
                {"name": "Subject", "value": "CAMS Mailback report"},
            ],
            "mimeType": "text/html",
            "body": {
                "data": base64.urlsafe_b64encode(body.encode()).decode(),
            },
        },
    }


def test_collect_download_specs_cams_metadata_url():
    specs = collect_download_specs(_cams_msg())
    assert len(specs) == 1
    assert specs[0].kind == "link"
    assert "camsonline.com" in (specs[0].link_url or "")
    assert specs[0].source_name in ("cams_report_download", "here")
