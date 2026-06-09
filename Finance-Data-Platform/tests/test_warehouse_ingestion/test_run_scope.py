import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from apps.streamlit.warehouse_ingestion_dashboard.run_scope import resolve_run_scope
from services.ingestion.catalog.reports import ReportFileRow


def _file(message_id: str, report_no: str = "WBR9", broker_code: str = "ARN-1") -> ReportFileRow:
    return ReportFileRow(
        message_id=message_id,
        report_no=report_no,
        broker_code=broker_code,
        from_date="2024-01-01",
        to_date="2024-01-31",
        local_path="path/file.dbf",
        filename="file.dbf",
        mail_received_at="2024-02-01",
        ingested=False,
    )


class TestResolveRunScope(unittest.TestCase):
    def test_no_filters_no_selection(self) -> None:
        brokers, message_ids = resolve_run_scope([], [], [], [])
        self.assertIsNone(brokers)
        self.assertIsNone(message_ids)

    def test_broker_filter_only(self) -> None:
        brokers, message_ids = resolve_run_scope(["ARN-1", "ARN-2"], [], [], [])
        self.assertEqual(brokers, ("ARN-1", "ARN-2"))
        self.assertIsNone(message_ids)

    def test_report_filter_only(self) -> None:
        files = [_file("m1"), _file("m2")]
        brokers, message_ids = resolve_run_scope([], ["WBR9"], files, [])
        self.assertIsNone(brokers)
        self.assertEqual(message_ids, frozenset({"m1", "m2"}))

    def test_broker_and_report_filters_no_selection(self) -> None:
        files = [_file("m1")]
        brokers, message_ids = resolve_run_scope(["ARN-1"], ["WBR9"], files, [])
        self.assertEqual(brokers, ("ARN-1",))
        self.assertEqual(message_ids, frozenset({"m1"}))

    def test_selection_takes_priority_over_filters(self) -> None:
        files = [_file("m1"), _file("m2"), _file("m3")]
        brokers, message_ids = resolve_run_scope(["ARN-1"], ["WBR9"], files, ["m2"])
        self.assertEqual(brokers, ("ARN-1",))
        self.assertEqual(message_ids, frozenset({"m2"}))

    def test_selection_without_broker_filter(self) -> None:
        files = [_file("m1"), _file("m2")]
        brokers, message_ids = resolve_run_scope([], ["WBR9"], files, ["m1"])
        self.assertIsNone(brokers)
        self.assertEqual(message_ids, frozenset({"m1"}))

    def test_empty_selection_falls_back_to_report_filter(self) -> None:
        files = [_file("m1")]
        brokers, message_ids = resolve_run_scope([], ["WBR2"], files, [])
        self.assertIsNone(brokers)
        self.assertEqual(message_ids, frozenset({"m1"}))


if __name__ == "__main__":
    unittest.main()
