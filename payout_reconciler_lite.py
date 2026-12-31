#!/usr/bin/env python3
"""E-Commerce Payout Reconciler Lite — Free 100% Offline Stripe/Generic CSV Fee & Bank Matcher.

Zero third-party dependencies (Python 3.8+ standard library only).
Full Pro Suite (5 platforms + FX + 7-sheet Excel + Offline HTML Dashboard):
https://jess-dev-tools.myshoppex.io
"""

from __future__ import annotations

import argparse
import csv
import json
import re
import sys
from collections import defaultdict
from decimal import Decimal, InvalidOperation
from pathlib import Path

Q2 = Decimal("0.01")


def parse_dec(v: object) -> Decimal:
    s = re.sub(r"[^0-9.\-]", "", str(v or "").strip())
    if not s or s in ("-", ".", "-."):
        return Decimal("0")
    try:
        return Decimal(s)
    except InvalidOperation:
        return Decimal("0")


def run_lite(csv_path: Path, bank_path: Path | None = None) -> dict:
    gross = fees = refunds = net = Decimal("0")
    sales_n = refunds_n = 0
    payouts = defaultdict(lambda: Decimal("0"))

    with csv_path.open("r", encoding="utf-8-sig", newline="") as f:
        for raw in csv.DictReader(f):
            row = {k.strip().lower(): (v or "").strip() for k, v in raw.items() if k}
            if not any(row.values()):
                continue
            ty = (row.get("type") or "charge").lower()
            # Transfer rows move money between the processor and the bank.
            # They are neither sales nor refunds; the related transactions
            # already describe the payout and must not be counted twice.
            if ty in ("payout", "payout_cancel", "payout_failure"):
                continue
            amt = parse_dec(row.get("amount") or row.get("gross"))
            fee = abs(parse_dec(row.get("fee")))
            n = parse_dec(row.get("net")) if row.get("net") else (amt - fee)
            pid = row.get("payout_id") or row.get("payout id") or ""
            if any(k in ty for k in ("refund", "dispute", "chargeback")) or amt < 0:
                refunds_n += 1
                refunds += -abs(amt)
            else:
                sales_n += 1
                gross += amt
            fees += fee
            net += n
            if pid:
                payouts[pid] += n

    eff_fee = ((fees / gross) * Decimal("100")).quantize(Q2) if gross > 0 else Decimal("0.00")
    recon = []
    if bank_path and bank_path.exists():
        bank_map = {}
        with bank_path.open("r", encoding="utf-8-sig", newline="") as f:
            for raw in csv.DictReader(f):
                row = {k.strip().lower(): (v or "").strip() for k, v in raw.items() if k}
                ref = row.get("reference") or row.get("payout_id") or ""
                if ref:
                    bank_map[ref] = parse_dec(row.get("amount"))
        for pid, exp in sorted(payouts.items()):
            exp = exp.quantize(Q2)
            if pid in bank_map:
                ba = bank_map[pid].quantize(Q2)
                var = (ba - exp).quantize(Q2)
                st = "MATCHED" if abs(var) <= Decimal("0.05") else "VARIANCE"
                recon.append({"payout_id": pid, "expected": float(exp), "bank": float(ba), "variance": float(var), "status": st})
            else:
                recon.append({"payout_id": pid, "expected": float(exp), "bank": 0.0, "variance": float(-exp), "status": "MISSING_IN_BANK"})

    return {
        "sales_count": sales_n, "refunds_count": refunds_n,
        "gross_sales": float(gross.quantize(Q2)), "total_fees": float(fees.quantize(Q2)),
        "refunds": float(refunds.quantize(Q2)), "net_revenue": float(net.quantize(Q2)),
        "effective_fee_pct": float(eff_fee), "bank_reconciliation": recon,
    }


def main() -> int:
    p = argparse.ArgumentParser(description="Free 100% offline Stripe/Generic payout & bank fee reconciler (Lite)")
    p.add_argument("--csv", required=True, help="Stripe or generic payout CSV")
    p.add_argument("--bank", default=None, help="Optional bank deposits CSV (columns: reference, amount)")
    p.add_argument("--json", action="store_true", help="Output JSON")
    args = p.parse_args()
    res = run_lite(Path(args.csv), Path(args.bank) if args.bank else None)
    if args.json:
        print(json.dumps(res, indent=2))
        return 0
    print("=== E-Commerce Payout Reconciler Lite ===")
    print(f"Sales:              {res['sales_count']}  |  Refunds/Disputes: {res['refunds_count']}")
    print(f"Gross Sales:        ${res['gross_sales']:,.2f}")
    print(f"Total Fees:         ${res['total_fees']:,.2f} ({res['effective_fee_pct']:.2f}%)")
    print(f"Refunds/Disputes:   ${res['refunds']:,.2f}")
    print(f"Net Revenue:        ${res['net_revenue']:,.2f}")
    if res["bank_reconciliation"]:
        print("\nBank Payout Matching:")
        for r in res["bank_reconciliation"]:
            print(f"  [{r['status']:15s}] {r['payout_id']:16s} expected=${r['expected']:,.2f} bank=${r['bank']:,.2f} var=${r['variance']:,.2f}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
