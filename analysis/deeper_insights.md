# F3 Phase D (block 2) — Deeper insights on the validated numbers

**Date:** 10 December 2026. **Method:** every figure below is
recomputed by `src/deeper_insights.py` from the `data/` CSVs and the
stored model outputs, and written to `outputs/deeper_insights.json`.
Nothing here is hand-typed. Plain-naive per-horizon MAPEs are
recomputed from the weekly series itself (and match the stored
backtest to 0.00 pp); Holt is refit per origin with fresh code;
holdout MAPEs are recomputed from the stored holdout forecasts and
actuals. Holt/SARIMA per-horizon MAPEs are the stored backtest
values, already cross-checked to 0.00 pp by the independent recompute
in `src/validate.py` (`outputs/validation.json`) — they are quoted,
not refit, here. No published number changes in this block.

## (a) Error growth by horizon — the 13-week forecast's honest error band

Plain naive's MAPE, recomputed from the series over the 17 origins:

| horizon | 1 | 2 | 3 | 4 | 5 | 6 | 7 | 8 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| MAPE | 14.02% | 19.68% | 21.72% | 22.08% | 21.52% | 21.74% | 25.63% | 28.98% |

Error roughly doubles: **14.02% at 1 week → 28.98% at 8 weeks
(+14.96 pp, 2.07×)**. The growth is not perfectly smooth (week 5
dips to 21.52% from 22.08% at week 4), but the direction is
unmistakable, and it holds for every model — Holt 14.83% → 31.27%
(2.11×), SARIMA 17.61% → 31.54% (1.79×). No model gets *better*
further out; the seasonal-naive is the only flat one, and it is flat
at ~50%.

A straight line through plain naive's eight horizons rises
**1.59 pp per week** (intercept 14.74%). Extended to horizon 13 it
implies **MAPE ≈ 35.48%** at 13 weeks out. Applied to the reported
13-week total (BRL 3,180,782.67), that is an honest error band of
**BRL 2,052,312.92 – 4,309,252.42** (±BRL 1,128,469.75).

Two cautions, stated plainly. First, the extrapolation is a straight
line through eight noisy points, not a law — it is a second lens, not
a replacement for the prediction interval. Second, the 90%
prediction interval is *wider* than this band
(BRL 1,223,551.14 – 5,138,014.20): the interval already assumes the
error keeps compounding (its half-width grows with √horizon), while
the MAPE extrapolation only carries the average error rate forward.
The interval is the honest statement; the MAPE band is the
cross-check that says the interval is not overstating the
uncertainty. Either way, the conclusion is the same: **the last
weeks of the forecast are a range, not a number** — see (d).

## (b) The holdout-vs-backtest tension — and why selection stays on the backtest

The tension is real, and it is close. On the 17-origin backtest,
plain naive beats Holt **9 origins to 8** — barely. Its overall
(mean) MAPE wins 21.92% to 23.99%, but the *median* per-origin
MAPE actually favours Holt (19.24% vs 20.03%). Plain naive's mean
edge comes from the tails: origins 70–72, where both models are
terrible (plain naive 59.01% / 48.25% / 28.33%; Holt 58.08% /
57.45% / 41.92%) and plain naive loses by less. The worst origin for
both is origin 70 (plain naive 59.01%, Holt 58.08%).

The mechanism behind the holdout result is now visible in the
recompute. Split the 17 origins by what the actuals did in their
8-week window: **8 windows rose** (last-4-week mean above the
first-4-week mean) and **9 fell**. Holt wins **6 of the 8 rising windows**;
plain naive wins **7 of the 9 falling windows**. Trend-following
helps exactly when the future rises through the window — and the
holdout is a rising window: its first four weeks averaged
BRL 179,105.17, its last four BRL 258,667.64, a **+44.4%** rise
inside eight weeks. The holdout *is* origin 76 (the last
origin), and on it Holt scores 18.19% and SARIMA 16.95% against
plain naive's 20.56%.

So the holdout does not contradict the backtest — it samples the
half of the world where trend-followers win. Selection stays on the
backtest for three reasons, all recomputed, none a judgement call:
there are **17 origins against 1**; the pre-registered criterion
was overall (mean) MAPE, which plain naive wins; and the holdout
was never the selection evidence — it is the cross-check, and it
cross-checks by showing the disagreement is small (all three
models' 13-week totals agree within ~12%). What the closeness
*does* change is the confidence language: plain naive is the
reported forecast on the stated criterion, not because it is
clearly the better model. If a future backtest with more data
flips the mean, the selection should flip with it.

## (c) Category concentration — which flags matter in money terms

Flag counts hide the money. Seven STOCK UP categories sounds like
"most of the catalogue", but in money terms:

- The **7 STOCK UP categories total BRL 1,648,218.00 — 51.8% of the
  forecast**. The other 48.2% is WATCH or HOLD lines plus the
  watch-list aggregate.
- The extra stock the STOCK UP flags actually imply — forecast pace
  minus recent pace, over 13 weeks — is **BRL 361,999.56**. That is
  the money at stake in the flags, not the BRL 1.65 million total:
  most of the STOCK UP total would be ordered anyway at the recent
  pace.
- The biggest STOCK UP *line* is **beleza_saude (BRL 410,167.42)**,
  but the biggest *incremental* order is **automotivo
  (+BRL 85,123.22 over its recent pace**, on a BRL 237,312.79
  total). Ranked by total, beleza_saude looks first; ranked by the
  extra cash the flag commits, automotivo is first.
- The three biggest named categories (beleza_saude,
  utilidades_domesticas, relogios_presentes) total
  **BRL 938,629.51 — 29.5% of the forecast**, still less than the
  `other_categories` aggregate (**BRL 1,016,805.92, 32.0%**). A
  third of the quarter cannot be ordered by category at all.
- The HOLD advice is small money: **ferramentas_jardim is
  BRL 53,080.43 (1.7% of the total)** and the HOLD region **BA is
  BRL 89,601.20 (2.8%)**. Holding them back correctly matters for
  discipline, not for the quarter's cash.

Regions concentrate harder than categories. The **3 STOCK UP
regions (SP, RJ, SC) total BRL 2,091,607.18 — 65.8% of the
forecast**, with **BRL 522,492.88** of incremental stock implied.
São Paulo alone is **BRL 1,493,488.75 (47.0%)**, and its
incremental alone is **BRL 353,492.62** — 97.6% of the
BRL 361,999.56 the STOCK UP categories imply between them. In
plain terms: **nearly all the extra stock this memo recommends
sits in one state**. Get SP's reorder right and the memo has done
its job; get SP wrong and no correct call on the other six states
repairs it.

## (d) The interval-width story — what 3.59× means for a stocking decision

The reported forecast's interval widens from **BRL 136,782.40 in
week 1 to BRL 491,263.58 in week 13 — 3.59×**. As a share of the
point forecast (BRL 244,675.59 every week), that is **55.9% in
week 1 and 200.8% in week 13**: by the last week, the interval is
twice as wide as the number it surrounds. Week 13's interval is
**BRL 0.00 – 491,263.58** — the lower bound has been clipped at
zero, so the honest statement for that week is "somewhere between
nothing and double the forecast". The total-level interval is
**BRL 1,223,551.14 – 5,138,014.20**, a width of
**BRL 3,914,463.06 — 123.1% of the total itself**. Holt (3.61×)
and SARIMA (3.61×) widen at the same rate; no model escapes it.

In plain language for whoever places the order: the first 4–5
weeks can be ordered against the point forecast, because the
interval there is narrower than the number. From **week 11** on,
the lower bound drops under 10% of the point forecast
(BRL 17,847.63 against a BRL 244,675.59 point in week 11, then
BRL 7,761.52, then zero) — ordering a full 13-week quantity
against the point would mean committing cash to weeks where the
model itself says the true figure could be a tenth of the order,
or double it. That is why the memo says stage orders in small
batches and re-check weekly: the interval is not decoration, it is
the instruction.

## (e) What would change the answer

Three sensitivities, all recomputed:

**1. The whole quarter hangs on one week.** The reported forecast
is flat — exactly 13 × the last observed week
(BRL 244,675.59 × 13 = BRL 3,180,782.67). If the last week had
been the recent 8-week run-rate instead (BRL 218,886.40/week),
the total would be **BRL 2,845,523.20 — BRL 335,259.47 lower
(−10.54%)**. If it had been the last-4-week pace
(BRL 258,667.64/week), the total would be **BRL 3,362,679.32 —
BRL 181,896.65 higher (+5.72%)**. One strong or soft week moves
the quarter by a tenth either way, and the last week *was*
strong (above both run-rates). A forecaster who distrusts the
last week should use the 8-week run-rate total as the downside
case — it is already computed, not a new model.

**2. A real Q4 2018 would matter — but barely for this total.**
November 2017 was the biggest month in the series
(BRL 1,003,862.14, 1.532× on a per-day basis (complete-month mean BRL 663,193.14)), and
its four Monday-start weeks averaged BRL 251,323.25. Only two of
the 13 forecast weeks fall in November (starting 5 and 12 Nov),
and the flat forecast (BRL 244,675.59/week) already sits near the
November-2017 pace — so if those two weeks repeated November
2017 exactly, the total would rise by only **BRL 13,295.32
(+0.42%)**. The missing-2018-Q4 caveat is not that this total
would jump; it is that a *full* Q4 forecast — Black Friday week,
the December run-up — would be a different exercise, and the
November spike is evidenced by exactly **one November** in the
data. One observation is not a seasonal pattern; it is an
anecdote with a number attached.

**3. One more year of data would change what can be estimated.**
The series has **85 weeks = 1.63 seasonal cycles**. One more
year (137 weeks = 2.63 cycles) crosses the line statsmodels
needs — ETS with seasonality requires two full cycles to
initialise, which is why it failed on 17 of 17 origins here —
and it would give SARIMA a second November instead of one. The
models that *could* use seasonality are the ones this series
cannot test; that is the concrete cost of the short series, and
the concrete reason the reported forecast is the simplest model
that actually runs.

## Files

- `src/deeper_insights.py` — this run (recomputes every figure
  above from the data + stored outputs)
- `src/check_deeper_insights.py` — checks as code (run it: exit 0
  = all pass)
- `outputs/deeper_insights.json` — every number in this report
- `analysis/deeper_insights.md` — this report
