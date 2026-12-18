# F3 Phase D (block 1) — Validation: every headline reconciled a second way

**Date:** 9 December 2026. **Method:** `src/validate.py` re-derives every
Phase B/C headline from the `data/` CSVs (read with the `csv` module,
direct arithmetic) and from the F1 model database — never by importing
`backtest.py`, `forecast.py` or `stock_memo.py`. The fitted models
(Holt / SARIMA / ETS) are refit from the series with new code, so a bug
in the first implementation cannot silently survive into the check.
`src/check_validation.py` turns the recomputes into assertions
(**485 checks, 0 failures**). Every recomputed number lives in
`outputs/validation.json`.

## Verdict

**Every numeric headline reproduces exactly.** Backtest MAPEs,
holdout MAPEs, forecast totals and intervals, split totals, run-rates,
ratios, flags and rankings — all match the published values to the
cent / hundredth of a percent (max absolute difference BRL 0.00 on
totals, 0.00 pp on MAPEs; holdout forecast values differ by at most
BRL 0.005, which is the stored 2-decimal rounding). No published
number had to change.

**Four findings, all in the documentation, none in the numbers**
(F1–F4 below). One of them (F1) is a wrong figure in a sentence in
`analysis/forecast.md` — the log-likelihood quoted there belongs to a
different grid entry. The figures in the JSONs are all correct.

## (a) Backtest MAPEs — independent recompute (17 origins, horizons 1–8)

| model | overall MAPE, first value | recomputed | diff |
|---|---:|---:|---:|
| plain_naive | 21.92% | 21.92% | 0.00 pp |
| holt_damped | 23.21% | 23.21% | 0.00 pp |
| holt | 23.99% | 23.99% | 0.00 pp |
| sarima | 25.39% | 25.39% | 0.00 pp |
| trend | 26.42% | 26.42% | 0.00 pp |
| seasonal_naive | 50.50% | 50.50% | 0.00 pp |

All 48 per-horizon MAPEs (6 models × 8 horizons) also match to 0.00 pp.
Ranking and selection reproduce exactly: plain_naive first, then
holt_damped, holt, sarima, trend, seasonal_naive. ETS with seasonality
fails on **17 of 17 origins** in the recompute too, with the same
message ("Cannot compute initial seasonals using heuristic method with
less than two full seasonal cycles in the data."). SARIMA's per-origin
grid pick is re-derived with the default `loglikelihood_burn`
(log-likelihood 0.0, AIC 6.00/8.00 — a parameter-count tie-break, as
Phase C already documented).

## (b) Holdout MAPEs — same 8 weeks as Phase A, vs the 20.56% bar

| model | holdout MAPE, first value | recomputed | diff | vs bar |
|---|---:|---:|---:|:---|
| plain_naive | 20.56% | 20.56% | 0.00 pp | on the bar |
| seasonal_naive | 45.83% | 45.83% | 0.00 pp | above |
| trend | 27.11% | 27.11% | 0.00 pp | above |
| holt | 18.19% | 18.19% | 0.00 pp | beats bar |
| holt_damped | 20.52% | 20.52% | 0.00 pp | beats bar |
| sarima | 16.95% | 16.95% | 0.00 pp | beats bar |

Holdout forecast values reproduce to within BRL 0.005 (stored rounding).
The holdout SARIMA pick re-derives as order (1, 1, 0) × (0, 1, 1, 52),
AIC 6.00, log-likelihood 0.0 — the default-burn tie-break again, not a
real AIC comparison. The holdout actuals are confirmed to be the series
tail (last 8 weeks). ETS seasonal fails on the holdout split with the
same message.

## (c) 13-week forecast totals — recomputed from the series tail + model rules

| model | 13-week total, first value | recomputed | diff | residual sigma |
|---|---:|---:|---:|---:|
| plain_naive (reported) | 3,180,782.67 | 3,180,782.67 | 0.00 | 41,578.90 |
| holt | 3,570,464.10 | 3,570,464.10 | 0.00 | 40,343.96 |
| sarima | 3,175,594.03 | 3,175,594.03 | 0.00 | 37,595.26 |

All 39 weekly points, lower bounds and upper bounds (3 models × 13
weeks) match to BRL 0.00, as do the total lower/upper bounds
(plain naive BRL 1,223,551.14 – 5,138,014.20; Holt BRL 1,671,364.54 –
5,469,563.66; SARIMA BRL 1,405,883.23 – 4,945,304.83) and the clipped
lower-bound counts (plain naive 1, Holt 0, SARIMA 0). The SARIMA refit
with `loglikelihood_burn=0` re-derives the same grid pick —
order (1, 1, 1) × (0, 1, 1, 52), **AIC 2040.37**, log-likelihood
**−1016.19** — and the same six grid AICs (2040.37, 2051.57, 2049.60,
2040.45, 2055.92, 2049.72). See finding F1 for the one wrong number
this touches in the text.

**Splits:** all 12 category totals and all 8 region totals reproduce to
BRL 0.00, with their interval bounds and clipped-bound counts. Category
splits sum to BRL 3,180,782.67 and region splits sum to
BRL 3,180,782.67 — exactly the reported total in both cases.

## (d) Stocking flags — recomputed from the split CSVs

Every category and region flag re-derives from the rule: forecast
weekly rate (the split's last value — plain naive is flat, and it
agrees with total ÷ 13 to the cent) vs the last-8-week run-rate from
the split CSVs. All 20 run-rates (8-week and 4-week), all 20 ratios,
all 20 shares of total, all 20 interval-width shares, all 20 flags and
all 18 reorder priorities match. Flag counts reproduce:
categories **7 STOCK UP / 1 HOLD / 4 WATCH**, regions
**3 STOCK UP / 1 HOLD / 4 WATCH**. Reorder priority reproduces:
categories automotivo, esporte_lazer, utilidades_domesticas,
cama_mesa_banho, brinquedos, beleza_saude, moveis_decoracao,
informatica_acessorios, cool_stuff, relogios_presentes,
ferramentas_jardim; regions SC, RJ, SP, MG, RS, PR, BA.
Overall context reproduces: recent 8-week run-rate BRL 218,886.40,
recent 4-week run-rate BRL 258,667.64, last week BRL 244,675.59.

## (e) Series totals + stub reconciliation (incl. a second source)

| check | value |
|---|---:|
| weekly series sum (85 weeks) | BRL 13,312,577.43 ✓ |
| monthly series sum (20 months) | BRL 13,312,577.43 ✓ (same total) |
| weekly series orders | 96,731 ✓ |
| 2016 stub (weekly + monthly) | BRL 44,726.06 ✓ |
| tail stub (weekly + monthly) | BRL 137,097.25 ✓ |
| series + stubs | BRL 13,494,400.74 ✓ |
| F1 model DB, read-only second source (SUM(price) excl. canceled/unavailable, 112,101 rows) | BRL 13,494,400.74 ✓ |

## Forecast sanity checks

- **No negative weeks anywhere:** all points and all lower/upper bounds
  are ≥ 0 — 39 total-level weekly points (3 models × 13 weeks) and
  260 split weekly points (20 splits × 13 weeks), bounds included.
- **Intervals widen with horizon:** widths are non-decreasing across
  all 13 weeks for every model and every split. Week-13 width vs
  week-1 width: plain naive 3.59× (BRL 136,782.40 → 491,263.58),
  Holt 3.61×, SARIMA 3.61×. Split ratios run 2.31×–3.61× — the low
  end is splits whose lower bounds clip at zero, which compresses
  the week-13 width; the widening itself still holds every week.
- **Lower ≤ point ≤ upper every week**, for every model and split.
- **Forecast rate vs history:** the reported weekly rate
  (BRL 244,675.59) is 1.56× the historical weekly mean
  (BRL 156,618.56) and 0.60× the best week ever (BRL 405,241.17) —
  high because the last week was strong, not absurd. Holt 1.75×,
  SARIMA 1.56× the historical mean. No split's forecast week exceeds
  5× its own mean (worst: utilidades_domesticas at 2.88× — its last
  week was unusually strong; the ratio is real, from the data).
- **Backtest error is honest about the short series:** plain naive
  MAPE roughly doubles from 1 week out (14.02%) to 8 weeks out
  (28.98%), and the 13-week horizon is further still. The holdout is
  one summer stretch (Jun–Aug 2018) — it rewards trend-followers,
  which is why Holt and SARIMA beat the bar there while plain naive
  wins the 17-origin backtest. Selection stays on the backtest.

## Honest-limits audit (text check across the project files)

| file | names SARIMA numbers | SARIMA burn note | ETS-seasonal failure stated | missing-2018-Q4 caveat |
|---|:---:|:---:|:---:|:---:|
| PLAN.md | yes | yes | yes | yes |
| README.md | yes | yes | yes | yes |
| analysis/backtest.md | yes | **no — F2** | yes | yes |
| analysis/forecast.md | yes | yes | **no — F3** | yes |
| analysis/stocking_memo.md | yes | **no — F2** | **no — F3** | yes |
| analysis/diagnostics.md | no (Phase A, predates SARIMA) | n/a | n/a | yes |
| outputs/backtest.json | yes | **no — F2** | n/a (JSON) | n/a (JSON) |
| outputs/forecast.json | yes | yes | n/a (JSON) | n/a (JSON) |
| outputs/stocking_memo.json | yes | **no — F2** | n/a (JSON) | n/a (JSON) |

The missing-2018-Q4 caveat is in every document that should carry it.

## Findings (reported plainly — no earlier number was changed)

- **F1 — Wrong log-likelihood in `analysis/forecast.md` (and a confused
  comment in `src/forecast.py`).** The forecast report says the refit
  SARIMA was "verified live: log-likelihood −1022.78, AIC 2040.37".
  The recompute shows −1022.78 is the log-likelihood of the
  **(1, 1, 0) × (0, 1, 1, 52)** grid entry (AIC 2051.57); the picked
  entry (1, 1, 1) × (0, 1, 1, 52) has log-likelihood **−1016.19** with
  AIC 2040.37. The AIC, the pick and the forecast are all correct —
  only the parenthetical pairs the wrong log-likelihood with the
  picked AIC. `src/forecast.py`'s comment has the same mix-up
  ("llf -1022.78, AIC 2051.57 for the picked entry" — that pair
  belongs to the (1, 1, 0) entry, not the pick). **Fix (not done in
  this block):** one-line correction in both files, to −1016.19.
- **F2 — SARIMA burn note missing where SARIMA numbers are named.**
  `analysis/backtest.md`, `outputs/backtest.json`,
  `analysis/stocking_memo.md` and `outputs/stocking_memo.json` name
  SARIMA numbers (25.39% / 16.95% / BRL 3,175,594.03) without the
  `loglikelihood_burn` note. Expected: the Phase B files predate the
  discovery, which was made while building Phase C. The note is
  carried in `analysis/forecast.md`, `outputs/forecast.json`,
  `PLAN.md` and `README.md`. **Fix (not done in this block):** a
  one-line caveat in `analysis/backtest.md` (and a note field in
  `outputs/backtest.json`) pointing at the Phase C refit, so a reader
  of the backtest alone is not misled about what "best-by-AIC" meant
  there.
- **F3 — ETS-seasonal failure not stated in two selection discussions.**
  `analysis/forecast.md` ("Why plain naive is the reported forecast")
  and `analysis/stocking_memo.md` (method note) discuss model
  selection without mentioning that ETS with seasonality failed on
  every origin. The failure IS stated where selection is decided
  (`analysis/backtest.md`, `PLAN.md`, `README.md`). **Fix (not done
  in this block):** one line in each file.
- **F4 — Rounding note, resolved (not an error).** The first run of
  this recompute showed three 4-week run-rates differing by
  BRL 0.01 (esporte_lazer 16,235.51 vs 16,235.50; cool_stuff 5,942.43
  vs 5,942.42; overall 258,667.64 vs 258,667.63). Cause: floating-point
  summation order at a .xx5 rounding boundary — `numpy.mean`'s
  pairwise sum lands on the other side of the boundary from a direct
  sum (e.g. esporte_lazer's true last-4 mean is 16235.505000000001).
  The stored values are the correctly rounded ones; the recompute now
  uses a direct sum/len mean and matches to the cent. No stored value
  was wrong.

## What this block does NOT do (left for blocks 2–3)

- Fixing F1–F3 in the earlier files (recorded here, fix in block 2 or
  the Phase F review — the numbers stand either way).
- Deeper insight work on the validated numbers (block 2) and the
  Phase D summary (block 3).

## Files

- `src/validate.py` — this run (independent recompute + sanity + text audit)
- `src/check_validation.py` — checks as code (**485 checks, 0 failures**)
- `outputs/validation.json` — every recomputed number + diff
- `analysis/validation.md` — this report
