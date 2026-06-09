import unittest

from services.ingestion.utils.coerce import as_float, as_percentage, round_float


class CoerceTests(unittest.TestCase):
    def test_round_float_four_decimals(self) -> None:
        self.assertEqual(round_float(1.23456), 1.2346)
        self.assertEqual(round_float("10.99999", places=4), 11.0)

    def test_as_float_rounds_by_default(self) -> None:
        self.assertEqual(as_float(1.23456), 1.2346)
        self.assertIsNone(as_float("not-a-number"))

    def test_as_float_no_rounding_when_places_none(self) -> None:
        self.assertEqual(as_float(1.23456, places=None), 1.23456)

    def test_as_percentage_two_decimals(self) -> None:
        self.assertEqual(as_percentage(33.3333), 33.33)
        self.assertEqual(as_percentage("50.005"), 50.01)


if __name__ == "__main__":
    unittest.main()
