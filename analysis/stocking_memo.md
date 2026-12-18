# F3 Phase C (block 2) — Stocking memo: what to stock, what to hold back

**Forecast window:** 13 weeks, 20 Aug – 12 Nov 2018 (Monday-start weeks).
**Reported forecast:** plain naive, **BRL 3,180,782.67** for the 13 weeks
(90% interval BRL 1,223,551.14 – BRL 5,138,014.20). Holt
(BRL 3,570,464.10) and SARIMA (BRL 3,175,594.03) are comparisons only.
Every number in this memo is recomputed from `outputs/forecast.json`
and the split series by `src/stock_memo.py` and checked by
`src/check_stock_memo.py` — nothing here is hand-typed from memory.
The full numbers live in `outputs/stocking_memo.json`; the flag tables
below are the generated tables from `outputs/stocking_memo_tables.md`,
quoted verbatim.

## The headline, in plain English

Next quarter's sales are forecast at about **BRL 3.18 million**.
But read the range, not just the number: the honest answer is
"somewhere between BRL 1.22 million and BRL 5.14 million". The
forecast is plain naive — it repeats the last observed week
(BRL 244,675.59, week starting 13 Aug 2018) flat for all 13 weeks.
The point forecast never moves; only the uncertainty grows. The
week-1 interval is BRL 136,782.40 wide; by week 13 it is
BRL 491,263.58 wide (3.6×). **Even week 1 is a range, so order the
early weeks in stages, and treat weeks 10–13 as a range to plan
around, not a number to order against.**

One more piece of context before the flags: the last week itself was
strong. The recent 8-week run-rate for the whole business is
BRL 218,886.40/week, and the last 4 weeks averaged
BRL 258,667.64/week — both the 8-week and 4-week paces sit around the
forecast weekly rate of BRL 244,675.59. So most "stock up" flags below
do not mean demand is exploding; they mean the last week was stronger
than the 8-week average, and the forecast carries that last week
forward. If the next real weeks come in soft, re-run the flags — they
are built to be re-run, not believed for a whole quarter.

## The flag rule

Each category's and each state's forecast weekly rate (its 13-week
total ÷ 13) is compared with its recent actual run-rate — the mean
weekly revenue over the **last 8 weeks of real data (25 Jun – 13 Aug
2018)**.

- **STOCK UP** — forecast weekly rate at least 10% above the recent
  pace (ratio ≥ 1.10). Stocking to the recent pace would under-supply
  the forecast.
- **HOLD** — recent pace at least 10% above the forecast weekly rate
  (ratio ≤ 0.90). Recent sales already run ahead of the forecast; do
  not top up, over-stock risk.
- **WATCH** — forecast and recent pace agree within 10%. Order to the
  forecast, re-check weekly.
- **Other categories / other states are always WATCH**, whatever the
  ratio: they are aggregates of thin splits — a watch-list, never an
  order line.
- **Interval width** is shown as a share of the 13-week total. Width
  ≥ 200% means the split's own forecast is very uncertain — stage
  orders in small batches and re-check weekly, whatever the flag says.

## Flags by category

| category | 13-week total (BRL) | share | forecast /week (BRL) | recent 8-week run-rate (BRL) | ratio | interval width | flag |
|---|---:|---:|---:|---:|---:|---:|:--|
| other_categories | 1,016,805.92 | 32.0% | 78,215.84 | 76,325.36 | 1.02 | 156% | WATCH |
| beleza_saude | 410,167.42 | 12.9% | 31,551.34 | 27,453.77 | 1.15 | 123% | STOCK UP |
| utilidades_domesticas | 270,875.28 | 8.5% | 20,836.56 | 15,565.98 | 1.34 | 102% | STOCK UP |
| relogios_presentes | 257,586.81 | 8.1% | 19,814.37 | 21,986.86 | 0.90 | 210% | WATCH |
| esporte_lazer | 254,279.87 | 8.0% | 19,559.99 | 13,577.22 | 1.44 | 138% | STOCK UP |
| cama_mesa_banho | 243,360.78 | 7.7% | 18,720.06 | 14,745.95 | 1.27 | 184% | STOCK UP |
| automotivo | 237,312.79 | 7.5% | 18,254.83 | 11,706.89 | 1.56 | 124% | STOCK UP |
| moveis_decoracao | 168,248.34 | 5.3% | 12,942.18 | 11,659.60 | 1.11 | 191% | STOCK UP |
| informatica_acessorios | 147,970.29 | 4.7% | 11,382.33 | 10,917.31 | 1.04 | 248% | WATCH |
| brinquedos | 63,973.52 | 2.0% | 4,921.04 | 4,230.47 | 1.16 | 298% | STOCK UP |
| cool_stuff | 57,121.22 | 1.8% | 4,393.94 | 4,868.70 | 0.90 | 322% | WATCH |
| ferramentas_jardim | 53,080.43 | 1.7% | 4,083.11 | 5,848.28 | 0.70 | 389% | HOLD |

**7 STOCK UP, 1 HOLD, 4 WATCH** (of 12 lines, including the watch-list).

Why each flag — one line each:

- **other_categories — WATCH.** Watch-list: aggregate of 63 thin
  categories — never an order line. Order the named splits only;
  review this aggregate monthly.
- **beleza_saude — STOCK UP.** Forecast 31,551.34/week runs 15%
  above the recent 27,453.77/week pace — stocking to the recent pace
  under-supplies the forecast.
- **utilidades_domesticas — STOCK UP.** Forecast 20,836.56/week runs
  34% above the recent 15,565.98/week pace — stocking to the recent
  pace under-supplies the forecast.
- **relogios_presentes — WATCH.** Forecast 19,814.37/week is within
  10% of the recent 21,986.86/week pace — order to the forecast,
  re-check weekly. Very wide interval — stage orders in small batches,
  re-check weekly. (Ratio 0.90 — right on the edge of HOLD; if the
  next real week is soft, this flips to HOLD.)
- **esporte_lazer — STOCK UP.** Forecast 19,559.99/week runs 44%
  above the recent 13,577.22/week pace — stocking to the recent pace
  under-supplies the forecast.
- **cama_mesa_banho — STOCK UP.** Forecast 18,720.06/week runs 27%
  above the recent 14,745.95/week pace — stocking to the recent pace
  under-supplies the forecast.
- **automotivo — STOCK UP.** Forecast 18,254.83/week runs 56% above
  the recent 11,706.89/week pace — stocking to the recent pace
  under-supplies the forecast.
- **moveis_decoracao — STOCK UP.** Forecast 12,942.18/week runs 11%
  above the recent 11,659.60/week pace — stocking to the recent pace
  under-supplies the forecast. (The weakest STOCK UP — ratio 1.11,
  just over the line; treat as a light top-up, not a big order.)
- **informatica_acessorios — WATCH.** Forecast 11,382.33/week is
  within 10% of the recent 10,917.31/week pace — order to the
  forecast, re-check weekly. Very wide interval — stage orders in
  small batches, re-check weekly.
- **brinquedos — STOCK UP.** Forecast 4,921.04/week runs 16% above
  the recent 4,230.47/week pace — stocking to the recent pace
  under-supplies the forecast. Very wide interval — stage orders in
  small batches, re-check weekly.
- **cool_stuff — WATCH.** Forecast 4,393.94/week is within 10% of the
  recent 4,868.70/week pace — order to the forecast, re-check weekly.
  Very wide interval — stage orders in small batches, re-check weekly.
  (Ratio 0.90 — right on the edge of HOLD, like relogios_presentes.)
- **ferramentas_jardim — HOLD.** Recent pace 5,848.28/week runs 30%
  above the forecast 4,083.11/week — do not top up; over-stock risk.
  Very wide interval — stage orders in small batches, re-check weekly.

**Reorder priority (named categories, highest ratio first):**
1. automotivo, 2. esporte_lazer, 3. utilidades_domesticas,
4. cama_mesa_banho, 5. brinquedos, 6. beleza_saude,
7. moveis_decoracao, 8. informatica_acessorios, 9. cool_stuff,
10. relogios_presentes, 11. ferramentas_jardim.
(`other_categories` has no rank — it is a watch-list, not an order
line.) Work the list top-down when warehouse space or cash is limited:
the top of the list is where the forecast most exceeds what recent
sales would have you stock.

## Flags by region

| state | 13-week total (BRL) | share | forecast /week (BRL) | recent 8-week run-rate (BRL) | ratio | interval width | flag |
|---|---:|---:|---:|---:|---:|---:|:--|
| SP | 1,493,488.75 | 47.0% | 114,883.75 | 87,692.01 | 1.31 | 96% | STOCK UP |
| RJ | 443,407.12 | 13.9% | 34,108.24 | 24,922.62 | 1.37 | 165% | STOCK UP |
| other_states | 392,954.77 | 12.4% | 30,227.29 | 43,294.45 | 0.70 | 214% | WATCH |
| MG | 340,103.14 | 10.7% | 26,161.78 | 24,101.67 | 1.08 | 206% | WATCH |
| SC | 154,711.31 | 4.9% | 11,900.87 | 8,086.47 | 1.47 | 169% | STOCK UP |
| RS | 135,791.11 | 4.3% | 10,445.47 | 11,082.43 | 0.94 | 218% | WATCH |
| PR | 130,725.27 | 4.1% | 10,055.79 | 10,959.92 | 0.92 | 215% | WATCH |
| BA | 89,601.20 | 2.8% | 6,892.40 | 8,746.83 | 0.79 | 254% | HOLD |

**3 STOCK UP, 1 HOLD, 4 WATCH** (of 8 lines, including the watch-list).

Why each flag — one line each:

- **SP — STOCK UP.** Forecast 114,883.75/week runs 31% above the
  recent 87,692.01/week pace — stocking to the recent pace
  under-supplies the forecast.
- **RJ — STOCK UP.** Forecast 34,108.24/week runs 37% above the
  recent 24,922.62/week pace — stocking to the recent pace
  under-supplies the forecast.
- **other_states — WATCH.** Watch-list: aggregate of 20 thin states —
  never an order line. Order the named splits only; review this
  aggregate monthly. (Its ratio is 0.70, which would be HOLD on the
  number alone — the watch-list rule overrides it, because the
  aggregate mixes 20 different states and no single order can serve
  it.)
- **MG — WATCH.** Forecast 26,161.78/week is within 10% of the recent
  24,101.67/week pace — order to the forecast, re-check weekly. Very
  wide interval — stage orders in small batches, re-check weekly.
  (Ratio 1.08 — just under the STOCK UP line; the next strong week
  flips it.)
- **SC — STOCK UP.** Forecast 11,900.87/week runs 47% above the
  recent 8,086.47/week pace — stocking to the recent pace
  under-supplies the forecast.
- **RS — WATCH.** Forecast 10,445.47/week is within 10% of the recent
  11,082.43/week pace — order to the forecast, re-check weekly. Very
  wide interval — stage orders in small batches, re-check weekly.
- **PR — WATCH.** Forecast 10,055.79/week is within 10% of the recent
  10,959.92/week pace — order to the forecast, re-check weekly. Very
  wide interval — stage orders in small batches, re-check weekly.
- **BA — HOLD.** Recent pace 8,746.83/week runs 21% above the forecast
  6,892.40/week — do not top up; over-stock risk. Very wide interval
  — stage orders in small batches, re-check weekly.

**Reorder priority (named states, highest ratio first):**
1. SC, 2. RJ, 3. SP, 4. MG, 5. RS, 6. PR, 7. BA.
(`other_states` has no rank.) São Paulo alone is 47% of the forecast
— the quarter is a São Paulo story with a long tail. Get SP right
first; the other six named states together are smaller than SP alone.

## What to stock, what to hold back

**Stock up first:** automotivo, esporte_lazer, utilidades_domesticas,
cama_mesa_banho — the four categories where the forecast runs 27–56%
above the recent pace — and beleza_saude, the largest named category
(BRL 410,167.42, 12.9% of the total). In São Paulo, Rio de Janeiro
and Santa Catarina, stock to the forecast, not to the recent average:
those three states' forecasts run 31–47% above their recent paces.

**Hold back:** ferramentas_jardim (recent pace 30% above the
forecast) and Bahia (recent pace 21% above the forecast). Let existing
stock run down before re-ordering either.

**Stage, don't bulk-order:** every split except beleza_saude,
utilidades_domesticas, esporte_lazer, cama_mesa_banho, automotivo and
SP has an interval wider than twice its own 13-week total. The honest
way to use these flags is: order the first 4–5 weeks' worth now, then
re-check against real sales each week and re-run the flags. A single
13-week bulk order would be ordering against a number the model
itself says could be off by more than half.

## What the forecast cannot say

**There is no 2018 Q4 in the data.** The source itself stops in
August 2018 — daily order counts collapse from 23 Aug 2018 because
the extract was cut off, not because demand collapsed. So this
13-week forecast runs into genuinely unseen territory: the weeks it
covers (late Aug to mid-Nov 2018) include the run-up to November, and
November 2017 was the biggest month in the whole series
(BRL 1,003,862.14, seasonal index 1.532 (per-day basis)). If a November spike happened
again in 2018, **none of these three models would catch it** — plain
naive is flat by construction, Holt only extends the trend, and
SARIMA's seasonal signal rests on a single November. The forecast is
the best the 85 weeks support; it is not a promise about Q4. Keep a
November buffer and re-forecast the moment real November data exists.

**The flat forecast hides the trend.** The series grew 113.3% from
its first half to its second, yet plain naive assumes next quarter
equals the last week. Holt, which carries the trend forward, puts the
quarter 12% higher (BRL 3,570,464.10); SARIMA agrees with plain naive
(BRL 3,175,594.03). All three agree the quarter is roughly
BRL 3.2–3.6 million — the disagreement between models is smaller than
the intervals. And the backtest is honest about the limits: plain
naive's error was 21.92% overall across 17 origins, roughly doubling
from 1 week out (14.02% MAPE) to 8 weeks out (28.98% MAPE), and a
13-week horizon is further still.

**One third of the quarter cannot be ordered by category.**
Other categories (BRL 1,016,805.92) is 32% of the forecast and other
states (BRL 392,954.77) is 12%. Those are 63 small categories and 20
small states the weekly data is too thin to forecast one by one.
Order the named splits, watch the aggregates monthly, and do not let
a single bulk order stand in for 63 small categories or 20 small
states.

## Method & files

- **Model:** plain naive, selected on the 17-origin rolling backtest
  (overall MAPE 21.92%); Holt and SARIMA are comparisons only.
  ETS with seasonality failed on 17 of 17 origins in the backtest
  (85 points give only 1.6 seasonal cycles), so it never entered
  model selection.
- **SARIMA caveat (added Phase D block 2, 10 Dec 2026):** the Phase B
  SARIMA AIC picks used statsmodels' default `loglikelihood_burn` —
  a parameter-count tie-break, not a real AIC comparison, because
  the default burn (106 states) exceeds the 85 observations and
  zeroes the likelihood. The Phase C refit with
  `loglikelihood_burn=0` gives AIC 2040.37 / log-likelihood
  −1016.19 for the picked (1, 1, 1)×(0, 1, 1, 52) entry; see
  `analysis/forecast.md`. The backtest MAPEs are real forecasts
  measured against real actuals, so they stand.
- **Revenue basis:** SUM(price) excluding cancelled / unavailable
  orders — BRL 13,494,400.74 over the full history,
  BRL 13,312,577.43 in the 85-week modelled series (2017-01-02 →
  2018-08-13). Freight is delivery cost, kept separate.
- **Run-rates:** mean weekly revenue over the last 8 weeks of the real
  split series (25 Jun – 13 Aug 2018); last-4-week means are in
  `outputs/stocking_memo.json` as context.
- **Split gates (block 1):** a split is forecast at weekly grain only
  if mean weekly revenue ≥ BRL 5,000 and at most 5 zero-revenue weeks
  out of 85 — 11 of 74 categories and 7 of 27 states pass; the rest
  are aggregated into `other_categories` / `other_states`, including
  one group with no category name in the source at all
  (BRL 178,030.89 total).
- **Files:** `src/stock_memo.py` (this run — computes the flags, the
  chart and the PDF), `src/check_stock_memo.py` (checks as code, exit
  0 = all pass), `outputs/stocking_memo.json` (every number in this
  memo), `outputs/stocking_memo_tables.md` (the generated flag tables
  quoted above), `outputs/stocking_flags.png` (category chart),
  `outputs/stocking_memo.pdf` (this memo as a 2-page PDF).
