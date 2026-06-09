import sys
import sqlite3
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from services.ingestion.catalog.reports import (
    ReportCandidate,
    SKIP_OVERLAP_BEFORE_WATERMARK,
    SKIP_OVERLAP_MISSING_TO_DATE,
    SKIP_OVERLAP_SHORTER_DURATION,
    select_incremental_with_skips,
    split_incremental,
    split_incremental_aum,
    split_longest_duration,
)


def _candidate(
    message_id: str,
    *,
    report_no: str = "WBR9",
    from_date: str = "1990-01-01",
    to_date: str | None = "2000-01-01",
    mail_received_at: str | None = "2026-01-01",
) -> ReportCandidate:
    return ReportCandidate(
        message_id=message_id,
        report_no=report_no,
        broker_code="ARN-A",
        from_date=from_date,
        to_date=to_date,
        local_path=f"path/{message_id}.dbf",
        mail_received_at=mail_received_at,
    )


class TestSelectionSkips(unittest.TestCase):
    def test_split_longest_duration_marks_shorter(self) -> None:
        short = _candidate("short", from_date="1990-01-01", to_date="1995-01-01")
        long = _candidate("long", from_date="1990-01-01", to_date="2020-01-01")
        result = split_longest_duration([short, long])
        self.assertEqual(result.selected[0].message_id, "long")
        self.assertEqual(len(result.skipped), 1)
        self.assertEqual(result.skipped[0].reason, SKIP_OVERLAP_SHORTER_DURATION)
        self.assertEqual(result.skipped[0].candidate.message_id, "short")
        self.assertEqual(result.skipped[0].overlapping_message_id, "long")
        self.assertEqual(result.skipped[0].overlapping_from_date, "1990-01-01")
        self.assertEqual(result.skipped[0].overlapping_to_date, "2020-01-01")

    def test_split_incremental_before_watermark(self) -> None:
        older = _candidate("old", to_date="2000-01-01")
        newer = _candidate("new", to_date="2020-01-01")
        result = split_incremental([older, newer], "2010-01-01")
        self.assertEqual([c.message_id for c in result.selected], ["new"])
        self.assertEqual(len(result.skipped), 1)
        self.assertEqual(result.skipped[0].reason, SKIP_OVERLAP_BEFORE_WATERMARK)

    def test_split_incremental_missing_to_date_with_watermark(self) -> None:
        missing = _candidate("missing", to_date=None)
        result = split_incremental([missing], "2010-01-01")
        self.assertEqual(result.selected, ())
        self.assertEqual(result.skipped[0].reason, SKIP_OVERLAP_MISSING_TO_DATE)

    def test_split_incremental_includes_all_when_no_watermark(self) -> None:
        a = _candidate("a", to_date=None)
        b = _candidate("b", to_date="2000-01-01")
        result = split_incremental([a, b], None)
        self.assertEqual(len(result.selected), 2)
        self.assertEqual(result.skipped, ())

    def test_split_incremental_aum_uses_mail_received_at(self) -> None:
        row = _candidate("aum", report_no="WBR22", to_date=None, mail_received_at="2026-06-01T10:00:00")
        result = split_incremental_aum([row], "2026-01-01")
        self.assertEqual(len(result.selected), 1)
        self.assertEqual(result.skipped, ())

    def test_split_incremental_aum_missing_to_date_and_mail(self) -> None:
        row = _candidate("aum", report_no="WBR22", to_date=None, mail_received_at=None)
        result = split_incremental_aum([row], "2026-01-01")
        self.assertEqual(result.selected, ())
        self.assertEqual(result.skipped[0].reason, SKIP_OVERLAP_MISSING_TO_DATE)

    def test_watermark_skip_enriched_from_ingested_source(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            reports_db = Path(tmpdir) / "reports.db"
            warehouse_db = Path(tmpdir) / "warehouse.db"

            conn = sqlite3.connect(reports_db)
            conn.executescript(
                """
                CREATE TABLE messages (
                    message_id TEXT PRIMARY KEY,
                    mail_received_at TEXT,
                    deleted INTEGER DEFAULT 0
                );
                CREATE TABLE message_files (
                    message_id TEXT PRIMARY KEY,
                    local_path TEXT,
                    filename TEXT
                );
                CREATE TABLE report_metadata (
                    message_id TEXT PRIMARY KEY,
                    report_no TEXT,
                    broker_code TEXT,
                    from_date TEXT,
                    to_date TEXT
                );
                """
            )
            conn.execute(
                "INSERT INTO messages VALUES ('new', '2026-01-01', 0)"
            )
            conn.execute(
                "INSERT INTO message_files VALUES ('new', 'path/new.dbf', 'new.dbf')"
            )
            conn.execute(
                """
                INSERT INTO report_metadata
                VALUES ('new', 'WBR9', 'ARN-A', '1990-01-01', '2000-01-01')
                """
            )
            conn.commit()
            conn.close()

            wh = sqlite3.connect(warehouse_db)
            wh.executescript(
                """
                CREATE TABLE ingested_source_files (
                    message_id TEXT PRIMARY KEY,
                    registrar TEXT NOT NULL,
                    broker_code TEXT,
                    report_no TEXT NOT NULL,
                    stage INTEGER NOT NULL,
                    run_id TEXT NOT NULL,
                    local_path TEXT,
                    from_date TEXT,
                    to_date TEXT,
                    ingested_at TEXT NOT NULL DEFAULT (datetime('now'))
                );
                """
            )
            wh.execute(
                """
                INSERT INTO ingested_source_files (
                    message_id, registrar, broker_code, report_no, stage, run_id,
                    local_path, from_date, to_date
                )
                VALUES ('ingested-1', 'CAMS', 'ARN-A', 'WBR9', 2, 'run1',
                        'path/ingested.dbf', '1990-01-01', '2010-01-01')
                """
            )
            wh.commit()

            result = select_incremental_with_skips(
                reports_db,
                "ARN-A",
                ("WBR9",),
                "2010-01-01",
                warehouse_conn=wh,
            )
            wh.close()

            self.assertEqual(result.selected, ())
            self.assertEqual(len(result.skipped), 1)
            skip = result.skipped[0]
            self.assertEqual(skip.reason, SKIP_OVERLAP_BEFORE_WATERMARK)
            self.assertEqual(skip.candidate.message_id, "new")
            self.assertEqual(skip.overlapping_message_id, "ingested-1")
            self.assertEqual(skip.overlapping_from_date, "1990-01-01")
            self.assertEqual(skip.overlapping_to_date, "2010-01-01")


if __name__ == "__main__":
    unittest.main()
