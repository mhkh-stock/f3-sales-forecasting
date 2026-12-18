# FLAGSHIP 3 — PLAN (Phase A done 28 Nov 2026 — build runs to Fri 18 Dec 2026)

**Project:** Sales Forecasting & Demand Planning Dashboard
**Tools:** Python (time series: statsmodels) · Streamlit (live app) · **Deadline: Fri 18 Dec 2026**
**Status:** Phase A DONE 28 Nov 2026 (plan + forecasting series + diagnostics,
48 checks, 0 failures). Phases B–F run on the daily build from 30 Nov 2026.

## Business questions (Master Plan §4)

1. What will next quarter's sales be, by category/region?
2. Where will we over/under-stock?

## Dataset

The **real Olist Brazilian e-commerce history Flagship 1 already loaded**
(100k orders, multi-table) — F3 forecasts sales from that same real
history, so the two flagships tell one joined-up story: F1 explains what
happened, F3 predicts what happens next. No synthetic data anywhere in
the model series. Dataset licence + download link recorded in
`data/README.md` via the F1 record.

**Restated basis (same as F1 Phase E):** revenue = SUM(price) over
`fact_order_items` EXCLUDING `order_status IN ('canceled','unavailable')`
= **BRL 13,494,400.74** (112,101 rows, 98,199 orders). All-status total
BRL 13,591,643.70 is the footnote basis only. Freight is delivery cost,
kept separate — never added to revenue.

## Build shape (pro standard, Master Plan §3.2)

- Forecasting series in a real database (`data/schema.sql`, SQLite):
  weekly + monthly series tables, star-schema discipline carried from F1.
- Data-quality checks as code (`src/checks.py`, 48 checks, 0 failures —
  three-source reconciliation: F1 model DB, built CSVs, raw Olist CSVs).
- Forecast models with accuracy back-test (rolling origin, error by horizon).
- Live Streamlit app (recruiter clicks, no install) + stocking
  recommendations memo.
- 2-page executive summary + one-pager (`outputs/one-pager.pdf`).

## Phase A findings (verified 28 Nov 2026 — real computed numbers)

Series: **85 weekly points** (Monday-start, 2017-01-02 → 2018-08-13),
**20 monthly points** (Jan 2017 → Aug 2018; Aug 2018 is 1–19 Aug only,
flagged `complete=FALSE`). Series revenue **BRL 13,312,577.43**,
96,731 orders — reconciles to the F1 restated total with the two stub
files (2016 fragment BRL 44,726.06 + truncated tail BRL 137,097.25).

- **Trend:** OLS slope **BRL 2,428.35/week**; second-half mean
  BRL 212,362.73 vs first-half BRL 99,547.14 (**+113.3%**).
- **Seasonality:** peak month **Nov 2017 (BRL 1,003,862.14)**; Nov
  seasonal index **1.532** (per-day basis); Q4 quarterly mean highest (BRL 802,075).
  Only Jan–Jul have two yearly observations — the seasonal pattern is
  indicative, not proven.
- **Stationarity (ADF, statsmodels 0.15.0, real test):** level p = 0.5797
  (NOT stationary); first difference p ≈ 0.0000 (stationary). Models must
  handle trend/differencing explicitly.
- **Holdout:** train 77 weeks, holdout last 8 weeks (25 Jun – 19 Aug 2018).
  Seasonal-naive (t−52) **MAPE 45.83%**; plain naive (last value)
  **MAPE 20.56%** — plain naive WINS, because trend dominates the
  52-week seasonal signal. The bar for Phase B is the better baseline:
  **20.56%**. Full numbers: `analysis/diagnostics.md`,
  `outputs/summary.json`; charts in `outputs/`.

Two honest limits the later phases must handle, not hide:
1. **The series ends 19 Aug 2018 because the source itself stops.**
   Daily order counts in the raw Olist orders file collapse from
   23 Aug 2018 (144 → 99 → 69 → 73 → 67 → 44 → 14 → 4 → 1/day,
   trickling to 1/day through Oct 2018) — extract truncation, not a
   demand collapse. The first build kept the tapered tail and got a
   seasonal-naive holdout MAPE of 240%, driven by the fake collapse.
   The tail (20 Aug – 3 Sep 2018) lives in the stub files, never modelled.
   Any forecast past Aug 2018 is a forecast into genuinely unseen
   territory — there is no 2018 Q4 in the data to validate against.
2. **2016 is a 329-order pilot fragment** (BRL 44,726.06 restated;
   F1's published 49,785.92 is all-status). Kept as a labelled stub,
   never modelled. Nov 2016 has zero orders in the source itself.

## Execution plan (28 Nov – 18 Dec 2026) — one block per step, each verified

Not a rushed 1-day build: one model/analysis block per step, each verified
before the next, alongside the daily small builds.

- **Phase A, 28 Nov — Plan + forecasting series + diagnostics. DONE:**
  `PLAN.md` + `README.md` (DRAFT at Phase A; LIVE since 18 Dec 2026) + `src/build_weekly_series.py` +
  `src/diagnose.py` + `src/checks.py` (48 checks, 0 failures) +
  `data/` series + stubs + `schema.sql` + manifest +
  `analysis/diagnostics.md` + `outputs/` charts + `summary.json`.
- **Phase B, 30 Nov – 4 Dec — Baselines + ETS + SARIMA + backtesting.**
  BLOCK 1 DONE 29 Nov 2026 (a day early): `src/backtest.py` +
  `src/check_backtest.py` (56 checks, 0 failures) + `analysis/backtest.md`
  + `outputs/backtest.json` + 2 charts. Rolling-origin backtest, 17
  origins, error by horizon: plain naive wins the backtest at 21.92%
  overall MAPE (holt_damped 23.21%, holt 23.99%, SARIMA best-by-AIC
  25.39%, trend 26.42%, seasonal-naive 50.50%). On the 8-week holdout
  Holt beats the 20.56% bar (18.19%) and SARIMA beats it too (16.95%)
  — selection stays on the backtest (plain naive), holdout is the
  cross-check, per plan. ETS with seasonality FAILED on every origin:
  85 points give only 1.6 seasonal cycles, statsmodels refuses the
  heuristic initialisation — recorded as a failure, not dropped.
  MAPE grows with horizon for every model; Phase C's 13-week forecast
  must carry widening prediction intervals.
  Seasonal-naive (done, 45.83%) + plain naive (done, 20.56%) as the
  baselines; ETS (trend + seasonality) and SARIMA fits; rolling-origin
  backtest with error reported BY HORIZON (1–8 weeks), not one number;
  model selection on backtest MAPE, never on the holdout alone.
  By-category and by-region series if the category/region splits hold
  enough weekly volume (check first — thin splits get monthly grain).
- **Phase C, 5–8 Dec — Forecast + stocking memo.** Next-quarter forecast
  (13 weeks) with prediction intervals; over/under-stock flags by
  category; recommendations memo (what to stock, what to hold back,
  what the forecast cannot say — the missing 2018 Q4 caveat in plain
  English). **Block 1 DONE 7 Dec 2026:** 13-week forecast with 90%
  intervals (plain naive BRL 3,180,782.67 reported; Holt BRL 3,570,464.10;
  SARIMA BRL 3,175,594.03 refit with loglikelihood_burn=0) + category
  (11 pass + other) and region (7 pass + other) splits; checks as code
  in `src/check_forecast.py`. **Block 2 DONE 8 Dec 2026:** stocking memo
  (`analysis/stocking_memo.md` + 2-page `outputs/stocking_memo.pdf`) —
  flags from forecast weekly rate vs last-8-week run-rate (STOCK UP
  ratio ≥ 1.10, HOLD ≤ 0.90, else WATCH; other_categories/other_states
  always WATCH): categories 7 STOCK UP / 1 HOLD / 4 WATCH, regions
  3 STOCK UP / 1 HOLD / 4 WATCH; reorder-priority ranking by ratio;
  `src/stock_memo.py` + `src/check_stock_memo.py` (**241 checks,
  0 failures**) + `outputs/stocking_memo.json` /
  `outputs/stocking_memo_tables.md` / `outputs/stocking_flags.png`.
  Phase C complete.
- **Phase D, 9–11 Dec — Validation + insights.** Every headline number
  reconciled a second way (independent recompute, as in F1 Phase D);
  forecast sanity checks (no negative weeks, intervals widen with
  horizon, backtest error honest about the short 85-week series).
  **Block 1 DONE 9 Dec 2026:** `src/validate.py` +
  `src/check_validation.py` (**485 checks, 0 failures**) +
  `analysis/validation.md` + `outputs/validation.json`. Every numeric
  headline reproduces exactly (backtest/holdout MAPEs, forecast
  totals + intervals, split totals, flags, rankings, series totals +
  F1-DB second source). Findings, all in the docs, none in the
  numbers: F1 — `forecast.md` pairs the wrong log-likelihood
  (−1022.78, belongs to the (1, 1, 0) entry) with the picked AIC
  2040.37 (picked entry llf −1016.19); F2 — SARIMA burn note missing
  in `backtest.md`/`backtest.json`/`stocking_memo.md`/
  `stocking_memo.json`; F3 — ETS-seasonal failure not stated in
  `forecast.md`'s selection section or `stocking_memo.md`; F4 —
  three 4-week run-rates first differed by BRL 0.01 (float summation
  order at a rounding boundary; stored values correct). **Block 2
  DONE 10 Dec 2026:** F1–F3 fixed (corrected log-likelihood
  −1016.19 in `analysis/forecast.md` + `src/forecast.py`; SARIMA
  burn caveat added to `analysis/backtest.md` /
  `outputs/backtest.json` / `analysis/stocking_memo.md` /
  `outputs/stocking_memo.json`; ETS-seasonal failure stated in
  `analysis/forecast.md` + `analysis/stocking_memo.md`) and deeper
  insights on the validated numbers (`analysis/deeper_insights.md`):
  error growth 14.02% → 28.98% (h1 → h8), extrapolated 35.48%
  MAPE at 13 weeks; the holdout-vs-backtest tension is a rising-
  vs falling-window effect (Holt wins 6 of 8 rising windows,
  plain naive 7 of 9 falling); STOCK UP flags are 51.8% of the
  forecast in money terms, nearly all of it in SP; week-13 interval
  is 200.8% of the point forecast. `src/deeper_insights.py` +
  `src/check_deeper_insights.py` (**118 checks, 0 failures**) +
  `outputs/deeper_insights.json`. No published number changed —
  numeric diff of the three JSONs vs the block-1 snapshot: none,
  and `src/check_validation.py` still passes **485/485** (its five
  finding-recorded checks updated to fix-verified). Phase D
  complete.
- **Phase E, 12–16 Dec — Streamlit app. DONE 12 Dec 2026:** app run
  live locally (5 pages, screenshots in `app/screenshots/`); no hosted
  deployment is claimed — run it from this repo (`app/README.md`).
- **Phase F, 17–18 Dec — README + one-pager + review + publish. DONE:**
  architecture diagram, executive summary, one-pager, second-pass and
  final reviews (1,313 checks, 0 failures), published 18 Dec 2026.
- **Fri 18 Dec 2026: LIVE** —
  https://github.com/mhkh-stock/f3-sales-forecasting

## Why this order

Flagship 3 is the forecasting shape recruiters name (Master Plan §4) and
the natural sequel to Flagship 1: same real data, same restated basis,
one story from "what happened" to "what happens next". The daily market
watch keeps revalidating the exact stack before each phase builds.
- 18 Dec 2026 review (after publish): I re-tested with variant
  inputs and fixed the summed-bounds total interval (now
  BRL 1,223,551.14 – 5,138,014.20), the per-day seasonal index
  (Nov 1.532), builder-dropped SARIMA caveat, zero/negative variant
  guards, stub completeness flags and the missing reportlab pin;
  added src/check_robustness.py (45 checks). Full sweep:
  1,358 checks, 0 failures across ten check scripts.
