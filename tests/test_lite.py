import tempfile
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

    def test_payout_transfer_rows_do_not_change_totals(self):
        root = Path(__file__).resolve().parent.parent
        sample = root / "sample_stripe.csv"
        bank = root / "sample_bank.csv"
        expected = run_lite(sample, bank)
        extra_rows = [
            "txn_p1,2026-01-13,payout,-141.79,0.00,-141.79,USD,po_jan_01,Payout",
            "txn_p2,2026-01-14,payout,-141.79,2.00,-143.79,USD,,Unlinked payout",
            "txn_p3,2026-01-15,payout_failure,141.79,0.00,141.79,USD,po_jan_01,Failed payout",
            "txn_p4,2026-01-16,payout_cancel,141.79,0.00,141.79,USD,po_cancel,Cancelled payout",
            "txn_p5,2026-01-17, PAYOUT ,-100.00,0.00,-100.00,USD,po_only,Payout only",
        ]
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "export.csv"
            path.write_text(sample.read_text().rstrip() + "\n" + "\n".join(extra_rows) + "\n", encoding="utf-8")
            self.assertEqual(run_lite(path, bank), expected)

    def test_real_disputes_and_other_negative_amounts_remain(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "export.csv"
            path.write_text(
                "Type,Amount,Fee,Net,Payout_ID\n"
                "charge,100,3,97,po_1\n"
                "refund,-20,0,-20,po_1\n"
                "dispute,-10,0,-10,po_1\n"
                ",-5,0,-5,po_1\n"
                "payout,-62,0,-62,po_1\n",
                encoding="utf-8",
            )
            res = run_lite(path)
            self.assertEqual(res["sales_count"], 1)
            self.assertEqual(res["refunds_count"], 3)
            self.assertEqual(res["refunds"], -35.0)
            self.assertEqual(res["net_revenue"], 62.0)

if __name__ == "__main__":
    unittest.main()
