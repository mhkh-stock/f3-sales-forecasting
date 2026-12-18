# Flagship 3 — Documentation

I am Muhammad Hashir, and this is my documentation for my sales
forecasting and demand planning project. I wrote it so that anyone
reading my repo can see exactly what I did, what I assumed, where
the numbers come from, and where they can mislead.

## What I built

I forecast 13 weeks of revenue (Monday-start weeks, 20 Aug –
12 Nov 2018) from 85 weekly points of real Olist e-commerce data
(2017-01-02 to 2018-08-13), on the restated basis from my Flagship 1
project: revenue is `SUM(price)` excluding canceled/unavailable
orders. Series revenue is BRL 13,312,577.43 (96,731 orders),
reconciling to the restated total BRL 13,494,400.74 with the 2016
pilot stub (BRL 44,726.06) and the truncated tail stub
(BRL 137,097.25). I used no synthetic data.

## How I chose the model

I ran a rolling-origin backtest (17 origins, expanding window,
horizons 1–8 weeks) over plain naive, seasonal-naive, linear trend,
Holt, damped Holt, seasonal ETS and a small SARIMA grid. Plain naive
won at 21.92% overall MAPE (Holt 23.99%, SARIMA 25.39%,
seasonal-naive 50.50%), so plain naive is my reported forecast:
BRL 3,180,782.67, flat at the last observed week
(BRL 244,675.59 × 13). Holt (BRL 3,570,464.10) and SARIMA
(BRL 3,175,594.03) are comparisons. Seasonal ETS failed on all 17
origins — 85 points are only 1.6 seasonal cycles — and I recorded
that failure instead of dropping it.

Two honesty notes on selection. First, my backtest origins'
forecast windows overlap the 8-week holdout window, so the holdout
(Holt 18.19%, SARIMA 16.95%, plain naive 20.56%) is a last-window
cross-check, not a fully independent test set; I did not re-pick the
model on it. Second, my Phase B SARIMA grid pick was a
parameter-count tie-break, because statsmodels' default
`loglikelihood_burn` (106 states) exceeds my 85 observations and
zeroes the likelihood; I refit SARIMA with `loglikelihood_burn=0`
in Phase C (AIC 2040.37, log-likelihood −1016.19).

## How my intervals work

Weekly 90% prediction intervals use one stated method for every
model: half-width = 1.645 × sigma × √horizon, where sigma is the
standard deviation of the model's in-sample one-step-ahead residuals
(plain naive: standard deviation of first differences,
BRL 41,578.90). Lower bounds and point forecasts are clipped at
zero, and clips are counted. Week-1 width is BRL 136,782.40;
week-13 width is BRL 491,263.58 (lower bound clipped at zero).

For the 13-week **total** I use the cumulative-shock form of the
same assumption: a shock in week i persists in every later week, so
it enters the total with weight (14 − i), and the total half-width
is 1.645 × sigma × √819. My reported total interval is therefore
**BRL 1,223,551.14 – 5,138,014.20**. In my 18 Dec 2026 review I
found and fixed my first version of this, which had summed the 13
weekly bounds (BRL 935,732.49 – 5,427,745.25) — that sum is not a
90% interval for a total, and I now keep it in `forecast.json` only
as a labelled diagnostic (`sum_of_weekly_bounds_brl`). Category and
state split intervals use the same total formula, so split point
totals sum exactly to BRL 3,180,782.67 while split intervals
deliberately do not add up to the total interval.

My deeper-insights "honest band" (BRL 2.05M–4.31M) is a rough
planning band, not a prediction interval: I extrapolated the
plain-naive MAPE-versus-horizon line to horizon 13 (35.48%) and
applied it to the total. MAPE is a mean absolute error, not a
quantile, and I label it that way in the output JSON.

## Splits and stocking flags

I forecast a category/state at weekly grain only if its mean weekly
revenue is at least BRL 5,000 and it has at most 5 zero-revenue
weeks: 11 of 74 categories and 7 of 27 states pass, the rest are
aggregated as `other_categories` (32% of the total) and
`other_states`. Orders with no category name in the source sit in a
column I name `uncategorised`, folded into `other_categories`, never
dropped. My stocking flag compares each split's forecast weekly
rate with its last-8-week run-rate: ratio ≥ 1.10 STOCK UP,
≤ 0.90 HOLD, otherwise WATCH; the two `other_*` aggregates are
always WATCH. Result: 7 categories STOCK UP, 1 HOLD, 4 WATCH;
SP/RJ/SC STOCK UP, BA HOLD. Interval width as a share of the split
total is shown beside every flag; at 200% or more I say to stage
orders in small batches.

## Seasonality

My seasonal index is per-day: mean daily revenue in the calendar
month divided by overall mean daily revenue, complete months only
(Aug 2018 is 1–19 Aug only and is excluded). November is 1.532,
February 0.885. I changed this on 18 Dec 2026 from a monthly-total
index that marked short months down for their length alone. Trend
still confounds the index — later months sit on a higher base — and
only Jan–Jul have two yearly observations, so I treat the pattern
as indicative, not proven. A repeat November spike would not be
caught by any of my three models.

## Limits I will not hide

- The source extract stops in Aug 2018 (order counts collapse from
  23 Aug 2018 — truncation, not a demand collapse). There is no
  2018 Q4 in my data to validate against; the forecast horizon is
  genuinely unseen territory.
- 2016 is a 329-order pilot fragment. I keep it as a stub, flagged
  `complete=FALSE` on every row, and never model it. The Aug–Sep
  2018 tail stub is likewise never modelled and never a forecast
  input.
- 85 weeks is short. My intervals are wide because the data says
  so; even week 1 is a range (width 55.9% of the point).
- Rebuilding the series from scratch needs my Flagship 1 database
  and raw Olist CSVs, which live in my sibling Flagship 1 repo and
  are not shipped here. The committed CSVs/JSON in this repo are
  the published record; `src/forecast.py` falls back to the
  committed split CSVs when the database is absent.
- On a fresh pip install (PyPI-wheel scipy/numpy), the Holt
  optimiser drifts slightly from the system builds my published
  numbers came from (Holt MAPE 24.01% vs 23.99%; Holt total about
  BRL 205 lower). Ranking and selection are unchanged.

## How I check my own work

I keep checks as code, and I run all of them before I call anything
done: `src/checks.py` (48), `src/check_backtest.py` (56),
`src/check_forecast.py` (153), `src/check_stock_memo.py` (241),
`src/check_validation.py` (485), `src/check_deeper_insights.py`
(118), `src/check_app.py` (133), `src/check_phase_f_prep.py` (21),
`src/check_one_pager.py` (58) and `src/check_robustness.py` (45) —
**1,358 checks, 0 failures** after my 18 Dec 2026 review. The
robustness script is the one I added in that review: it feeds
zero/negative variant inputs, checks date gaps and duplicates in
every series file, verifies split sums to the cent, and pins the
total-interval formula so the summed-bounds bug cannot return.

## My 18 Dec 2026 review record

I re-tested the finished project with variant inputs and
independent recomputation of every headline number (forecast
totals, intervals, splits, MAPEs, seasonal index). Bugs I found
and fixed: the summed-bounds total interval; the month-length
seasonal index and a partial month leaking into the deeper-insights
mean; a SARIMA caveat that builders silently dropped on re-run;
negative/zero variant inputs that could ship a negative forecast,
an infinite ratio or invalid JSON; stub rows falsely flagged
complete; a blank category header; unrounded split CSVs; my local
absolute path in the data manifest; and `reportlab` missing from
`requirements.txt`. Point forecasts, flags, rankings and the
selected model did not change; total/split intervals, interval
width shares and the seasonal index did, and every document that
quotes them was updated to the regenerated values.
