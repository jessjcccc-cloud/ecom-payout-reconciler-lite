# E-Commerce Payout Reconciler Lite

Free, 100% local & offline Python CLI that reads a **Stripe** or generic payout CSV, computes exact `Decimal` **Gross Sales**, **Effective Fee %**, **Refunds**, and **Net Revenue**, and matches payouts against your **Bank Deposits CSV** to flag short-pays and missing deposits.

- **Zero dependencies** — Python 3.8+ standard library only
- **100% offline & private** — never upload your sales or bank history to a third-party SaaS
- **JSON output** (`--json`) for scripting and bookkeeping pipelines

## Quick Start

```bash
git clone https://github.com/jessjcccc-cloud/ecom-payout-reconciler-lite.git
cd ecom-payout-reconciler-lite
python3 payout_reconciler_lite.py --csv sample_stripe.csv --bank sample_bank.csv
```

## Stripe payout rows

Rows whose `Type` or `reporting_category` is `payout`, `payout_cancel`, `payout_failure` or `payout_reversal` are excluded from sales, refunds, fees, net revenue, and payout totals. These rows record transfers between Stripe and your bank. Include the underlying charges, refunds, and disputes, with their `Payout_ID`, to reconcile each payout against the bank deposits file.

## How rows are classified

- **Stripe itemized payout reconciliation exports** are supported: `gross`, `reporting_category`, `balance_transaction_id` and `automatic_payout_id` are read as well as `Amount`, `Type` and `Payout_ID`.
- When a `reporting_category` column is present it decides the category, because Stripe records disputes, won disputes and failed refunds as `Type` = `adjustment`.
- **Refunds and disputes**: `refund`, `payment_refund`, `payment_failure_refund`, `payment_reversal`, `dispute` and chargebacks. A row with no type and a negative amount is counted as a refund.
- **Reversals**: `dispute_reversal` and `refund_failure` return money, so they reduce Refunds/Disputes instead of adding sales. A negative fee on these rows is a returned fee and reduces Total Fees.
- **Stripe fees billed separately** (`stripe_fee`, `stripe_fx_fee`, `tax_fee`) are added to Total Fees, not to refunds.
- **Other balance movements** (`topup`, `transfer`, reserves, and similar) are not sales or refunds. Their net is still included in Net Revenue and in the payout total, and is listed separately as Other movements.
- **Partial refunds** are counted at the refunded amount.
- Files may be UTF-8 (with or without BOM), UTF-16 or Windows-1252, and comma, semicolon or tab separated. Thousands separators, decimal commas and `(negative)` amounts are understood.
- If the file mixes currencies, the totals add them together; the tool prints a warning and a per-currency breakdown. There is no FX conversion.
- Several bank rows with the same `reference` are added together before matching.

## Lite vs. Full Pro Suite ($21 One-Time)

| Feature | Free Lite (This Repo) | Full Pro Suite ($21) |
| --- | :---: | :---: |
| Stripe / Generic CSV | Yes | Yes |
| **Shopify, Etsy, PayPal & Gumroad Auto-Detection** | — | Yes |
| **Multi-Currency FX Normalization (`fx_rates.csv`)** | — | Yes |
| **Automatic Overlap Deduplication** | — | Yes |
| **7-Sheet Styled Bookkeeping Excel Workbook (`.xlsx`)** | — | Yes |
| **Offline Interactive HTML Dashboard + Charts** | — | Yes |
| **Double-Click Windows & macOS Launchers** | — | Yes |

Get the **Full Pro Suite** (one-time payment, lifetime offline use, instant ZIP download, no KYC):
**[https://jess-dev-tools.myshoppex.io](https://jess-dev-tools.myshoppex.io)**

## Need Faster Entry or Full-Store Coverage?

| Tier | What You Get | Price (One-Time) | Link |
| --- | --- | --- | --- |
| **Shopify & Stripe Fee Quick Calculator** | Pure Python stdlib net-profit & fee discrepancy auditor | $9 | [Get on Shoppex](https://jess-dev-tools.myshoppex.io/product/shopify-stripe-fee-quick-calculator-csv-auditor-v1-0-offline) |
| **E-Com Payout & Net-Profit Pro Suite** | Shopify, Stripe, Etsy, PayPal & Gumroad auto-detection + FX + 7-sheet Excel | $21 | [Get on Shoppex](https://jess-dev-tools.myshoppex.io/product/e-commerce-payout-fee-net-profit-reconciliation-suite-v1-0) |
| **n8n 2-in-1 Finance & E-Com Ops Bundle** | 5 self-hosted n8n production workflow templates (Value $78, Save 37%) | $49 | [Get on Shoppex](https://jess-dev-tools.myshoppex.io/product/n8n-2-in-1-complete-finance-e-commerce-ops-bundle-v1-0-5-production-templates-49-value-78-save-37) |
| **All-Access Complete Mega Bundle v2.0** | Every offline suite + n8n + AI Coding + Shorts + 1099-DA/DAC8 (Value $397, Save 68%) | $129 | [Get on Shoppex](https://jess-dev-tools.myshoppex.io/product/all-access-complete-mega-bundle-v2-0-every-offline-tool-n8n-workflow-129-value-397-save-68) |








> Selling live on Whatnot too? The free [Whatnot Fee & Live Break Profit Calculator](https://jessjcccc-cloud.github.io/whatnot-fee-calculator/) estimates 2026 tiered commission, processing fees and per-spot break-even in your browser.
