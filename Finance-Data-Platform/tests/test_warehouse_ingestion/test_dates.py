import unittest

from services.ingestion.utils.dates import datetime_to_iso, report_date_to_iso


class DatesTests(unittest.TestCase):
    def test_report_date_to_iso_from_slash_format(self) -> None:
        self.assertEqual(report_date_to_iso("19/05/2026"), "2026-05-19")

    def test_report_date_to_iso_from_iso_datetime(self) -> None:
        self.assertEqual(report_date_to_iso("2026-05-19T14:30:00"), "2026-05-19")

    def test_datetime_to_iso_from_date_only(self) -> None:
        self.assertEqual(datetime_to_iso("19/05/2026"), "2026-05-19T00:00:00")

    def test_datetime_to_iso_preserves_time(self) -> None:
        self.assertEqual(datetime_to_iso("2026-05-19T14:30:00"), "2026-05-19T14:30:00")


if __name__ == "__main__":
    unittest.main()
