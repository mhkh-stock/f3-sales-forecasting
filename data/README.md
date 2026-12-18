# F3 data — README

## Source (real data, not synthetic)

The forecasting series is built from Flagship 1's real Olist Brazilian
e-commerce fact data — the same 112,650-row fact table F1 published on.
Source database (local, read-only):
`../f1-ecommerce-revenue-cohort-churn/powerbi/f1_powerbi.db` — the F1 star
schema **plus** `dim_order_status` / `order_status` on the fact table, the
only local F1 database carrying order status. Raw Olist CSVs sit in
`../f1-ecommerce-revenue-cohort-churn/data/raw/` and are used by
`src/checks.py` as an independent third source (pure-Python recompute).

## Basis — read this before quoting any number

- **Revenue = SUM(price)** over `fact_order_items`, **excluding**
  `order_status IN ('canceled','unavailable')` — the F1 restated basis.
  Restated total **BRL 13,494,400.74** (112,101 rows, 98,199 orders).
- All-status total (footnote basis only): BRL 13,591,643.70 (112,650 rows).
- Freight is delivery cost, kept separate — never added to revenue.
- F1's published 2016 figure (BRL 49,785.92) is on the **all-status**
  basis; the restated 2016 fragment is BRL 44,726.06.

## Files

| File | What it is |
|---|---|
| `weekly_series.csv` | **The model series.** 85 Monday-start weeks, 2017-01-02 → 2018-08-13. Revenue BRL 13,312,577.43; 96,731 orders. |
| `monthly_series.csv` | 20 calendar months, Jan 2017 → Aug 2018. Same total as weekly (BRL 13,312,577.43). Aug 2018 covers 1–19 Aug only — `complete=FALSE`; use `complete=TRUE` rows (19) for any monthly modelling or seasonality. |
| `weekly_series_2016_stub.csv` | 2016 pilot fragment (5 weeks, BRL 44,726.06). Labelled stub — never modelled. Nov 2016 has zero orders in the source itself (F1 gap check). |
| `monthly_series_2016_stub.csv` | Same fragment, monthly (Sep, Oct, Dec 2016). |
| `weekly_series_tail_stub.csv` | Truncated extract tail, 20 Aug – 3 Sep 2018 (BRL 137,097.25). Never modelled. |
| `monthly_series_tail_stub.csv` | Same tail, monthly (Aug/Sep 2018). |
| `schema.sql` | SQLite tables for the series. |
| `data_manifest.json` | Source DB + SHA-256, totals, series range, file hashes. |

Reconciliation (all verified by `src/checks.py`, 48 checks, 0 failures):
`weekly (13,312,577.43) + 2016 stub (44,726.06) + tail stub (137,097.25)
= restated total 13,494,400.74`, and the same total recomputes from the
raw CSVs with no SQL and no database.

## Why the series ends 19 Aug 2018 (honest limit)

The Olist extract itself stops: daily order counts in the raw orders file
collapse from 23 Aug 2018 (144 → 99 → 69 → 73 → 67 → 44 → 14 → 4 → 1/day,
trickling to 1/day through Oct 2018). That is extract truncation, not a
demand collapse. The first build kept the tapered tail and got a
seasonal-naive holdout MAPE of 240% — driven by the fake collapse. The
series therefore ends at the last complete week (2018-08-13 → 2018-08-19).
Any forecast past Aug 2018 runs into genuinely unseen territory: there is
no 2018 Q4 in the data to validate against.

## Columns

- `period_start` — week Monday / month 1st, YYYY-MM-DD
- `period_label` — ISO week (`2017-W01`) / month (`2017-01`)
- `revenue_brl` — SUM(price), restated basis
- `orders` — distinct `order_id`
- `items` — fact rows in the period
- `avg_order_value_brl` — revenue / orders
- `freight_brl` — SUM(freight_value), kept separate
- `complete` — TRUE = full period; FALSE = partial/fragment (2018-08 monthly, and every 2016/tail stub row)

## Rebuild

```bash
python3 src/build_weekly_series.py   # rebuilds every CSV + manifest
python3 src/checks.py                # 48 checks, must be 0 failures
python3 src/diagnose.py              # diagnostics + charts + summary
```

No `.db` file is shipped (see `.gitignore`). Rebuilding from scratch
needs my Flagship 1 database and raw Olist CSVs from the sibling
Flagship 1 repo, which are not part of this repo; the committed CSVs
here are the published record. The category split CSV names the
no-category column `uncategorised` (folded into `other_categories`
in the forecast, never dropped), and split values are rounded to
cents.
