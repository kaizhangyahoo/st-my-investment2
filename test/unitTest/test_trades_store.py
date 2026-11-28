"""P6: `TradesStore` persists per-user statements across replicas when `TRADES_STATE_DIR` is set."""
import io
import os
import tempfile
import unittest
from unittest.mock import patch

import pandas as pd

from backend.app.core.config import settings
from backend.app.stores.trades import TradesStore

TRADE_CSV = b"Market,Quantity,Date\nApple Inc,10,2024-01-02\n"
TRANS_CSV = b"TextDate,Summary,PL Amount,CurrencyIsoCode\n01/04/19,Cash In,5000.00,GBP\n"


class TestTradesStorePersistence(unittest.TestCase):
    def setUp(self):
        self.tmpdir = tempfile.mkdtemp(prefix="verify_trades_store_")
        patcher = patch.object(settings, "TRADES_STATE_DIR", self.tmpdir)
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_upload_in_replica_a_is_visible_in_replica_b(self):
        replica_a = TradesStore()
        replica_b = TradesStore()

        df = pd.read_csv(io.BytesIO(TRADE_CSV))
        replica_a.set_manual_upload("user-1", True)
        replica_a.save_trade("user-1", df, "TradeHistory-QX2B3.csv", raw_csv=TRADE_CSV)

        loaded_df, filename = replica_b.get_trade("user-1")
        self.assertEqual(filename, "TradeHistory-QX2B3.csv")
        self.assertIsNotNone(loaded_df)
        self.assertEqual(len(loaded_df), 1)
        self.assertTrue(replica_b.is_manual_upload("user-1"))

    def test_newer_upload_invalidates_other_replicas_cached_dataframe(self):
        replica_a = TradesStore()
        replica_b = TradesStore()

        replica_a.save_trade(
            "user-1", pd.read_csv(io.BytesIO(TRADE_CSV)), "first.csv", raw_csv=TRADE_CSV
        )
        df_first, _ = replica_b.get_trade("user-1")
        self.assertEqual(len(df_first), 1)

        newer_csv = b"Market,Quantity,Date\nApple Inc,10,2024-01-02\nMicrosoft,5,2024-01-03\n"
        replica_a.save_trade(
            "user-1", pd.read_csv(io.BytesIO(newer_csv)), "second.csv", raw_csv=newer_csv
        )
        df_second, filename = replica_b.get_trade("user-1")
        self.assertEqual(filename, "second.csv")
        self.assertEqual(len(df_second), 2)

    def test_clear_trade_and_reset_remove_persisted_files(self):
        replica_a = TradesStore()
        replica_b = TradesStore()

        replica_a.set_manual_upload("user-1", True)
        replica_a.save_trade(
            "user-1", pd.read_csv(io.BytesIO(TRADE_CSV)), "t.csv", raw_csv=TRADE_CSV
        )
        replica_a.save_transaction(
            "user-1", pd.read_csv(io.BytesIO(TRANS_CSV)), "tx.csv", raw_csv=TRANS_CSV
        )
        replica_a.clear_trade("user-1")

        df, filename = replica_b.get_trade("user-1")
        self.assertIsNone(df)
        self.assertIsNone(filename)
        self.assertTrue(replica_b.has_transaction("user-1"))

        replica_a.reset("user-1")
        self.assertFalse(replica_b.has_transaction("user-1"))
        self.assertFalse(replica_b.is_manual_upload("user-1"))
        self.assertEqual(os.listdir(self.tmpdir), [])


if __name__ == "__main__":
    unittest.main()
