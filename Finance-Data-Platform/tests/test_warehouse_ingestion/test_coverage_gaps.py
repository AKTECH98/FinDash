import sys
import sqlite3
import tempfile
import unittest
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from apps.streamlit.warehouse_ingestion_dashboard.coverage import (
    COVERAGE_EPOCH,
    GAP_STATUS_AVAILABLE,
    GAP_STATUS_NO_CATALOG,
    classify_gaps,
    find_gaps,
    gap_overlaps_catalog,
    merge_intervals,
)
from apps.streamlit.warehouse_ingestion_dashboard.queries import analyze_broker_coverage
from services.ingestion.config import TRANSACTION_REPORTS


def _dt(text: str) -> datetime:
    return datetime.strptime(text, "%Y-%m-%d")


class TestCoverageGapLogic(unittest.TestCase):
    def test_merge_intervals_overlapping(self) -> None:
        merged = merge_intervals(
            [
                (_dt("2020-01-01"), _dt("2020-06-30")),
                (_dt("2020-06-01"), _dt("2020-12-31")),
            ]
        )
        self.assertEqual(merged, [(_dt("2020-01-01"), _dt("2020-12-31"))])

    def test_merge_intervals_adjacent(self) -> None:
        merged = merge_intervals(
            [
                (_dt("2020-01-01"), _dt("2020-01-31")),
                (_dt("2020-02-01"), _dt("2020-02-28")),
            ]
        )
        self.assertEqual(merged, [(_dt("2020-01-01"), _dt("2020-02-28"))])

    def test_merge_intervals_disjoint(self) -> None:
        merged = merge_intervals(
            [
                (_dt("2020-01-01"), _dt("2020-01-31")),
                (_dt("2020-03-01"), _dt("2020-03-31")),
            ]
        )
        self.assertEqual(len(merged), 2)

    def test_find_gaps_full_coverage(self) -> None:
        gaps = find_gaps(
            [(_dt("1990-01-01"), _dt("2026-12-31"))],
            COVERAGE_EPOCH,
            _dt("2026-01-01"),
        )
        self.assertEqual(gaps, [])

    def test_find_gaps_single_middle_gap(self) -> None:
        gaps = find_gaps(
            [
                (_dt("1990-01-01"), _dt("1999-12-31")),
                (_dt("2001-01-01"), _dt("2026-12-31")),
            ],
            COVERAGE_EPOCH,
            _dt("2001-12-31"),
        )
        self.assertEqual(gaps, [(_dt("2000-01-01"), _dt("2000-12-31"))])

    def test_find_gaps_at_window_start_and_end(self) -> None:
        gaps = find_gaps(
            [(_dt("2000-01-01"), _dt("2000-12-31"))],
            COVERAGE_EPOCH,
            _dt("2001-12-31"),
        )
        self.assertEqual(
            gaps,
            [
                (COVERAGE_EPOCH, _dt("1999-12-31")),
                (_dt("2001-01-01"), _dt("2001-12-31")),
            ],
        )

    def test_classify_gaps(self) -> None:
        gap = (_dt("2000-01-01"), _dt("2000-06-30"))
        catalog = [(_dt("2000-03-01"), _dt("2000-03-31"))]
        classified = classify_gaps([gap], catalog)
        self.assertEqual(classified[0].status, GAP_STATUS_AVAILABLE)

        classified_empty = classify_gaps([gap], [])
        self.assertEqual(classified_empty[0].status, GAP_STATUS_NO_CATALOG)

    def test_gap_overlaps_catalog(self) -> None:
        gap = (_dt("2000-01-01"), _dt("2000-06-30"))
        self.assertTrue(gap_overlaps_catalog(gap, [(_dt("1999-01-01"), _dt("2000-02-01"))]))
        self.assertFalse(gap_overlaps_catalog(gap, [(_dt("2001-01-01"), _dt("2001-12-31"))]))


class TestAnalyzeBrokerCoverage(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.reports_db = Path(self.tmp.name) / "reports.db"
        self.warehouse_db = Path(self.tmp.name) / "warehouse.db"
        self._seed_reports_db()
        self._seed_warehouse_db()

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def _seed_reports_db(self) -> None:
        conn = sqlite3.connect(self.reports_db)
        conn.executescript(
            """
            CREATE TABLE messages (
                message_id TEXT PRIMARY KEY, deleted INTEGER DEFAULT 0,
                mail_received_at TEXT
            );
            CREATE TABLE message_files (
                message_id TEXT PRIMARY KEY, local_path TEXT, filename TEXT
            );
            CREATE TABLE report_metadata (
                message_id TEXT, report_no TEXT, broker_code TEXT,
                from_date TEXT, to_date TEXT
            );
            """
        )
        conn.executemany(
            "INSERT INTO messages VALUES (?, 0, ?)",
            [("m1", "2026-05-01"), ("m2", "2026-05-02")],
        )
        conn.executemany(
            "INSERT INTO message_files VALUES (?, ?, ?)",
            [("m1", "CAMS/a.dbf", "a.dbf"), ("m2", "CAMS/b.dbf", "b.dbf")],
        )
        conn.executemany(
            "INSERT INTO report_metadata VALUES (?, ?, ?, ?, ?)",
            [
                ("m1", "WBR2", "ARN-A", "1990-01-01", "1999-12-31"),
                ("m2", "WBR2", "ARN-A", "2001-01-01", "2020-12-31"),
            ],
        )
        conn.commit()
        conn.close()

    def _seed_warehouse_db(self) -> None:
        conn = sqlite3.connect(self.warehouse_db)
        conn.execute(
            """
            CREATE TABLE ingested_source_files (
                message_id TEXT PRIMARY KEY,
                registrar TEXT, broker_code TEXT, report_no TEXT,
                stage INTEGER, run_id TEXT, local_path TEXT,
                from_date TEXT, to_date TEXT, ingested_at TEXT
            )
            """
        )
        conn.execute(
            """
            INSERT INTO ingested_source_files VALUES
            ('m1', 'CAMS', 'ARN-A', 'WBR2', 2, 'r1', 'x', '1990-01-01', '1999-12-31', 'now')
            """
        )
        conn.commit()
        conn.close()

    def test_analyze_broker_coverage_finds_gap_with_catalog_file(self) -> None:
        analysis = analyze_broker_coverage(
            self.reports_db,
            self.warehouse_db,
            "ARN-A",
            TRANSACTION_REPORTS,
        )
        self.assertEqual(len(analysis.gaps), 1)
        self.assertEqual(analysis.gaps[0].status, GAP_STATUS_AVAILABLE)
        self.assertEqual(analysis.uningested_catalog_count, 1)


if __name__ == "__main__":
    unittest.main()
