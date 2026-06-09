"""Work items for the process stage (per-file download queue)."""

from __future__ import annotations

from dataclasses import dataclass

from services.mailback.gmail.downloadables import DownloadableSpec, FileKind


@dataclass
class FileWorkItem:
    message_id: str
    subject: str
    file_key: str
    source_name: str
    kind: FileKind
    attachment_id: str | None = None
    link_url: str | None = None

    @classmethod
    def from_spec(
        cls,
        message_id: str,
        subject: str,
        spec: DownloadableSpec,
    ) -> FileWorkItem:
        return cls(
            message_id=message_id,
            subject=subject,
            file_key=spec.file_key,
            source_name=spec.source_name,
            kind=spec.kind,
            attachment_id=spec.attachment_id,
            link_url=spec.link_url,
        )

