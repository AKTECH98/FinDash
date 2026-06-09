import sys
import unittest
from pathlib import Path
from unittest.mock import MagicMock

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from services.ingestion.catalog.reports import ReportCandidate
from services.ingestion.pipeline.selection_log import (
    _format_selected_candidate_message,
    log_selected_candidate,
)


class TestSelectionLog(unittest.TestCase):
    def test_format_selected_candidate_message_includes_file_details(self) -> None:
        candidate = ReportCandidate(
            message_id="msg-123",
            report_no="WBR9",
            broker_code="ARN-A",
            from_date="1990-01-01",
            to_date="2026-05-16",
            local_path="downloads/abc/report.dbf",
            mail_received_at="2026-01-01",
        )

        message = _format_selected_candidate_message(2, "investor", candidate)

        self.assertIn("Stage 2 selected investor WBR9", message)
        self.assertIn("msg-123", message)
        self.assertIn("1990-01-01 → 2026-05-16", message)
        self.assertIn("report.dbf", message)

    def test_log_selected_candidate_uses_rich_message(self) -> None:
        candidate = ReportCandidate(
            message_id="msg-456",
            report_no="WBR2",
            broker_code="ARN-A",
            from_date="2024-01-01",
            to_date="2024-01-31",
            local_path="downloads/abc/txn.dbf",
            mail_received_at=None,
        )
        logger = MagicMock()

        log_selected_candidate(logger, stage=3, report_family="transaction", candidate=candidate)

        logger.info.assert_called_once()
        message = logger.info.call_args[0][0]
        self.assertIn("msg-456", message)
        self.assertIn("txn.dbf", message)


if __name__ == "__main__":
    unittest.main()
