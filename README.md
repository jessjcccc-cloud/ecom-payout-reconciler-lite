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
