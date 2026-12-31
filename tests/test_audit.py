import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from payout_reconciler_lite import parse_dec, run_lite

ROOT = Path(__file__).resolve().parent.parent
HDR = "id,Created (UTC),Type,Amount,Fee,Net,Currency,Payout_ID,Description\n"


def write(tmp, name, text, encoding="utf-8"):
    p = Path(tmp) / name
    p.write_bytes(text.encode(encoding) if isinstance(text, str) else text)
    return p


class AuditTests(unittest.TestCase):
    def test_dispute_reversal_offsets_dispute(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = write(tmp, "s.csv", HDR +
                      "a,2026-01-09,dispute,-30.00,15.00,-45.00,USD,po_1,Dispute\n"
                      "b,2026-01-10,dispute_reversal,30.00,0.00,30.00,USD,po_1,Won\n")
            r = run_lite(p)
            self.assertEqual(r["refunds"], 0.0)
            self.assertEqual(r["sales_count"], 0)
            self.assertEqual(r["net_revenue"], -15.0)

    def test_reporting_category_splits_adjustments(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = write(tmp, "s.csv", "id,Type,Amount,Fee,Net,Currency,Created (UTC),reporting_category\n"
                      "a,charge,100,3.20,96.80,usd,2026-01-05,charge\n"
                      "b,adjustment,-30,15,-45,usd,2026-01-09,dispute\n"
                      "c,adjustment,30,-15,45,usd,2026-01-20,dispute_reversal\n"
                      "d,adjustment,20,0,20,usd,2026-01-21,refund_failure\n"
                      "e,refund,-20,0,-20,usd,2026-01-08,refund\n")
            r = run_lite(p)
            self.assertEqual(r["sales_count"], 1)
            self.assertEqual(r["gross_sales"], 100.0)
            # -30 dispute -20 refund +30 won dispute +20 failed refund = 0
            self.assertEqual(r["refunds"], 0.0)
            # fee returned on the won dispute reduces fees
            self.assertEqual(r["total_fees"], 3.2)

    def test_refund_failure_is_not_a_refund(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = write(tmp, "s.csv", "Type,Amount,Fee,Net,Payout_ID\nrefund,-20,0,-20,po_1\nrefund_failure,20,0,20,po_1\n")
            r = run_lite(p)
            self.assertEqual(r["refunds"], 0.0)

    def test_stripe_fees_count_as_fees_not_refunds(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = write(tmp, "s.csv", HDR +
                      "a,2026-01-05,charge,100.00,3.20,96.80,USD,po_1,Sale\n"
                      "b,2026-01-31,stripe_fee,-2.00,0.00,-2.00,USD,po_1,Billing\n")
            r = run_lite(p)
            self.assertEqual(r["refunds"], 0.0)
            self.assertEqual(r["refunds_count"], 0)
            self.assertEqual(r["total_fees"], 5.2)
            self.assertEqual(r["net_revenue"], 94.8)

    def test_topups_reserves_transfers_are_not_sales_or_refunds(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = write(tmp, "s.csv", HDR +
                      "a,2026-01-05,charge,100.00,3.20,96.80,USD,po_1,Sale\n"
                      "b,2026-01-06,topup,200.00,0.00,200.00,USD,,Topup\n"
                      "c,2026-01-06,transfer,-40.00,0.00,-40.00,USD,,Transfer\n"
                      "d,2026-01-07,reserve_transaction,-10.00,0.00,-10.00,USD,po_1,Reserve\n"
                      "e,2026-01-08,payout_reversal,50.00,0.00,50.00,USD,po_1,Reversal\n")
            r = run_lite(p, None)
            self.assertEqual(r["sales_count"], 1)
            self.assertEqual(r["gross_sales"], 100.0)
            self.assertEqual(r["refunds"], 0.0)
            self.assertEqual(r["other_balance_movements"], 150.0)

    def test_itemized_payout_export_columns(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = write(tmp, "itemized.csv",
                      "automatic_payout_id,balance_transaction_id,created,currency,gross,fee,net,reporting_category,description\n"
                      "po_1,txn_1,2026-01-05 14:22:00,usd,100.00,3.20,96.80,charge,Sale\n"
                      "po_1,txn_2,2026-01-07 10:00:00,usd,-20.00,0.00,-20.00,refund,Refund\n"
                      "po_1,txn_3,2026-01-09 10:00:00,usd,-30.00,15.00,-45.00,dispute,Dispute\n"
                      "po_1,txn_4,2026-01-10 10:00:00,usd,30.00,-15.00,45.00,dispute_reversal,Won\n")
            bank = write(tmp, "bank.csv", "deposit_date,reference,amount\n2026-01-14,po_1,76.80\n")
            r = run_lite(p, bank)
            self.assertEqual(r["gross_sales"], 100.0)
            self.assertEqual(r["refunds"], -20.0)
            self.assertEqual(r["total_fees"], 3.2)
            self.assertEqual(r["bank_reconciliation"][0]["status"], "MATCHED")

    def test_untyped_negative_is_refund(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = write(tmp, "s.csv", "Type,Amount,Fee,Net\n,-7,0,-7\n,10,1,9\n")
            r = run_lite(p)
            self.assertEqual(r["refunds"], -7.0)
            self.assertEqual(r["sales_count"], 1)

    def test_partial_refund(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = write(tmp, "s.csv", HDR + "a,2026-01-05,charge,100,3.20,96.80,USD,po_1,x\nb,2026-01-06,refund,-25.50,0,-25.50,USD,po_1,x\n")
            r = run_lite(p)
            self.assertEqual(r["refunds"], -25.5)
            self.assertEqual(r["net_revenue"], 71.3)

    def test_number_formats(self):
        self.assertEqual(parse_dec("(20.00)"), -20)
        self.assertEqual(parse_dec("$1,234.56"), parse_dec("1234.56"))
        self.assertEqual(parse_dec("1.234,56"), parse_dec("1234.56"))
        self.assertEqual(parse_dec("10,50"), parse_dec("10.50"))
        self.assertEqual(parse_dec("0,50"), parse_dec("0.50"))
        self.assertEqual(parse_dec("1,234"), parse_dec("1234"))
        self.assertEqual(parse_dec("-79.00"), -79)

    def test_semicolon_and_encodings(self):
        with tempfile.TemporaryDirectory() as tmp:
            semi = write(tmp, "semi.csv", "Type;Amount;Fee;Net;Payout_ID\ncharge;10,00;0,50;9,50;po_1\n")
            self.assertEqual(run_lite(semi)["gross_sales"], 10.0)
            self.assertEqual(run_lite(semi)["total_fees"], 0.5)
            text = "Type,Amount,Fee,Net,Payout_ID,Description\ncharge,10,0.5,9.5,po_1,Café\n"
            cp = write(tmp, "cp.csv", text.encode("cp1252"))
            self.assertEqual(run_lite(cp)["gross_sales"], 10.0)
            u16 = write(tmp, "u16.csv", text.encode("utf-16"))
            self.assertEqual(run_lite(u16)["gross_sales"], 10.0)
            bom = write(tmp, "bom.csv", b"\xef\xbb\xbf" + text.encode("utf-8"))
            self.assertEqual(run_lite(bom)["gross_sales"], 10.0)

    def test_multi_currency_warns(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = write(tmp, "s.csv", HDR + "a,2026-01-05,charge,100,3,97,USD,po_1,x\nb,2026-01-06,charge,50,2,48,EUR,po_2,x\n")
            r = run_lite(p)
            self.assertIn("warning", r)
            self.assertEqual(r["by_currency"]["EUR"]["gross_sales"], 50.0)
            single = run_lite(ROOT / "sample_stripe.csv")
            self.assertNotIn("warning", single)

    def test_split_bank_deposit_rows_are_summed(self):
        with tempfile.TemporaryDirectory() as tmp:
            bank = write(tmp, "b.csv", "deposit_date,reference,amount\n2026-01-14,po_jan_01,100.00\n2026-01-15,po_jan_01,41.79\n")
            r = run_lite(ROOT / "sample_stripe.csv", bank)
            st = {x["payout_id"]: x["status"] for x in r["bank_reconciliation"]}
            self.assertEqual(st["po_jan_01"], "MATCHED")

    def test_empty_file_and_missing_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = write(tmp, "e.csv", "Type,Amount,Fee,Net\n")
            self.assertEqual(run_lite(p)["net_revenue"], 0.0)
            out = subprocess.run([sys.executable, str(ROOT / "payout_reconciler_lite.py"), "--csv", str(Path(tmp) / "nope.csv")],
                                 capture_output=True, text=True)
            self.assertEqual(out.returncode, 1)
            self.assertNotIn("Traceback", out.stderr)

    def test_negative_fee_column_is_absolute_for_charges_and_refunds(self):
        cases = [
            ("charge,100.00,-3.00,", 3.0, 97.0),
            ("charge,100.00,-3.00,97.00", 3.0, 97.0),
            ("charge,100.00,3.00,", 3.0, 97.0),
            ("refund,-20.00,-2.00,", 2.0, -22.0),
            ("refund,-20.00,2.00,", 2.0, -22.0),
            # Separately billed Stripe fees: the amount carries the sign.
            ("stripe_fee,-2.00,0.00,-2.00", 2.0, -2.0),
            ("stripe_fx_fee,-1.50,,-1.50", 1.5, -1.5),
            ("stripe_fee,2.00,0.00,2.00", -2.0, 2.0),
            ("stripe_fee,0.00,-2.00,", 2.0, -2.0),
            # A negative fee on a reversal is a returned fee.
            ("dispute_reversal,30.00,-15.00,", -15.0, 45.0),
            ("refund_failure,20.00,-1.00,", -1.0, 21.0),
        ]
        with tempfile.TemporaryDirectory() as tmp:
            for row, fees, net in cases:
                with self.subTest(row=row):
                    p = write(tmp, "s.csv", "Type,Amount,Fee,Net,Currency,Payout_ID\n" + row + ",USD,po_1\n")
                    r = run_lite(p)
                    self.assertEqual(r["total_fees"], fees)
                    self.assertEqual(r["net_revenue"], net)
                    if row.startswith("stripe_"):
                        self.assertEqual(r["sales_count"], 0)
                        self.assertEqual(r["refunds_count"], 0)
                        self.assertEqual(r["refunds"], 0.0)

    def test_totals_reconcile(self):
        r = run_lite(ROOT / "sample_stripe.csv")
        self.assertAlmostEqual(r["gross_sales"] + r["refunds"] - r["total_fees"], r["net_revenue"], places=2)


if __name__ == "__main__":
    unittest.main()
