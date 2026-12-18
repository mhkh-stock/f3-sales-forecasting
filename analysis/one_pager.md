# Flagship 3 — Sales Forecasting & Demand Planning — one-pager (Phase F)

> What will next quarter's sales be — and where will we over/under-stock? Real Olist e-commerce data via Flagship 1 (restated basis), 85 weekly points (2017-01-02 to 2018-08-13), series revenue BRL 13,312,577.43 reconciling to BRL 13,494,400.74. No synthetic data.

| | |
|---|---|
| 13-week forecast (2018-08-20 to 2018-11-12) | **BRL 3,180,782.67** |
| 90% interval | **BRL 935,732.49 – 5,427,745.25** |
| Honest planning band | **BRL 2.05M–4.31M** |
| Selected model (backtest) | **plain naive, 21.92% MAPE** |

## The answer — read the range, not just the number

The 13-week forecast is **BRL 3,180,782.67** with a 90% interval of **BRL 935,732.49 – 5,427,745.25**. The width is the finding: by week 13 the interval is 200.8% of the forecast point itself (width BRL 491,263.58 vs BRL 136,782.40 in week 1). Plan stock to the honest band **BRL 2.05M–4.31M**, not the point.

## How the model was chosen — the simple one won, honestly

Selection was by rolling-origin backtest (17 origins, horizons 1–8 weeks), never by the holdout: plain naive **21.92%** MAPE, Holt 23.99%, SARIMA 25.39%, seasonal-naive 50.50%. On the 8-week holdout, Holt (18.19%) and SARIMA (16.95%) beat the plain-naive bar (20.56%) — reported as a cross-check, not used to re-pick after seeing the answer. ETS with seasonality failed on all 17 origins (85 points = 1.6 seasonal cycles) and is recorded as a failure, not dropped. Comparison totals: Holt BRL 3,570,464.10, SARIMA BRL 3,175,594.03.

## What to stock

**7 categories STOCK UP, 1 HOLD** (automotivo + esporte_lazer top priority; ferramentas_jardim HOLD). Regions: SP/RJ/SC STOCK UP, BA HOLD. SP alone is 47.0% of the forecast (BRL 1,493,488.75). _other_categories_ (32.0% of the total) is watch-list only — no flag is claimed on an aggregate. Stage orders: order the first weeks now, re-check weekly, re-run the flags.

## What could make this wrong

The source extract ends 19 Aug 2018 (truncation, not a demand collapse); there is no 2018 Q4 in the data to validate against. Only Jan–Jul have two yearly observations, so the seasonal pattern (Nov index 1.514) is indicative, not proven — a repeat November spike would not be caught by any of the three models. Phase B's SARIMA AIC pick was void (loglikelihood_burn 106 > 85 observations); Phase C refit with burn 0 (AIC 2040.37). Its MAPEs still stand as real forecasts against real actuals.

## Proof

1,234 checks, 0 failures across seven check scripts (full sweep 13 Dec 2026), plus Phase F prep and one-pager checks. The Streamlit app runs live locally on the verified outputs only (5 pages, 0 exceptions); no hosted deployment is claimed. Every number on this page is generated from the verified JSON outputs by src/build_one_pager.py and re-checked by src/check_one_pager.py.

---
_Flagship 3 one-pager · Phase F · publishes Fri 18 Dec 2026 · sources: outputs/summary.json, forecast.json, backtest.json, stocking_memo.json, deeper_insights.json_
