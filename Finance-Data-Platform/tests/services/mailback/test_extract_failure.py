"""Tests for extract failure recording and ZipExtractor result codes."""

from __future__ import annotations

import json
from pathlib import Path

import pyzipper

from services.mailback.extractor.zip_extractor import ZipExtractor
from services.mailback.gmail.downloadables import iter_downloadables
from services.mailback.pipeline.context import PipelineContext
from services.mailback.pipeline.stages.extract_stage import ExtractStage
from services.mailback.storage import status as dl_status
from services.mailback.storage.report_database import ReportDB
from services.mailback.storage.sidecar_ingest import record_extract_failure
from services.mailback.storage.zip_sidecar import build_sidecar_payload, write_sidecar


def _make_encrypted_zip(path: Path, password: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with pyzipper.AESZipFile(
        path,
        "w",
        compression=pyzipper.ZIP_DEFLATED,
        encryption=pyzipper.WZ_AES,
    ) as zf:
        zf.setpassword(password.encode())
        zf.writestr("report.csv", b"data")


def test_extract_result_not_zip(tmp_path) -> None:
    bad = tmp_path / "fake.zip"
    bad.write_text("<html>error</html>", encoding="utf-8")
    result = ZipExtractor(passwords=["secret"]).extract(str(bad))
    assert not result.ok
    assert result.error_code == "not_zip"


def test_extract_result_wrong_password(tmp_path) -> None:
    zpath = tmp_path / "locked.zip"
    _make_encrypted_zip(zpath, "right")
    result = ZipExtractor(passwords=["wrong"]).extract(str(zpath))
    assert not result.ok
    assert result.error_code == "wrong_password"


def test_record_extract_failure_creates_failed_row(tmp_path) -> None:
    db_path = str(tmp_path / "reports.db")
    sidecar = {
        "message_id": "msg-fail-1",
        "subject": "Failed report",
        "mail_received_at": "2026-06-01T00:00:00Z",
        "file_origin": "KFINTECH",
        "zip_rel_path": "KFINTECH/abc_report.zip",
        "metadata": {},
    }
    with ReportDB(db_path) as db:
        record_extract_failure(
            db,
            sidecar,
            file_rel="KFINTECH/abc_report.zip",
            error="file is not a ZIP archive",
            error_code="not_zip",
        )
        state = db.get_message_download_state("msg-fail-1")

    assert state is not None
    assert state["download_status"] == dl_status.FAILED
    assert "not_zip" in (state["download_error"] or "")


def test_record_extract_failure_increments_attempts(tmp_path) -> None:
    db_path = str(tmp_path / "reports.db")
    sidecar = {
        "message_id": "msg-fail-2",
        "subject": "Retry",
        "file_origin": "CAMS",
        "zip_rel_path": "CAMS/x.zip",
        "metadata": {},
    }
    with ReportDB(db_path) as db:
        record_extract_failure(
            db, sidecar, file_rel="CAMS/x.zip", error="bad", error_code="corrupt"
        )
        first = db.get_message_download_state("msg-fail-2")
        record_extract_failure(
            db, sidecar, file_rel="CAMS/x.zip", error="bad again", error_code="corrupt"
        )
        second = db.get_message_download_state("msg-fail-2")

    assert first is not None and second is not None
    assert int(second["download_attempts"]) == int(first["download_attempts"]) + 1


def test_extract_stage_records_zip_failure(tmp_path, monkeypatch) -> None:
    db_path = str(tmp_path / "reports.db")
    download = tmp_path / "downloads"
    download.mkdir()
    monkeypatch.setattr("services.mailback.config.DOWNLOAD_DIR", str(download))
    monkeypatch.setattr("services.mailback.config.DB_PATH", db_path)
    monkeypatch.setattr(
        "services.mailback.pipeline.stages.extract_stage.DOWNLOAD_DIR", str(download)
    )
    monkeypatch.setattr("services.mailback.pipeline.stages.extract_stage.DB_PATH", db_path)

    zip_path = download / "KFINTECH" / "abc_click_here_report.zip"
    zip_path.parent.mkdir(parents=True)
    zip_path.write_text("<html>nope</html>", encoding="utf-8")
    payload = build_sidecar_payload(
        message_id="msg-stage-fail",
        subject="Stage fail",
        mail_received_at="2026-06-01T00:00:00Z",
        file_origin="KFINTECH",
        zip_rel_path="KFINTECH/abc_click_here_report.zip",
        file_key="k",
        source_name="click_here_report.zip",
        kind="link",
        metadata={},
    )
    write_sidecar(zip_path, payload)

    ctx = PipelineContext()
    ExtractStage().run(ctx)

    with ReportDB(db_path) as db:
        state = db.get_message_download_state("msg-stage-fail")
    assert state is not None
    assert state["download_status"] == dl_status.FAILED
    assert zip_path.is_file()


def test_extract_stage_records_non_zip_sidecar(tmp_path, monkeypatch) -> None:
    db_path = str(tmp_path / "reports.db")
    download = tmp_path / "downloads"
    download.mkdir()
    monkeypatch.setattr("services.mailback.config.DOWNLOAD_DIR", str(download))
    monkeypatch.setattr("services.mailback.config.DB_PATH", db_path)
    monkeypatch.setattr(
        "services.mailback.pipeline.stages.extract_stage.DOWNLOAD_DIR", str(download)
    )
    monkeypatch.setattr("services.mailback.pipeline.stages.extract_stage.DB_PATH", db_path)

    xls = download / "CAMS" / "abc_Nigo.xls"
    xls.parent.mkdir(parents=True)
    xls.write_bytes(b"xls-data")
    sidecar = build_sidecar_payload(
        message_id="msg-xls-fail",
        subject="NIGO xls",
        mail_received_at="2026-06-01T00:00:00Z",
        file_origin="CAMS",
        zip_rel_path="CAMS/abc_Nigo.xls",
        file_key="k",
        source_name="Nigo.xls",
        kind="attachment",
        metadata={},
    )
    xls.with_suffix(xls.suffix + ".meta.json").write_text(
        json.dumps(sidecar), encoding="utf-8"
    )

    ctx = PipelineContext()
    ExtractStage().run(ctx)

    with ReportDB(db_path) as db:
        state = db.get_message_download_state("msg-xls-fail")
    assert state is not None
    assert state["download_status"] == dl_status.FAILED
    assert "non_zip_attachment" in (state["download_error"] or "")


def test_iter_downloadables_skips_non_zip_attachments() -> None:
    msg = {
        "id": "g1",
        "payload": {
            "mimeType": "multipart/mixed",
            "parts": [
                {
                    "filename": "report.xls",
                    "mimeType": "application/vnd.ms-excel",
                    "body": {"attachmentId": "att-1"},
                },
                {
                    "filename": "report.zip",
                    "mimeType": "application/zip",
                    "body": {"attachmentId": "att-2"},
                },
            ],
        },
    }
    specs = iter_downloadables(msg)
    names = [s.source_name for s in specs]
    assert "report.zip" in names
    assert "report.xls" not in names
