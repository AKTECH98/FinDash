from services.mailback.storage.file_cleanup import delete_report_files
from services.mailback.storage.metadata_parser import parse_report_metadata

__all__ = ["ReportDB", "parse_report_metadata", "delete_report_files"]


def __getattr__(name: str):
    if name == "ReportDB":
        from services.mailback.storage.report_database import ReportDB

        return ReportDB
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
