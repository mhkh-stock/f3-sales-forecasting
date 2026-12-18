# F3 Phase B (block 1) — Baselines + ETS + SARIMA + backtest

**Series:** 85 weekly points, 2017-01-02 → 2018-08-13 (real Olist, restated basis BRL 13,494,400.74). **Backtest:** rolling-origin, expanding window, 17 origins (last train week 61–77), each model forecasting 1–8 weeks ahead; error reported BY HORIZON, not as one number. **Holdout:** the same 8 weeks Phase A used (25 Jun – 19 Aug 2018), so holdout MAPEs compare directly to the 20.56% bar.

## Backtest MAPE by horizon (%)

| model | overall | h1 | h2 | h3 | h4 | h5 | h6 | h7 | h8 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| plain_naive | 21.92% | 14.02% | 19.68% | 21.72% | 22.08% | 21.52% | 21.74% | 25.63% | 28.98% |
| holt_damped | 23.21% | 15.16% | 20.28% | 23.28% | 24.22% | 24.51% | 25.62% | 26.73% | 25.92% |
| holt | 23.99% | 14.83% | 19.75% | 21.76% | 23.36% | 24.21% | 26.63% | 30.15% | 31.27% |
| sarima | 25.39% | 17.61% | 23.76% | 26.60% | 26.22% | 25.85% | 23.84% | 27.66% | 31.54% |
| trend | 26.42% | 17.76% | 22.35% | 26.51% | 28.17% | 28.54% | 28.96% | 29.18% | 29.88% |
| seasonal_naive | 50.50% | 54.85% | 52.80% | 51.08% | 50.01% | 49.74% | 49.59% | 48.36% | 47.54% |

**Selected on backtest (overall MAPE): plain_naive** — selection is on the backtest, never on the holdout alone.

## Holdout MAPE (%) — same 8 weeks as Phase A

| model | holdout MAPE | vs 20.56% bar |
|---|---:|---|
| plain_naive | 20.56% | above bar |
| seasonal_naive | 45.83% | above bar |
| trend | 27.11% | above bar |
| holt | 18.19% | beats bar |
| holt_damped | 20.52% | beats bar |
| ets_seasonal | FAILED | Cannot compute initial seasonals using heuristic method with less than two full seasonal cycles in the data. |
| sarima | 16.95% | beats bar |

## What the backtest says (read before trusting any model)

- The best backtest model is **plain_naive** at 21.92% overall MAPE; the full ranking is in `outputs/backtest.json`.
- MAPE grows with horizon for every model — a forecast 8 weeks out is roughly twice as wrong as a 1-week forecast. Phase C's 13-week forecast must carry prediction intervals that widen with horizon, or it overstates what we know.
- ETS with seasonality failed on 17 of 17 origins: 85 points give only 1.6 seasonal cycles, so the seasonal component is weakly identified. It is reported as a failure, not dropped from the table.
- SARIMA caveat (added Phase D block 2, 10 Dec 2026): the Phase B SARIMA AIC picks used statsmodels' default `loglikelihood_burn` — a parameter-count tie-break, not a real AIC comparison, because the default burn (106 states) exceeds the 85 observations and zeroes the likelihood. The Phase C refit with `loglikelihood_burn=0` gives AIC 2040.37 / log-likelihood −1016.19 for the picked (1, 1, 1)×(0, 1, 1, 52) entry; see `analysis/forecast.md`. The backtest MAPEs are real forecasts measured against real actuals, so they stand.
- The 8-week holdout is one summer stretch (Jun–Aug 2018) — it rewards models that follow the trend and punishes the seasonal-naive, which is why Phase A already saw plain naive win. The backtest (17 origins across the whole series) is the selection evidence; the holdout is the cross-check.
- Honest limit, unchanged from Phase A: the series ends 19 Aug 2018 because the source stops. Any forecast past Aug 2018 is into genuinely unseen territory — there is no 2018 Q4 in the data to validate against.

## Files

- `src/backtest.py` — this run (all models, backtest + holdout)
- `outputs/backtest.json` — every number in this report
- `outputs/backtest_by_horizon.png` — MAPE by horizon chart
- `outputs/holdout_forecasts.png` — holdout forecasts vs actual
