# Flagship 3 — Executive summary (Phase F prep, 14 Dec 2026)

> Published Fri 18 Dec 2026 — https://github.com/mhkh-stock/f3-sales-forecasting
> Every number below is taken
> from the verified JSON outputs and re-checked by
> `src/check_phase_f_prep.py`; no new number is introduced here.

## The question

What will next quarter's sales be — and where will we over/under-stock?
Answered on real data: Flagship 1's Olist e-commerce fact data, restated
basis, 85 weekly points (2017-01-02 → 2018-08-13), series revenue
**BRL 13,312,577.43** reconciling to the restated total
**BRL 13,494,400.74** with the stub files. No synthetic data.

## The answer in one line

The honest 13-week forecast (20 Aug – 12 Nov 2018) is
**BRL 3,180,782.67**, with a 90% interval of
**BRL 1,223,551.14 – 5,138,014.20** — and the width of that interval is
the finding, not a footnote: by week 13 the interval is about twice
the forecast point itself.

## How the model was chosen (and why the simple one won)

- Selection was by **rolling-origin backtest** (17 origins, horizons
  1–8 weeks), never by the holdout. Plain naive won the backtest at
  **21.92%** MAPE; Holt 23.99%, SARIMA 25.39%, seasonal-naive 50.50%.
- On the 8-week holdout, Holt (**18.19%**) and SARIMA (**16.95%**) beat
  the plain-naive bar (**20.56%**) — reported as a cross-check, not used
  to re-pick the model after seeing the answer.
- ETS with seasonality **failed on every origin** (85 points = 1.6
  seasonal cycles); recorded as a failure, not dropped.
- Phase B's SARIMA AIC pick was void (`loglikelihood_burn` 106 > 85
  observations); Phase C refit with burn 0. Its MAPEs still stand as
  real forecasts against real actuals.

## What to stock

- **7 categories STOCK UP, 1 HOLD, 4 WATCH** (automotivo + esporte_lazer top
  priority; ferramentas_jardim HOLD). Regions: SP/RJ/SC STOCK UP,
  BA HOLD. SP alone is 47% of the forecast, and 97.6% of the extra
  stock implied sits in São Paulo.
- `other_categories` (32% of the total) is watch-list only — no flag
  is claimed on an aggregate.

## What could make this wrong

- The source extract **ends 19 Aug 2018** (truncation, not a demand
  collapse). There is no 2018 Q4 in the data to validate against.
- Only Jan–Jul have two yearly observations; the seasonal pattern
  (Nov index 1.532 (per-day)) is indicative, not proven.
- The deeper-insights honest band is **BRL 2.05M–4.31M**; plan stock
  to the band, not the point.

## Proof

1,358 checks, 0 failures across ten check scripts after my
18 Dec 2026 review (which corrected the total interval from a
summed-bounds figure to BRL 1,223,551.14 – 5,138,014.20). The Streamlit app runs
live locally on the verified outputs only (5 pages, 0 exceptions);
no hosted deployment is claimed.
