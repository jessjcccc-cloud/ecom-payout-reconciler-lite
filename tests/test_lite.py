import unittest
from pathlib import Path
from payout_reconciler_lite import run_lite

class TestLite(unittest.TestCase):
    def test_sample(self):
        root = Path(__file__).resolve().parent.parent
        res = run_lite(root / "sample_stripe.csv", root / "sample_bank.csv")
        self.assertEqual(res["sales_count"], 3)
        self.assertEqual(res["refunds_count"], 1)
        self.assertAlmostEqual(res["net_revenue"], 431.82)
        st = {r["payout_id"]: r["status"] for r in res["bank_reconciliation"]}
        self.assertEqual(st["po_jan_01"], "MATCHED")
        self.assertEqual(st["po_feb_01"], "VARIANCE")

if __name__ == "__main__":
    unittest.main()
