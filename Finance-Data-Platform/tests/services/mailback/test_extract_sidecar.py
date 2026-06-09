"""Extract stage ingests zip sidecar into reports.db."""

from __future__ import annotations

from pathlib import Path

from services.mailback.gmail.downloadables import DownloadableSpec
from services.mailback.storage import status as dl_status
from services.mailback.storage.delivery_paths import relative_zip_path
from services.mailback.storage.report_database import ReportDB
from services.mailback.storage.zip_sidecar import build_sidecar_payload, write_sidecar


def test_extract_ingests_sidecar_before_finalize(tmp_path, monkeypatch) -> None:
    db_path = str(tmp_path / "reports.db")
    download = tmp_path / "downloads"
    download.mkdir()
    monkeypatch.setattr("services.mailback.config.DOWNLOAD_DIR", str(download))

    zip_path = download / "CAMS" / "abc12345_report.zip"
    zip_path.parent.mkdir(parents=True)
    zip_path.write_bytes(b"PK")

    spec = DownloadableSpec(
        file_key="k1",
        source_name="report.zip",
        kind="attachment",
        attachment_id="a1",
    )
    rel = relative_zip_path("CAMS", "msg-extract", spec)
    payload = build_sidecar_payload(
        message_id="msg-extract",
        subject="Sidecar extract",
        mail_received_at="2025-03-01T00:00:00Z",
        file_origin="CAMS",
        zip_rel_path=rel,
        file_key=spec.file_key,
        source_name=spec.source_name,
        kind=spec.kind,
        metadata={"report_no": "R99"},
    )
    write_sidecar(zip_path, payload)

    with ReportDB(db_path) as db:
        from services.mailback.storage.sidecar_ingest import ingest_sidecar_to_db
        from services.mailback.storage.zip_sidecar import read_sidecar

        sidecar = read_sidecar(zip_path)
        assert sidecar is not None
        mid = ingest_sidecar_to_db(db, sidecar)
        assert mid == "msg-extract"
        db.finalize_local_extract(
            "msg-extract",
            rel,
            [f"{rel.rsplit('/', 1)[0]}/extracted/report.dbf"],
        )
        state = db.get_message_download_state("msg-extract")

    assert state is not None
    assert state["download_status"] == dl_status.EXTRACTED
    assert state["report_no"] == "R99"
