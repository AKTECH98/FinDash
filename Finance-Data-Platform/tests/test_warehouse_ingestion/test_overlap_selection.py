import sys
import unittest
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from services.ingestion.catalog.reports import (
    ReportCandidate,
    SKIP_OVERLAP_BEFORE_WATERMARK,
    SKIP_OVERLAP_SHORTER_DURATION,
    split_incremental,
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


class TestIngestedAwareOverlapSelection(unittest.TestCase):
    def test_stage2_no_ingested_longest_duration_winner_only(self) -> None:
        short = _candidate("short", from_date="1990-01-01", to_date="1995-01-01")
        long = _candidate("long", from_date="1990-01-01", to_date="2020-01-01")
        result = split_longest_duration([short, long], max_ingested=None)
        self.assertEqual([c.message_id for c in result.selected], ["long"])
        self.assertEqual(len(result.skipped), 1)
        self.assertEqual(result.skipped[0].reason, SKIP_OVERLAP_SHORTER_DURATION)

    def test_stage2_ingested_extending_candidate_selected(self) -> None:
        candidate = _candidate("extend", to_date="2026-01-01")
        max_ingested = datetime(2024, 6, 1)
        result = split_longest_duration([candidate], max_ingested=max_ingested)
        self.assertEqual([c.message_id for c in result.selected], ["extend"])
        self.assertEqual(result.skipped, ())

    def test_stage2_ingested_covered_candidate_skipped(self) -> None:
        candidate = _candidate("old", to_date="2024-01-01")
        max_ingested = datetime(2026, 1, 1)
        result = split_longest_duration([candidate], max_ingested=max_ingested)
        self.assertEqual(result.selected, ())
        self.assertEqual(len(result.skipped), 1)
        self.assertEqual(result.skipped[0].reason, SKIP_OVERLAP_BEFORE_WATERMARK)

    def test_stage2_ingested_multiple_extending_candidates_selected(self) -> None:
        a = _candidate("a", from_date="2024-01-01", to_date="2025-01-01")
        b = _candidate("b", from_date="2025-01-01", to_date="2026-01-01")
        max_ingested = datetime(2024, 1, 1)
        result = split_longest_duration([b, a], max_ingested=max_ingested)
        self.assertEqual([c.message_id for c in result.selected], ["a", "b"])
        self.assertEqual(result.skipped, ())

    def test_stage3_watermark_behind_ingested_ledger(self) -> None:
        candidate = _candidate("new", to_date="2025-06-01")
        max_ingested = datetime(2025, 1, 1)
        result = split_incremental([candidate], "2024-01-01", max_ingested=max_ingested)
        self.assertEqual([c.message_id for c in result.selected], ["new"])

        older = _candidate("old", to_date="2024-06-01")
        result_skip = split_incremental([older], "2024-01-01", max_ingested=max_ingested)
        self.assertEqual(result_skip.selected, ())
        self.assertEqual(result_skip.skipped[0].reason, SKIP_OVERLAP_BEFORE_WATERMARK)


if __name__ == "__main__":
    unittest.main()
