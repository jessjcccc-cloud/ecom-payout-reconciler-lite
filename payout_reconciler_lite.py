#!/usr/bin/env python3
"""E-Commerce Payout Reconciler Lite — Free 100% Offline Stripe/Generic CSV Fee & Bank Matcher.

Zero third-party dependencies (Python 3.8+ standard library only).
Full Pro Suite (5 platforms + FX + 7-sheet Excel + Offline HTML Dashboard):
https://jess-dev-tools.myshoppex.io
"""

from __future__ import annotations

import argparse
import csv
import io
import json
import re
import sys
from collections import defaultdict
from decimal import Decimal, InvalidOperation
from pathlib import Path

Q2 = Decimal("0.01")

# Stripe rows that move money between Stripe and the bank (or reverse that move).
PAYOUT_TYPES = {"payout", "payout_cancel", "payout_failure", "payout_reversal"}
# Stripe fees billed separately from a charge. The fee is the row amount itself.
FEE_TYPES = {"stripe_fee", "stripe_fx_fee", "tax_fee", "fee", "network_cost"}
DISPUTE_TYPES = {"dispute", "chargeback", "adjustment_dispute"}
DISPUTE_REVERSAL_TYPES = {"dispute_reversal", "chargeback_reversal"}
REFUND_TYPES = {
    "refund", "payment_refund", "payment_failure_refund", "payment_reversal",
    "partial_capture_reversal",
}
REFUND_REVERSAL_TYPES = {"refund_failure"}
# Balance movements that are neither sales, refunds nor fees. Their net still
# belongs to the payout they are part of, so bank matching stays correct.
OTHER_TYPES = {
    "topup", "topup_reversal", "transfer", "transfer_cancel", "transfer_failure",
    "transfer_refund", "transfer_reversal", "recipient_transfer",
    "recipient_transfer_cancel", "recipient_transfer_failure",
    "reserve_transaction", "reserved_funds", "reserve_hold", "reserve_release",
    "connect_reserved_funds", "risk_reserved_funds",
    "payment_network_reserve_hold", "payment_network_reserve_release",
    "payout_minimum_balance_hold", "payout_minimum_balance_release",
    "advance", "advance_funding", "currency_conversion",
    "balance_transfer_inbound", "balance_transfer_outbound",
    "contribution", "climate_order_purchase", "climate_order_refund",
    "anticipation_repayment", "connect_collection_transfer",
}


def parse_dec(v: object) -> Decimal:
    """Parse money text: $ signs, thousands separators, decimal commas, (negatives)."""
    s = str(v if v is not None else "").strip()
    if not s:
        return Decimal("0")
    neg = False
    if s.startswith("(") and s.endswith(")"):
        neg = True
        s = s[1:-1]
    if s.endswith("-"):  # trailing minus, e.g. "20.00-"
        neg = True
        s = s[:-1]
    s = re.sub(r"[^0-9.,\-]", "", s)
    if "-" in s:
        neg = True
        s = s.replace("-", "")
    if "," in s and "." in s:
        if s.rfind(",") > s.rfind("."):  # 1.234,56
            s = s.replace(".", "").replace(",", ".")
        else:  # 1,234.56
            s = s.replace(",", "")
    elif "," in s:
        parts = s.split(",")
        if len(parts) == 2 and len(parts[1]) in (1, 2) and parts[0] != "":
            s = parts[0] + "." + parts[1]  # decimal comma: 10,50
        else:
            s = s.replace(",", "")  # thousands: 1,234 or 1,234,567
    if not s or s == ".":
        return Decimal("0")
    try:
        d = Decimal(s)
    except InvalidOperation:
        return Decimal("0")
    return -d if neg else d


def read_csv_rows(path: Path) -> list[dict]:
    """Read a CSV with UTF-8/UTF-16/Windows encodings and comma, semicolon or tab delimiters."""
    data = path.read_bytes()
    text = None
    if data.startswith((b"\xff\xfe", b"\xfe\xff")):
        text = data.decode("utf-16")
    else:
        for enc in ("utf-8-sig", "cp1252"):
            try:
                text = data.decode(enc)
                break
            except UnicodeDecodeError:
                continue
    if text is None:
        text = data.decode("utf-8", errors="replace")
    first = next((ln for ln in text.splitlines() if ln.strip()), "")
    delim = max(",;\t", key=first.count)
    rows = []
    for raw in csv.DictReader(io.StringIO(text), delimiter=delim):
        row = {}
        for k, v in raw.items():
            if k is None:
                continue
            if isinstance(v, list):
                v = " ".join(v)
            row[k.strip().lower()] = (v or "").strip()
        rows.append(row)
    return rows


def _first(row: dict, *keys: str) -> str:
    for k in keys:
        if row.get(k):
            return row[k]
    return ""


def classify(row: dict, amt: Decimal) -> str:
    """Return one of: payout, fee, dispute, dispute_reversal, refund, refund_reversal, other, sale."""
    ty = (row.get("type") or "").strip().lower()
    rc = (row.get("reporting_category") or "").strip().lower()
    # reporting_category splits adjustments into disputes, dispute reversals and failed refunds.
    label = rc or ty
    labels = {x for x in (ty, rc) if x}
    if labels & PAYOUT_TYPES:
        return "payout"
    if label in FEE_TYPES or ty in FEE_TYPES:
        return "fee"
    if label in DISPUTE_REVERSAL_TYPES:
        return "dispute_reversal"
    if label in DISPUTE_TYPES or "chargeback" in label:
        return "dispute"
    if label in REFUND_REVERSAL_TYPES:
        return "refund_reversal"
    if label in REFUND_TYPES or "refund" in label:
        return "refund"
    if label in OTHER_TYPES or ty in OTHER_TYPES:
        return "other"
    if label == "adjustment" or ty == "adjustment":
        # Without a reporting category, a positive adjustment is most often a
        # failed refund or a won dispute; a negative one is a deduction.
        return "refund_reversal" if amt > 0 else "refund"
    if not label:
        return "refund" if amt < 0 else "sale"
    if amt < 0:
        return "refund"
    return "sale"


def run_lite(csv_path: Path, bank_path: Path | None = None) -> dict:
    gross = fees = refunds = net = other = Decimal("0")
    sales_n = refunds_n = 0
    payouts: dict = defaultdict(lambda: Decimal("0"))
    payout_ccy: dict = {}
    currencies: set = set()
    by_ccy: dict = defaultdict(lambda: {"gross_sales": Decimal("0"), "total_fees": Decimal("0"),
                                        "refunds": Decimal("0"), "net_revenue": Decimal("0")})

    for row in read_csv_rows(csv_path):
        if not any(row.values()):
            continue
        amt = parse_dec(_first(row, "amount", "gross"))
        kind = classify(row, amt)
        if kind == "payout":
            continue
        fee_raw = row.get("fee") or ""
        fee = parse_dec(fee_raw)
        returned_fee = kind in ("dispute_reversal", "refund_reversal") and fee < 0
        if not returned_fee:
            fee = abs(fee)
        if kind == "fee" and fee == 0:
            fee = -amt  # separately billed Stripe fee: the amount itself is the fee
        n = parse_dec(row.get("net")) if row.get("net") else (amt - fee)
        ccy = (row.get("currency") or "").upper()
        if ccy:
            currencies.add(ccy)
        bucket = by_ccy[ccy or "UNKNOWN"]
        pid = _first(row, "payout_id", "payout id", "automatic_payout_id", "automatic payout id")

        if kind == "sale":
            sales_n += 1
            gross += amt
            bucket["gross_sales"] += amt
        elif kind in ("refund", "dispute"):
            refunds_n += 1
            refunds += -abs(amt)
            bucket["refunds"] += -abs(amt)
        elif kind in ("refund_reversal", "dispute_reversal"):
            refunds += abs(amt)
            bucket["refunds"] += abs(amt)
        elif kind == "other":
            other += n
        fees += fee
        net += n
        bucket["total_fees"] += fee
        bucket["net_revenue"] += n
        if pid:
            payouts[pid] += n
            if ccy:
                payout_ccy.setdefault(pid, set()).add(ccy)

    eff_fee = ((fees / gross) * Decimal("100")).quantize(Q2) if gross > 0 else Decimal("0.00")
    recon = []
    if bank_path and bank_path.exists():
        bank_map: dict = {}
        for row in read_csv_rows(bank_path):
            ref = _first(row, "reference", "payout_id", "payout id")
            if ref:
                bank_map.setdefault(ref, Decimal("0"))
                bank_map[ref] += parse_dec(row.get("amount") or row.get("credit"))
        for pid, exp in sorted(payouts.items()):
            exp = exp.quantize(Q2)
            if pid in bank_map:
                ba = bank_map[pid].quantize(Q2)
                var = (ba - exp).quantize(Q2)
                st = "MATCHED" if abs(var) <= Decimal("0.05") else "VARIANCE"
                recon.append({"payout_id": pid, "expected": float(exp), "bank": float(ba), "variance": float(var), "status": st})
            else:
                recon.append({"payout_id": pid, "expected": float(exp), "bank": 0.0, "variance": float(-exp), "status": "MISSING_IN_BANK"})

    result = {
        "sales_count": sales_n, "refunds_count": refunds_n,
        "gross_sales": float(gross.quantize(Q2)), "total_fees": float(fees.quantize(Q2)),
        "refunds": float(refunds.quantize(Q2)), "net_revenue": float(net.quantize(Q2)),
        "effective_fee_pct": float(eff_fee), "bank_reconciliation": recon,
    }
    if other:
        result["other_balance_movements"] = float(other.quantize(Q2))
    if currencies:
        result["currencies"] = sorted(currencies)
    if len(currencies) > 1:
        result["by_currency"] = {
            c: {k: float(v.quantize(Q2)) for k, v in vals.items()} for c, vals in sorted(by_ccy.items())
        }
        result["warning"] = (
            "Multiple currencies found (" + ", ".join(sorted(currencies))
            + "). Totals above add different currencies together and are not meaningful; use by_currency."
        )
    return result


def main() -> int:
    p = argparse.ArgumentParser(description="Free 100% offline Stripe/Generic payout & bank fee reconciler (Lite)")
    p.add_argument("--csv", required=True, help="Stripe balance history, itemized payout reconciliation, or generic payout CSV")
    p.add_argument("--bank", default=None, help="Optional bank deposits CSV (columns: reference, amount)")
    p.add_argument("--json", action="store_true", help="Output JSON")
    args = p.parse_args()
    csv_path = Path(args.csv)
    if not csv_path.exists():
        print(f"[ERROR] CSV not found: {csv_path}", file=sys.stderr)
        return 1
    res = run_lite(csv_path, Path(args.bank) if args.bank else None)
    if args.json:
        print(json.dumps(res, indent=2))
        return 0
    print("=== E-Commerce Payout Reconciler Lite ===")
    print(f"Sales:              {res['sales_count']}  |  Refunds/Disputes: {res['refunds_count']}")
    print(f"Gross Sales:        ${res['gross_sales']:,.2f}")
    print(f"Total Fees:         ${res['total_fees']:,.2f} ({res['effective_fee_pct']:.2f}%)")
    print(f"Refunds/Disputes:   ${res['refunds']:,.2f}")
    print(f"Net Revenue:        ${res['net_revenue']:,.2f}")
    if "other_balance_movements" in res:
        print(f"Other movements:    ${res['other_balance_movements']:,.2f} (top-ups, reserves, transfers; included in net)")
    if "warning" in res:
        print(f"WARNING: {res['warning']}")
        for c, vals in res["by_currency"].items():
            print(f"  {c}: gross={vals['gross_sales']:,.2f} fees={vals['total_fees']:,.2f} refunds={vals['refunds']:,.2f} net={vals['net_revenue']:,.2f}")
    if res["bank_reconciliation"]:
        print("\nBank Payout Matching:")
        for r in res["bank_reconciliation"]:
            print(f"  [{r['status']:15s}] {r['payout_id']:16s} expected=${r['expected']:,.2f} bank=${r['bank']:,.2f} var=${r['variance']:,.2f}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
