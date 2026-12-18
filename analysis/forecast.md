# F3 Phase C (block 1) — 13-week forecast with prediction intervals

**Series:** 85 weekly points, 2017-01-02 → 2018-08-13 (real Olist,
restated basis BRL 13,494,400.74). **Forecast:** 13 Monday-start weeks,
2018-08-20 → 2018-11-12 — the week AFTER the series ends. The stub
tail (20 Aug – 3 Sep 2018, BRL 137,097.25) is never modelled and is
never used as a forecast input. **Selected model: plain_naive**
(backtest overall MAPE 21.92%); Holt and SARIMA are shown as
comparisons. Every number here is in `outputs/forecast.json` and is
recomputed by `src/check_forecast.py`.

## 13-week totals (BRL)

| model | 13-week total | 90% interval (total) | week-1 width | week-13 width |
|---|---:|---:|---:|---:|
| plain_naive (reported) | 3,180,782.67 | 1,223,551.14 – 5,138,014.20 | 136,782.40 | 491,263.58 |
| holt (comparison) | 3,570,464.10 | 1,671,364.54 – 5,469,563.66 | 132,719.80 | 478,528.06 |
| sarima (comparison) | 3,175,594.03 | 1,405,883.23 – 4,945,304.83 | 123,677.41 | 445,925.25 |

All three models agree the quarter is roughly **BRL 3.2–3.6 million**,
but the intervals are wide: even the reported forecast could plausibly
be as low as BRL 1,223,551.14 or as high as BRL 5,138,014.20. That width
is the honest story of an 85-week series — the backtest already showed
error roughly doubling from 1 week out (14.02% MAPE) to 8 weeks out
(28.98% MAPE), and a 13-week horizon is further still.

## The reported forecast, week by week (plain_naive)

Plain naive forecasts the last observed week (BRL 244,675.59, week
starting 2018-08-13) flat for all 13 weeks. The point never moves;
the interval does — that is the whole point of this block.

| week starting | horizon | point (BRL) | lower 90% (BRL) | upper 90% (BRL) | interval width (BRL) |
|---|---:|---:|---:|---:|---:|
| 2018-08-20 | 1 | 244,675.59 | 176,284.39 | 313,066.79 | 136,782.40 |
| 2018-08-27 | 2 | 244,675.59 | 147,955.82 | 341,395.36 | 193,439.54 |
| 2018-09-03 | 3 | 244,675.59 | 126,218.55 | 363,132.63 | 236,914.08 |
| 2018-09-10 | 4 | 244,675.59 | 107,893.19 | 381,457.99 | 273,564.80 |
| 2018-09-17 | 5 | 244,675.59 | 91,748.21 | 397,602.97 | 305,854.76 |
| 2018-09-24 | 6 | 244,675.59 | 77,152.04 | 412,199.14 | 335,047.10 |
| 2018-10-01 | 7 | 244,675.59 | 63,729.48 | 425,621.70 | 361,892.22 |
| 2018-10-08 | 8 | 244,675.59 | 51,236.06 | 438,115.12 | 386,879.06 |
| 2018-10-15 | 9 | 244,675.59 | 39,501.98 | 449,849.20 | 410,347.22 |
| 2018-10-22 | 10 | 244,675.59 | 28,403.62 | 460,947.56 | 432,543.94 |
| 2018-10-29 | 11 | 244,675.59 | 17,847.63 | 471,503.55 | 453,655.92 |
| 2018-11-05 | 12 | 244,675.59 | 7,761.52 | 481,589.66 | 473,828.14 |
| 2018-11-12 | 13 | 244,675.59 | 0.00 | 491,263.58 | 491,263.58 |

Week 13's lower bound is clipped at zero (revenue cannot be negative)
— the only clip in the reported forecast. The interval width grows
from BRL 136,782.40 in week 1 to BRL 491,263.58 in week 13 (3.6x):
**the last three weeks (29 Oct – 12 Nov) are the most uncertain**,
with lower bounds under BRL 18,000 and upper bounds near BRL 490,000.
For stocking, that means: even week 1 is a range (width 55.9% of the
point), so order the early weeks in stages and treat weeks 10–13 as
a range to plan around, not a number to order against (the stocking
memo, Phase C block 2, works from exactly this).

## What the intervals mean (the method, in plain English)

A 90% prediction interval means: if the future behaved like the past,
the actual week would land inside the interval about 9 times out of
10. The half-width is **1.645 × sigma × sqrt(horizon)**, where sigma is
the model's own one-step-ahead error spread (plain naive: the standard
deviation of week-to-week changes, BRL 41,578.90; Holt BRL 40,343.96;
SARIMA BRL 37,595.26). The sqrt(horizon) is why the interval widens:
uncertainty compounds the further out you look, it does not stay flat.
The same method is used for all three models so their widths are
directly comparable. The 13-week **total** interval uses the same
cumulative-shock logic: a shock in week i persists in every later
week, so it enters the total with weight (14 − i), giving a total
half-width of 1.645 × sigma × sqrt(819). Correction (my 18 Dec 2026
review): the first published version summed the 13 weekly bounds and
called that the total's 90% interval (BRL 935,732.49 – 5,427,745.25
for plain naive). That sum assumes every week lands at its bound
together and is not a 90% interval for the total; the corrected
interval is BRL 1,223,551.14 – 5,138,014.20, and the summed bounds
are kept in `outputs/forecast.json` only as a labelled diagnostic.

## Comparisons: Holt and SARIMA

- **Holt** (ETS, additive trend, no seasonality): rises steadily from
  BRL 257,328.70 in week 1 to BRL 291,973.47 in week 13 — it carries
  the series' upward trend forward. 13-week total BRL 3,570,464.10,
  about 12% above the reported forecast. It beat the 20.56% bar on
  the holdout (18.19% MAPE).
- **SARIMA** (order (1, 1, 1), seasonal (0, 1, 1, 52), AIC 2040.37):
  wobbles week to week (BRL 233,212.77 in week 1, BRL 253,607.67 in
  week 13) and lands at BRL 3,175,594.03 — almost identical to the
  reported total. It beat the bar on the holdout too (16.95% MAPE).
  Note, found while building this block: Phase B's SARIMA grid pick
  was a parameter-count tie-break, not a real AIC comparison —
  statsmodels' default `loglikelihood_burn` (106 states) is larger
  than the 85 observations, so its likelihood was identically 0.0
  and the optimiser never moved off the starting parameters. Phase
  B's SARIMA backtest MAPEs are still real forecasts measured
  against real actuals, so they stand; but this Phase C SARIMA is
  refit with `loglikelihood_burn=0` (verified live: log-likelihood
  −1016.19, AIC 2040.37), so its grid pick is a genuine AIC
  comparison. (Correction, Phase D block 2, 10 Dec 2026: the first
  version of this report quoted −1022.78 here — that is the
  log-likelihood of the (1, 1, 0) × (0, 1, 1, 52) entry, AIC
  2051.57, not the picked entry. The picked (1, 1, 1) ×
  (0, 1, 1, 52) entry is −1016.19 / AIC 2040.37, as the recompute in
  `src/validate.py` shows. No number in `outputs/forecast.json`
  changed.) The full grid AICs are in `outputs/forecast.json`.

## Why plain naive is the reported forecast

Selection was fixed in Phase B on the 17-origin rolling backtest,
never on the holdout alone: plain naive won at 21.92% overall MAPE
(Holt 23.99%, SARIMA 25.39%). The holdout is the cross-check, and on
it Holt (18.19%) and SARIMA (16.95%) both beat the 20.56% bar while
plain naive sits exactly on it (20.56%). That tension is stated, not
resolved by switching: the backtest covers 17 origins across the whole
series, the holdout is one summer stretch that rewards trend-followers.
So plain naive is reported, Holt and SARIMA are shown alongside with
their own intervals, and the reader can see all three totals agree
within ~12% — the disagreement is smaller than the intervals.
ETS with seasonality failed on 17 of 17 origins (85 points give only
1.6 seasonal cycles, so the seasonal component is weakly identified),
so it never entered the selection — the choice was among the models
that actually ran.

## Category splits (plain naive only)

A split is forecast at weekly grain only if it passes both gates:
mean weekly revenue ≥ BRL 5,000 AND at most 5 zero-revenue weeks out
of 85. **11 of 74 categories pass**; the other 63 are aggregated into
one `other_categories` series and forecast the same way, so the splits
sum exactly to the reported total (BRL 3,180,782.67). One excluded
group has no category name in the source at all (BRL 178,030.89 total,
BRL 2,094.48/week) — it is folded into `other_categories`, not dropped.

| category | 13-week total (BRL) | 90% interval (total, BRL) |
|---|---:|---:|
| beleza_saude | 410,167.42 | 157,780.40 – 662,554.44 |
| utilidades_domesticas | 270,875.28 | 132,152.07 – 409,598.49 |
| relogios_presentes | 257,586.81 | 0.00 – 540,520.62 |
| esporte_lazer | 254,279.87 | 78,204.97 – 430,354.77 |
| cama_mesa_banho | 243,360.78 | 19,501.67 – 467,219.89 |
| automotivo | 237,312.79 | 89,865.89 – 384,759.69 |
| moveis_decoracao | 168,248.34 | 7,930.61 – 328,566.07 |
| informatica_acessorios | 147,970.29 | 0.00 – 366,919.20 |
| brinquedos | 63,973.52 | 0.00 – 190,606.62 |
| cool_stuff | 57,121.22 | 0.00 – 184,216.24 |
| ferramentas_jardim | 53,080.43 | 0.00 – 206,721.57 |
| other_categories (63 thin categories) | 1,016,805.92 | 223,793.90 – 1,809,817.94 |

`other_categories` is the largest single line (32% of the total) —
that is itself a finding: a third of next quarter's revenue sits in
categories too thin to forecast individually at weekly grain. The
stocking memo (block 2) should treat it as a watch-list, not a line
to order against.

## Region splits (plain naive only)

Same gates. **7 of 27 states pass**; the other 20 are aggregated into
`other_states`. Splits sum exactly to the reported total
(BRL 3,180,782.67).

| state | 13-week total (BRL) | 90% interval (total, BRL) |
|---|---:|---:|
| SP | 1,493,488.75 | 778,500.85 – 2,208,476.65 |
| RJ | 443,407.12 | 78,108.74 – 808,705.50 |
| MG | 340,103.14 | 0.00 – 698,822.68 |
| SC | 154,711.31 | 23,987.23 – 285,435.39 |
| RS | 135,791.11 | 0.00 – 295,772.87 |
| PR | 130,725.27 | 0.00 – 280,944.20 |
| BA | 89,601.20 | 0.00 – 227,348.92 |
| other_states (20 thin states) | 392,954.77 | 0.00 – 840,388.77 |

São Paulo alone is 47% of the forecast — the quarter is a São Paulo
story with a long tail. Only SP, RJ and SC have total-interval lower
bounds above zero; the other states' intervals reach zero, because a
single state's weekly revenue is noisy. Split point totals sum
exactly to the reported total; split intervals deliberately do not
add up to the total interval, because split shocks partly cancel.

## The missing-2018-Q4 caveat, in plain English

There is **no 2018 Q4 in the data** to check this forecast against.
The source itself stops in August 2018 — daily order counts collapse
from 23 Aug 2018 because the extract was truncated, not because demand
collapsed. So this 13-week forecast runs into genuinely unseen
territory: the weeks it covers (late Aug to mid-Nov 2018) include the
run-up to November, and November 2017 was the biggest month in the
whole series (BRL 1,003,862.14, seasonal index 1.532 (per-day basis)). If a November
spike happened again in 2018, none of these three models would catch
it — plain naive is flat by construction, Holt only extends the trend,
and SARIMA's seasonal signal rests on a single November. The forecast
is the best the 85 weeks support; it is not a promise about Q4.

## Files

- `src/forecast.py` — this run (models, intervals, splits, charts)
- `src/check_forecast.py` — checks as code (run it: exit 0 = all pass)
- `outputs/forecast.json` — every number in this report
- `outputs/forecast_chart.png` — history + forecast with shaded intervals
- `outputs/forecast_by_category.png` — 13-week totals by category
- `data/category_weekly_series.csv`, `data/region_weekly_series.csv` —
  the split series built for this block (same restated basis and window
  as the model series; both sum to BRL 13,312,577.43)
