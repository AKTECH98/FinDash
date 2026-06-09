import unittest

import pandas as pd

from services.ingestion.loaders.cams.transactions import map_wbr2_dataframe


class TransactionLoaderTests(unittest.TestCase):
    def test_maps_exit_load_with_four_decimal_places(self) -> None:
        df = pd.DataFrame(
            [
                {
                    "amc_code": "AMC1",
                    "folio_no": "F1",
                    "prodcode": "P1",
                    "trxnno": "TXN1",
                    "units": 10.123456,
                    "load": 1.234567,
                    "traddate": "19/05/2026",
                    "rep_date": "19/05/2026",
                }
            ]
        )
        rows = map_wbr2_dataframe(df)
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0].exit_load, 1.2346)
        self.assertEqual(rows[0].units, 10.1235)
        self.assertEqual(rows[0].trade_date, "2026-05-19")
        self.assertEqual(rows[0].report_date, "2026-05-19")


if __name__ == "__main__":
    unittest.main()
