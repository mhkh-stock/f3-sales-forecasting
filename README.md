# 🏆 Flagship 3 — Sales Forecasting & Demand Planning Dashboard

> **LIVE — published Fri 18 Dec 2026:**
> https://github.com/mhkh-stock/f3-sales-forecasting
> All phases built and verified.
> The forecasting series, diagnostics, backtest + ETS + SARIMA, the
> 13-week forecast with prediction intervals, the stocking memo, the
> independent validation, the deeper insights, the live Streamlit app,
> the executive summary and the one-pager are all built and verified.
> Final review 17 Dec 2026: full sweep re-run — **1,313 checks,
> 0 failures** across nine check scripts, no drift.

**Business question:** What will next quarter's sales be — and where will
we over/under-stock?

**Tools:** Python (pandas, statsmodels) · SQLite · Streamlit ·
Matplotlib

## Phase A — forecasting series + diagnostics (verified)

- **Forecasting series from real data:** 85 weekly points (Mon-start,
  2017-01-02 → 2018-08-13) + 20 monthly points, built from Flagship 1's
  real Olist e-commerce fact data — no synthetic data.
  Series revenue **BRL 13,312,577.43** (96,731 orders), reconciling exactly
  to F1's restated total **BRL 13,494,400.74** with the two stub files.
- **Diagnostics (real computed numbers):** trend **+BRL 2,428/week**
  (second half +113.3% vs first half); peak month **Nov 2017
  (BRL 1,003,862.14)**, Nov seasonal index **1.514**; ADF level p = 0.58
  (non-stationary) → first difference p ≈ 0.00 (stationary).
- **Holdout baselines (last 8 weeks):** seasonal-naive MAPE **45.83%**,
  plain naive MAPE **20.56%** — plain naive wins, because trend dominates
  the 52-week seasonal signal. The bar for the real models is **20.56%**.
- **48 data-quality checks, 0 failures** (`src/checks.py`) — three-source
  reconciliation (F1 model DB, built CSVs, raw Olist CSVs).
- Charts: `outputs/weekly_trend.png`, `outputs/seasonal_pattern.png`.

## Phase B block 1 — backtest + ETS + SARIMA (verified 29 Nov 2026)

- **Rolling-origin backtest** (17 origins, expanding window, error by
  horizon 1–8 weeks): plain naive wins the backtest at **21.92%**
  overall MAPE; holt_damped 23.21%, holt 23.99%, SARIMA (best-by-AIC
  grid entry per origin) 25.39%, trend 26.42%, seasonal-naive 50.50%.
  **Selected on the backtest: plain naive** — the holdout is the
  cross-check, never the selection.
- **Holdout (same 8 weeks as Phase A):** Holt **18.19%** and SARIMA
  **16.95%** both beat the 20.56% bar; plain naive 20.56%,
  holt_damped 20.52%, trend 27.11%, seasonal-naive 45.83%.
- **ETS with seasonality failed on every origin** — 85 points give only
  1.6 seasonal cycles, statsmodels refuses the heuristic
  initialisation. Recorded as a failure in `outputs/backtest.json`,
  not dropped from the table.
- **MAPE grows with horizon for every model** — Phase C's 13-week
  forecast must carry prediction intervals that widen with horizon.
- **56 backtest checks, 0 failures** (`src/check_backtest.py`) —
  cheap-model MAPEs independently recomputed from the raw series,
  ranking/selection recomputed, holdout MAPEs recomputed, report
  numbers matched to the JSON.
- Charts: `outputs/backtest_by_horizon.png`, `outputs/holdout_forecasts.png`.

## Phase C block 1 — 13-week forecast with intervals (verified 7 Dec 2026)

- **13-week forecast** (Mon-start weeks 20 Aug – 12 Nov 2018), 90%
  prediction intervals that widen with horizon (half-width =
  1.645 × residual sigma × √horizon; same method for all models):
  plain naive (reported) **BRL 3,180,782.67**
  (90% interval BRL 935,732.49 – 5,427,745.25); Holt **BRL 3,570,464.10**;
  SARIMA **BRL 3,175,594.03**. Interval width grows from
  **BRL 136,782.40** (week 1) to **BRL 491,263.58** (week 13) — the last
  three weeks are the most uncertain.
- **Category splits** (plain naive; gates: mean weekly revenue ≥
  BRL 5,000 and ≤ 5 zero weeks): 11 of 74 categories pass, the other 63
  aggregated as `other_categories` (32% of the total). **Region splits:**
  7 of 27 states pass + `other_states`; SP alone is 47% of the forecast.
  Both split sets sum exactly to the reported total.
- **SARIMA refit note:** Phase B's SARIMA grid pick was a
  parameter-count tie-break, not a real AIC comparison — statsmodels'
  default `loglikelihood_burn` (106 states) exceeds the 85
  observations, so its likelihood was identically 0.0. Phase C refits
  with `loglikelihood_burn=0` (AIC 2040.37, order (1, 1, 1) ×
  (0, 1, 1, 52)); Phase B's SARIMA MAPEs still stand as real forecasts
  vs real actuals. Full detail: `analysis/forecast.md`.
- **Checks as code** (`src/check_forecast.py`) — forecast recomputed
  from scratch, intervals checked against the stated method, splits
  rebuilt from the F1 database, report numbers matched to the JSON.
- Charts: `outputs/forecast_chart.png`, `outputs/forecast_by_category.png`.

## Phase C block 2 — stocking memo (verified 8 Dec 2026)

- **Stocking flags from the forecast splits:** 7 categories **STOCK UP**,
  1 **HOLD**, 4 **WATCH** (automotivo + esporte_lazer top priority;
  ferramentas_jardim HOLD); SP/RJ/SC **STOCK UP**, BA **HOLD**;
  `other_categories` (32% of the total) is watch-list only — no flag is
  claimed on an aggregate.
- Memo: `analysis/stocking_memo.md` + 2-page PDF
  (`outputs/stocking_memo.pdf`) + flags chart
  (`outputs/stocking_flags.png`); **241 checks, 0 failures**
  (`src/check_stock_memo.py`).

## Phase D — independent validation + deeper insights (verified 9–10 Dec 2026)

- **Every Phase B/C headline recomputed a second way:** backtest and
  holdout MAPEs, forecast totals and intervals, split totals, flags,
  rankings and series totals all reproduce exactly — **485 checks,
  0 failures** (`src/check_validation.py`, `analysis/validation.md`).
- Documentation findings F1–F3 (a wrong log-likelihood quote, a missing
  SARIMA burn caveat, an unstated ETS failure) were fixed in the docs;
  **no published number changed**.
- **Deeper insights** (`analysis/deeper_insights.md`, 118 checks): the
  holdout-vs-backtest gap is a rising-vs-falling-window effect; the
  honest 13-week band is **BRL 2.05M–4.31M**; 97.6% of the extra stock
  implied sits in São Paulo; the week-13 interval is 2× the forecast
  point; the total hangs on one week but November barely moves it.

## Phase E — Streamlit app, run live (verified 12 Dec 2026)

- **The app runs live** on the verified outputs only
  (`app/streamlit_app.py` + pure-Python `app/data_layer.py`): HTTP 200,
  health ok, all 5 pages screenshotted with 0 exceptions
  (`app/screenshots/01-overview.png` … `05-method-limits.png`).
- **133 app checks, 0 failures** (`src/check_app.py`) — every number the
  app shows is matched back to the verified JSON outputs.
- Fresh-clone breakers found by the live run and pinned in
  `requirements.txt`: `pyarrow==18.1.0` (newer pyarrow needs NumPy 2 and
  broke 4 of 5 pages) and `scipy==1.11.4` (unpinned scipy drifted the
  Holt recomputes). No hosted deployment is claimed — the app is run
  locally from this repo.

## Honest limits (read before using the series)

- The series **ends 19 Aug 2018 because the source itself stops**: raw
  Olist order counts collapse from 23 Aug 2018 (extract truncation, not a
  demand collapse). There is **no 2018 Q4 in the data** to validate
  against — any forecast past Aug 2018 is genuinely unseen territory.
- 2016 is a 329-order pilot fragment (stub only, never modelled).
- Only Jan–Jul have two yearly observations, so the seasonal pattern is
  indicative, not proven.

## Phase F — publish (done 18 Dec 2026)

- Executive summary, architecture diagram and one-pager done (15 Dec);
  second-pass review done 16 Dec and final review 17 Dec (full sweep
  1,313 checks, 0 failures across nine check scripts, no drift).
  **Published live Fri 18 Dec 2026:**
  https://github.com/mhkh-stock/f3-sales-forecasting

## How to run

```bash
pip install -r requirements.txt
python3 src/build_weekly_series.py   # rebuilds data/*.csv + data_manifest.json
python3 src/diagnose.py              # diagnostics + charts + summary
python3 src/checks.py                # 48 checks — must be 0 failures
python3 src/check_backtest.py        # 56 checks
python3 src/check_forecast.py        # 153 checks
python3 src/check_stock_memo.py      # 241 checks
python3 src/check_validation.py      # 485 checks
python3 src/check_deeper_insights.py # 118 checks
python3 src/check_app.py             # 133 checks
python3 src/check_phase_f_prep.py    # 21 checks
python3 src/check_one_pager.py       # 58 checks
streamlit run app/streamlit_app.py   # the live app (5 pages)
```

Full sweep re-run 13 Dec 2026: **1,234 checks, 0 failures** across the
first seven check scripts above. Second-pass review 16 Dec 2026: all
nine check scripts re-run — **1,313 checks, 0 failures**, no drift.

## Data

See `data/README.md` for the full data dictionary, the restated basis,
and the reconciliation. `.db` files are local-only and rebuildable from
the scripts (see `.gitignore`).

## Project structure

```text
f3-sales-forecasting/
├── PLAN.md              ← scope, phases, verified Phase A findings
├── README.md            ← this file
├── data/                ← series CSVs, stubs, schema.sql, manifest, README
├── src/                 ← builders + 9 check scripts (1,313 checks)
├── analysis/            ← diagnostics, backtest, forecast, stocking memo,
│                          validation, deeper insights
├── app/                 ← Streamlit app + data layer + 5 screenshots
├── outputs/             ← charts, JSON outputs, stocking memo PDF
├── requirements.txt     ← pinned (incl. pyarrow/scipy live-run pins)
├── LICENSE              ← proprietary, All Rights Reserved
└── .gitignore           ← excludes *.db
```
