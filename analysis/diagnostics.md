# F3 Phase A — Diagnostics (real computed numbers)

Source: `data/weekly_series.csv` + `data/monthly_series.csv`, built from the
real F1 Olist fact data (restated basis: revenue excluding `canceled` /
`unavailable` orders). Series: **Jan 2017 – Aug 2018**.

- Weekly points: **85** (Monday-start weeks, 2017-01-02 to 2018-08-13); monthly points: **20**.
- Total series revenue: **BRL 13,312,577.43**; total orders: **96,731**.
- Mean weekly revenue BRL 156,618.56; median BRL 145,486.36; range BRL 3,374.76 – 405,241.17.

## Trend

- OLS slope: **BRL 2,428.35 per week** (positive — revenue grows across the series).
- First-half mean BRL 99,547.14 vs second-half mean BRL 212,362.73 (+113.3%).

## Seasonality

- Peak month: **November 2017** (BRL 1,003,862.14).
- Seasonal index (per-day: mean daily revenue in the month / overall mean daily revenue, complete months only — so month length does not distort it; trend still confounds it):
  - Jan: 0.787 (n=2 year(s))
  - Feb: 0.885 (n=2 year(s))
  - Mar: 0.997 (n=2 year(s))
  - Apr: 1.028 (n=2 year(s))
  - May: 1.105 (n=2 year(s))
  - Jun: 0.987 (n=2 year(s))
  - Jul: 1.012 (n=2 year(s))
  - Aug: 0.839 (n=1 year(s))
  - Sep: 0.949 (n=1 year(s))
  - Oct: 0.975 (n=1 year(s))
  - Nov: 1.532 (n=1 year(s))
  - Dec: 1.096 (n=1 year(s))
- Quarterly mean revenue (BRL): Q1: 582,967, Q2: 689,442, Q3: 639,998, Q4: 802,075.
- Honest limit: only Jan–Jul have two yearly observations; Aug–Dec rest on 2017 alone (Aug 2018 is partial and excluded from the index), so the seasonal pattern is indicative, not proven, until a longer series exists. The Q4 (Nov) spike is the clearest seasonal signal.

## Stationarity (ADF, statsmodels)

- weekly revenue (level): statistic -1.4055, p-value 0.5797, lags 5 — NOT stationary at 5% (unit root not rejected).
- weekly revenue (first difference): statistic -7.4779, p-value 0.0000, lags 4 — stationary at 5%.
- Mean/variance split cross-check: first half mean BRL 99,547.14 (std 38,258.08) vs second half mean BRL 212,362.73 (std 51,938.27) — level and spread both move, consistent with the ADF result on the level series.

## Holdout design + seasonal-naive baseline

- Train: first 77 weeks; holdout: last 8 weeks (2018-06-25 – 2018-08-19).
- Seasonal-naive forecast (week t = week t−52): **MAPE 45.83%** on the holdout.
- Plain naive (forecast = last train week): MAPE 20.56% — it BEATS the seasonal-naive baseline on this holdout. That is itself diagnostic: with revenue more than doubling across the series, last-year-same-week under-forecasts badly, so trend dominates the 52-week seasonal signal. The bar ETS/SARIMA must beat in Phase B is therefore the BETTER baseline — plain naive at 20.56% — and a seasonal model only earns its keep if it handles trend too.

## What this means for Phase B

- The series trends upward and is non-stationary in levels, so ETS/SARIMA must handle trend (and differencing) explicitly; the first difference is the stationarity check to beat.
- A yearly seasonal cycle (52-week lag) is the working hypothesis, but the seasonal-naive baseline LOSES to plain naive on the holdout (see above) — trend dominates. With only 85 weeks the seasonal signal is thin; backtesting with a rolling origin (Phase B) must report error by horizon, not one number.
- The series ends 19 Aug 2018 because the source itself stops: raw Olist order counts collapse from 23 Aug 2018 (144 → 99 → 69 → 73 → 67 → 44 → 14 → 4 → 1/day). The tail (20 Aug – 3 Sep 2018, BRL 137,097.25) is kept in the stub files, never modelled. Any forecast horizon that runs past Aug 2018 is therefore a forecast into genuinely unseen territory — there is no 2018 Q4 in the data to validate against.

