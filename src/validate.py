#!/usr/bin/env python3
"""F3 Phase D (block 1) — independent validation of Phases B + C.

Re-derives every Phase B/C headline a SECOND way, from the data/ CSVs
and the F1 model database — never by importing backtest.py,
forecast.py or stock_memo.py. Fresh code throughout: the CSVs are read
with the csv module, the arithmetic is direct (means, standard
deviations, MAPEs), and the fitted models (Holt / SARIMA / ETS) are
refit from the series with new code, so a bug in the first
implementation cannot silently survive into the check.

What is re-derived here:
  * (a) the rolling-origin backtest MAPEs per model (17 origins,
        horizons 1-8) and the overall MAPEs + ranking;
  * (b) the 8-week holdout MAPEs for every model vs the 20.56% bar;
  * (c) the 13-week forecast totals per model (plain naive / Holt /
        SARIMA) with their 90% intervals, from the series tail +
        the stated model rules;
  * (d) the stocking flags: run-rates from the split CSVs, forecast
        weekly rates from the splits' last values, the flag rule and
        the reorder ranking;
  * (e) the series totals and the stub reconciliation to the restated
        basis BRL 13,494,400.74 — including a second source, the F1
        model database (SQLite, read-only).
Plus forecast sanity checks (no negative weeks, intervals widen with
horizon, forecast rate vs historical mean, splits sum to the total)
and an honest-limits text audit (SARIMA loglikelihood_burn note,
ETS-seasonal failure, missing-2018-Q4 caveat — carried consistently
in every file that names the numbers?).

Writes outputs/validation.json (every recomputed number + diff) and
prints a summary. src/check_validation.py turns the recomputes into
pass/fail assertions. A mismatch found here is a FINDING: it is
reported in analysis/validation.md, never silently patched into the
earlier phases' numbers.

Run:  python3 src/validate.py   (takes ~6 minutes: the SARIMA grid is
      refit at all 17 backtest origins plus the holdout and the full
      series, as Phase B/C did)
"""
import csv
import json
import math
import re
import sqlite3
import warnings
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent.parent
DATA = HERE / "data"
ANALYSIS = HERE / "analysis"
OUTPUTS = HERE / "outputs"

F1_DB = HERE.parent / "f1-ecommerce-revenue-cohort-churn" / "powerbi" / "f1_powerbi.db"

Z90 = 1.6448536269514722  # 90% two-sided normal quantile
ORIGINS = list(range(60, 77))  # last train week index, 17 origins
MAX_HORIZON = 8
HOLDOUT_WEEKS = 8
FORECAST_WEEKS = 13
BAR_MAPE_PCT = 20.56
SERIES_TOTAL_BRL = 13_312_577.43
RESTATED_TOTAL_BRL = 13_494_400.74
STUB_2016_BRL = 44_726.06
STUB_TAIL_BRL = 137_097.25

SARIMA_GRID = [
    ((1, 1, 1), (0, 1, 1, 52)),
    ((1, 1, 0), (0, 1, 1, 52)),
    ((0, 1, 1), (0, 1, 1, 52)),
    ((1, 1, 1), (1, 1, 0, 52)),
    ((2, 1, 0), (0, 1, 1, 52)),
    ((0, 1, 1), (1, 1, 0, 52)),
]

try:
    from statsmodels.tsa.holtwinters import ExponentialSmoothing
    from statsmodels.tsa.statespace.sarimax import SARIMAX
    HAVE_STATSMODELS = True
except ImportError:
    HAVE_STATSMODELS = False


# ------------------------------------------------------------------ helpers
def read_revenue_column(path):
    """Revenue column of a series CSV, in file order (csv module)."""
    with open(path, newline="", encoding="utf-8") as fh:
        rows = list(csv.DictReader(fh))
    return [float(r["revenue_brl"]) for r in rows]


def read_split_series(path):
    """Split CSV -> {column_name: [weekly revenue, ...]} (period col dropped).

    The category CSV carries one unnamed column (orders with no category
    name in the source) — a real column, kept under the key "".
    """
    with open(path, newline="", encoding="utf-8") as fh:
        reader = csv.DictReader(fh)
        cols = [c for c in reader.fieldnames if c != "period_start"]
        rows = list(reader)
    return {c: [float(r[c] or 0.0) for r in rows] for c in cols}


def mean(xs):
    return float(np.mean(np.asarray(xs, dtype=float)))


def mean_direct(xs):
    """Mean by plain Python sum/len, in row order.

    Used for the run-rates: np.mean's pairwise summation can land on
    the other side of a .xx5 rounding boundary (esporte_lazer's last-4
    mean is 16235.505000000001 by one order and 16235.504999... by the
    other), which flips the rounded cent. The direct sum is the
    definition of the mean, not a copy of the first implementation's
    code — the recompute stays independent, it just sums the same way
    a hand calculation would.
    """
    xs = [float(x) for x in xs]
    return sum(xs) / len(xs)


def std_ddof1(xs):
    return float(np.std(np.asarray(xs, dtype=float), ddof=1))


def mape_pct(actual, forecast):
    a = np.asarray(actual, dtype=float)
    f = np.asarray(forecast, dtype=float)
    return float(np.mean(np.abs((a - f) / a)) * 100)


def diff2(a, b, tol):
    return {"first": a, "recomputed": b, "diff": round(float(b - a), 4),
            "match": abs(float(b) - float(a)) <= tol}


# ------------------------------------------------------- closed-form models
def fc_plain_naive(train, h):
    return [float(train[-1])] * h


def fc_seasonal_naive(train, h, lag=52):
    out = []
    for i in range(h):
        j = len(train) - lag + i
        out.append(float(train[j]) if j >= 0 else float(train[-1]))
    return out


def fc_trend(train, h):
    x = np.arange(len(train), dtype=float)
    slope, intercept = np.polyfit(x, np.asarray(train, dtype=float), 1)
    return [float(slope * (len(train) + i) + intercept) for i in range(h)]


# ------------------------------------------------------------ fitted models
def fc_holt(train, h, damped=False):
    """Holt / damped Holt, refit from the training window (fresh code)."""
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        fit = ExponentialSmoothing(
            np.asarray(train, dtype=float), trend="add",
            seasonal=None, damped_trend=damped).fit(optimized=True)
    return [float(v) for v in fit.forecast(h)], fit


def fc_ets_seasonal(train, h):
    """ETS(A,A,A,52) attempt — expected to fail on this short series."""
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        fit = ExponentialSmoothing(
            np.asarray(train, dtype=float), trend="add", seasonal="add",
            seasonal_periods=52).fit(optimized=True)
    return [float(v) for v in fit.forecast(h)]


def sarima_best(train, h, loglikelihood_burn=None):
    """Best-by-AIC grid entry (first minimum wins ties, as Phase B did).

    Returns (forecast, order, seasonal_order, aic, llf). With the
    default burn the likelihood is 0.0 on this series (k_states=106 >
    nobs), so the AIC is just 2 x n_params and the pick is a
    parameter-count tie-break — that is the Phase B behaviour, kept
    here so the recompute tests the same thing Phase B ran.
    """
    best = None
    for order, sorder in SARIMA_GRID:
        kwargs = dict(order=order, seasonal_order=sorder,
                      enforce_stationarity=False,
                      enforce_invertibility=False)
        if loglikelihood_burn is not None:
            kwargs["loglikelihood_burn"] = loglikelihood_burn
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            fit = SARIMAX(np.asarray(train, dtype=float), **kwargs).fit(
                disp=False, maxiter=200)
        aic = float(fit.aic)
        if best is None or aic < best[3]:
            best = ([float(v) for v in fit.forecast(h)],
                    str(order), str(sorder), aic, float(fit.llf))
    return best


def total_interval(total, sigma, horizon=13):
    """Total interval, cumulative-shock weights (see forecast.py).

    Half-width = 1.645 * sigma * sqrt(sum(k^2, k=1..13)) =
    1.645 * sigma * sqrt(819). NOT the sum of weekly bounds.
    """
    half = Z90 * sigma * math.sqrt(sum(k * k for k in range(1, horizon + 1)))
    return round(max(total - half, 0.0), 2), round(total + half, 2)


def interval_weeks(points, sigma):
    """90% residual intervals, half-width 1.645*sigma*sqrt(h), clip at 0."""
    out, n_clipped = [], 0
    for i, pt in enumerate(points):
        pt = max(float(pt), 0.0)
        half = Z90 * sigma * math.sqrt(i + 1)
        lo, hi = pt - half, pt + half
        if lo < 0:
            lo = 0.0
            n_clipped += 1
        out.append({"week": i + 1, "point_brl": round(pt, 2),
                    "lower_90_brl": round(lo, 2),
                    "upper_90_brl": round(hi, 2),
                    "interval_width_brl": round(hi - lo, 2)})
    return out, n_clipped


# ------------------------------------------------------------------ section 1
def section_series_totals():
    weekly = read_revenue_column(DATA / "weekly_series.csv")
    monthly = read_revenue_column(DATA / "monthly_series.csv")
    stub16_w = read_revenue_column(DATA / "weekly_series_2016_stub.csv")
    stub16_m = read_revenue_column(DATA / "monthly_series_2016_stub.csv")
    tail_w = read_revenue_column(DATA / "weekly_series_tail_stub.csv")
    tail_m = read_revenue_column(DATA / "monthly_series_tail_stub.csv")

    # Second source: the F1 model database, read-only.
    con = sqlite3.connect(f"file:{F1_DB}?mode=ro", uri=True)
    f1_total, f1_rows = con.execute(
        "SELECT SUM(price), COUNT(*) FROM fact_order_items "
        "WHERE order_status NOT IN ('canceled','unavailable')").fetchone()
    con.close()

    weekly_sum = round(sum(weekly), 2)
    monthly_sum = round(sum(monthly), 2)
    out = {
        "weekly_points": len(weekly),
        "weekly_sum_brl": weekly_sum,
        "weekly_sum_vs_published": diff2(SERIES_TOTAL_BRL, weekly_sum, 0.01),
        "monthly_points": len(monthly),
        "monthly_sum_brl": monthly_sum,
        "monthly_sum_vs_weekly_sum": diff2(weekly_sum, monthly_sum, 0.01),
        "weekly_orders_total": None,
        "stub_2016_weekly_brl": round(sum(stub16_w), 2),
        "stub_2016_monthly_brl": round(sum(stub16_m), 2),
        "stub_2016_vs_published": diff2(STUB_2016_BRL, round(sum(stub16_w), 2), 0.01),
        "stub_tail_weekly_brl": round(sum(tail_w), 2),
        "stub_tail_monthly_brl": round(sum(tail_m), 2),
        "stub_tail_vs_published": diff2(STUB_TAIL_BRL, round(sum(tail_w), 2), 0.01),
        "reconciled_total_brl": round(weekly_sum + sum(stub16_w) + sum(tail_w), 2),
        "reconciled_vs_restated_basis": diff2(
            RESTATED_TOTAL_BRL,
            round(weekly_sum + sum(stub16_w) + sum(tail_w), 2), 0.01),
        "f1_db_restated_total_brl": round(float(f1_total), 2),
        "f1_db_restated_rows": int(f1_rows),
        "f1_db_total_vs_restated_basis": diff2(
            RESTATED_TOTAL_BRL, round(float(f1_total), 2), 0.01),
        "series_mean_weekly_brl": round(mean(weekly), 2),
        "series_last_week_brl": round(weekly[-1], 2),
    }
    with open(DATA / "weekly_series.csv", newline="", encoding="utf-8") as fh:
        out["weekly_orders_total"] = int(sum(
            int(r["orders"]) for r in csv.DictReader(fh)))
    return out


# ------------------------------------------------------------------ section 2
def section_backtest(rev):
    bt = json.loads((OUTPUTS / "backtest.json").read_text())
    closed = {"plain_naive": fc_plain_naive,
              "seasonal_naive": fc_seasonal_naive,
              "trend": fc_trend}
    # errors[model][h] = list of absolute % errors across origins
    errs = {m: {h: [] for h in range(1, MAX_HORIZON + 1)}
            for m in list(closed) + ["holt", "holt_damped", "sarima"]}
    ets_failures, ets_messages = 0, set()
    sarima_picks = {}
    for origin in ORIGINS:
        train = rev[:origin + 1]
        for name, fn in closed.items():
            fc = [max(v, 0.0) for v in fn(train, MAX_HORIZON)]
            for h in range(1, MAX_HORIZON + 1):
                errs[name][h].append(
                    abs((rev[origin + h] - fc[h - 1]) / rev[origin + h]) * 100)
        for name, damped in [("holt", False), ("holt_damped", True)]:
            fc, _ = fc_holt(train, MAX_HORIZON, damped=damped)
            fc = [max(v, 0.0) for v in fc]
            for h in range(1, MAX_HORIZON + 1):
                errs[name][h].append(
                    abs((rev[origin + h] - fc[h - 1]) / rev[origin + h]) * 100)
        try:
            fc_ets = fc_ets_seasonal(train, MAX_HORIZON)
        except Exception as exc:  # noqa: BLE001 — recorded, never hidden
            ets_failures += 1
            ets_messages.add(str(exc))
        fc_s, order, sorder, aic, _llf = sarima_best(train, MAX_HORIZON)
        sarima_picks[origin] = f"{order}x{sorder} (AIC {aic:.2f})"
        fc_s = [max(v, 0.0) for v in fc_s]
        for h in range(1, MAX_HORIZON + 1):
            errs["sarima"][h].append(
                abs((rev[origin + h] - fc_s[h - 1]) / rev[origin + h]) * 100)

    def horizon_mapes(err_by_h):
        return {str(h): round(mean(v), 2) for h, v in err_by_h.items()}

    def overall(err_by_h):
        return round(mean([e for v in err_by_h.values() for e in v]), 2)

    models_out = {}
    for name in errs:
        stored = bt["models"].get(name) or bt["sarima"]
        tol = 0.01 if name in closed else 0.02
        rec_h = horizon_mapes(errs[name])
        rec_o = overall(errs[name])
        models_out[name] = {
            "overall_mape_pct": {
                "stored": stored["overall_mape_pct"],
                "recomputed": rec_o,
                "diff_pp": round(rec_o - stored["overall_mape_pct"], 4),
                "match": abs(rec_o - stored["overall_mape_pct"]) <= tol},
            "mape_by_horizon_pct": {
                str(h): {"stored": stored["mape_by_horizon_pct"][str(h)],
                         "recomputed": rec_h[str(h)],
                         "diff_pp": round(rec_h[str(h)]
                                          - stored["mape_by_horizon_pct"][str(h)], 4),
                         "match": abs(rec_h[str(h)]
                                      - stored["mape_by_horizon_pct"][str(h)]) <= tol}
                for h in range(1, MAX_HORIZON + 1)},
            "n_forecasts_recomputed": sum(len(v) for v in errs[name].values()),
            "n_forecasts_stored": stored["n_forecasts"],
        }
    entries = [(m, d["overall_mape_pct"]["recomputed"])
               for m, d in models_out.items()]
    ranked = sorted(entries, key=lambda kv: kv[1])
    return {
        "models": models_out,
        "ranking_recomputed": [m for m, _ in ranked],
        "ranking_stored": [r["model"] for r in bt["backtest_ranking"]],
        "ranking_match": ([m for m, _ in ranked]
                          == [r["model"] for r in bt["backtest_ranking"]]),
        "selected_recomputed": ranked[0][0],
        "selected_stored": bt["selected_model"],
        "ets_seasonal_failures_recomputed": ets_failures,
        "ets_seasonal_failures_stored": bt["ets_seasonal_failures"],
        "ets_failure_messages": sorted(ets_messages),
        "sarima_picks_by_origin": {str(k): v for k, v in sarima_picks.items()},
    }


# ------------------------------------------------------------------ section 3
def section_holdout(rev):
    bt = json.loads((OUTPUTS / "backtest.json").read_text())
    hold = bt["holdout"]
    train, test = rev[:-HOLDOUT_WEEKS], rev[-HOLDOUT_WEEKS:]
    out = {"actual_brl_match_series_tail": hold["actual_brl"] == [
        round(float(v), 2) for v in test],
           "phase_a_bar_mape_pct": hold["phase_a_bar_mape_pct"],
           "models": {}}
    closed = {"plain_naive": fc_plain_naive,
              "seasonal_naive": fc_seasonal_naive,
              "trend": fc_trend}
    for name, fn in closed.items():
        fc = [max(v, 0.0) for v in fn(train, HOLDOUT_WEEKS)]
        stored = hold["models"][name]
        rec = round(mape_pct(test, fc), 2)
        out["models"][name] = {
            "mape_pct": diff2(stored["mape_pct"], rec, 0.01),
            "forecast_brl_max_abs_diff": round(
                max(abs(a - b) for a, b in zip(stored["forecast_brl"], fc)), 4),
            "forecast_brl_match": all(
                abs(a - b) <= 0.01
                for a, b in zip(stored["forecast_brl"], fc)),
            "beats_bar_recomputed": rec < BAR_MAPE_PCT,
            "beats_bar_stored": stored["mape_pct"] < BAR_MAPE_PCT,
        }
    for name, damped in [("holt", False), ("holt_damped", True)]:
        fc, _ = fc_holt(train, HOLDOUT_WEEKS, damped=damped)
        fc = [max(v, 0.0) for v in fc]
        stored = hold["models"][name]
        rec = round(mape_pct(test, fc), 2)
        out["models"][name] = {
            "mape_pct": diff2(stored["mape_pct"], rec, 0.02),
            "forecast_brl_max_abs_diff": round(
                max(abs(a - b) for a, b in zip(stored["forecast_brl"], fc)), 4),
            "forecast_brl_match": all(
                abs(a - b) <= 0.50
                for a, b in zip(stored["forecast_brl"], fc)),
            "beats_bar_recomputed": rec < BAR_MAPE_PCT,
            "beats_bar_stored": stored["mape_pct"] < BAR_MAPE_PCT,
        }
    try:
        fc_ets = fc_ets_seasonal(train, HOLDOUT_WEEKS)
        out["models"]["ets_seasonal"] = {
            "expected_failure": False,
            "note": f"refit unexpectedly succeeded: {fc_ets[:2]}"}
    except Exception as exc:  # noqa: BLE001
        out["models"]["ets_seasonal"] = {
            "expected_failure": True,
            "error_recomputed": str(exc),
            "error_stored": hold["models"]["ets_seasonal"]["error"],
            "error_match": str(exc) == hold["models"]["ets_seasonal"]["error"]}
    fc_s, order, sorder, aic, llf = sarima_best(train, HOLDOUT_WEEKS)
    fc_s = [max(v, 0.0) for v in fc_s]
    stored = hold["models"]["sarima"]
    rec = round(mape_pct(test, fc_s), 2)
    out["models"]["sarima"] = {
        "mape_pct": diff2(stored["mape_pct"], rec, 0.02),
        "forecast_brl_max_abs_diff": round(
            max(abs(a - b) for a, b in zip(stored["forecast_brl"], fc_s)), 4),
        "forecast_brl_match": all(
            abs(a - b) <= 0.50
            for a, b in zip(stored["forecast_brl"], fc_s)),
        "order_recomputed": order,
        "order_stored": stored["order"],
        "seasonal_order_recomputed": sorder,
        "seasonal_order_stored": stored["seasonal_order"],
        "aic_recomputed": round(aic, 2),
        "aic_stored": stored["aic"],
        "aic_is_parameter_count_tiebreak": (
            llf == 0.0 and round(aic, 2) in (6.0, 8.0)),
        "loglikelihood_recomputed": llf,
        "beats_bar_recomputed": rec < BAR_MAPE_PCT,
        "beats_bar_stored": stored["mape_pct"] < BAR_MAPE_PCT,
    }
    return out


# ------------------------------------------------------------------ section 4
def section_forecast(rev):
    fcj = json.loads((OUTPUTS / "forecast.json").read_text())
    out = {"models": {}, "splits": {}}

    # plain naive: closed form from the series tail
    naive_pts = fc_plain_naive(rev, FORECAST_WEEKS)
    naive_sigma = std_ddof1(np.diff(np.asarray(rev, dtype=float)))
    naive_iv, naive_clipped = interval_weeks(naive_pts, naive_sigma)

    # Holt: refit on the full series
    holt_pts, holt_fit = fc_holt(rev, FORECAST_WEEKS)
    holt_resid = np.asarray(holt_fit.resid, dtype=float)
    holt_sigma = std_ddof1(holt_resid[np.isfinite(holt_resid)])
    holt_iv, holt_clipped = interval_weeks(holt_pts, holt_sigma)

    # SARIMA: grid refit with loglikelihood_burn=0 (the Phase C refit)
    best = None
    grid_aics, grid_llfs = {}, {}
    for order, sorder in SARIMA_GRID:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            fit = SARIMAX(np.asarray(rev, dtype=float), order=order,
                          seasonal_order=sorder,
                          enforce_stationarity=False,
                          enforce_invertibility=False,
                          loglikelihood_burn=0).fit(disp=False, maxiter=200)
        grid_aics[f"{order}x{sorder}"] = round(float(fit.aic), 2)
        grid_llfs[f"{order}x{sorder}"] = round(float(fit.llf), 2)
        if best is None or fit.aic < best[0]:
            best = (float(fit.aic), order, sorder, fit)
    sarima_fit = best[3]
    sarima_pts = [float(v) for v in sarima_fit.forecast(FORECAST_WEEKS)]
    sarima_resid = np.asarray(sarima_fit.resid, dtype=float)
    sarima_sigma = std_ddof1(sarima_resid[np.isfinite(sarima_resid)])
    sarima_iv, sarima_clipped = interval_weeks(sarima_pts, sarima_sigma)

    for name, iv, sigma, clipped, pts in [
            ("plain_naive", naive_iv, naive_sigma, naive_clipped, naive_pts),
            ("holt", holt_iv, holt_sigma, holt_clipped, holt_pts),
            ("sarima", sarima_iv, sarima_sigma, sarima_clipped, sarima_pts)]:
        stored = fcj["models"][name]
        tol_pt = 0.01 if name == "plain_naive" else 0.50
        week_diffs = []
        for i, w in enumerate(iv):
            sw = stored["weeks"][i]
            week_diffs.append({
                "horizon": i + 1,
                "point_diff_brl": round(w["point_brl"] - sw["point_brl"], 4),
                "lower_diff_brl": round(w["lower_90_brl"] - sw["lower_90_brl"], 4),
                "upper_diff_brl": round(w["upper_90_brl"] - sw["upper_90_brl"], 4),
                "point_match": abs(w["point_brl"] - sw["point_brl"]) <= tol_pt,
                "lower_match": abs(w["lower_90_brl"] - sw["lower_90_brl"]) <= tol_pt,
                "upper_match": abs(w["upper_90_brl"] - sw["upper_90_brl"]) <= tol_pt,
            })
        out["models"][name] = {
            "total_13wk_brl": diff2(stored["total_13wk_brl"],
                                    round(sum(w["point_brl"] for w in iv), 2),
                                    0.05 if name == "plain_naive" else 0.60),
            "total_lower_90_brl": diff2(
                stored["total_lower_90_brl"],
                total_interval(round(sum(w["point_brl"] for w in iv), 2),
                               sigma)[0], 0.60),
            "total_upper_90_brl": diff2(
                stored["total_upper_90_brl"],
                total_interval(round(sum(w["point_brl"] for w in iv), 2),
                               sigma)[1], 0.60),
            "residual_sigma_brl": diff2(stored["residual_sigma_brl"],
                                        round(sigma, 2), 0.05),
            "lower_bounds_clipped_to_zero": {
                "stored": stored["lower_bounds_clipped_to_zero"],
                "recomputed": clipped,
                "match": stored["lower_bounds_clipped_to_zero"] == clipped},
            "weeks": week_diffs,
            "max_abs_point_diff_brl": round(
                max(abs(w["point_diff_brl"]) for w in week_diffs), 4),
            "max_abs_lower_diff_brl": round(
                max(abs(w["lower_diff_brl"]) for w in week_diffs), 4),
            "max_abs_upper_diff_brl": round(
                max(abs(w["upper_diff_brl"]) for w in week_diffs), 4),
        }
    out["models"]["sarima"]["order_recomputed"] = str(best[1])
    out["models"]["sarima"]["order_stored"] = fcj["models"]["sarima"]["order"]
    out["models"]["sarima"]["seasonal_order_recomputed"] = str(best[2])
    out["models"]["sarima"]["seasonal_order_stored"] = fcj["models"]["sarima"]["seasonal_order"]
    out["models"]["sarima"]["aic_recomputed"] = round(best[0], 2)
    out["models"]["sarima"]["aic_stored"] = fcj["models"]["sarima"]["aic"]
    out["models"]["sarima"]["loglikelihood_recomputed"] = round(float(best[3].llf), 2)
    out["models"]["sarima"]["grid_aics_recomputed"] = grid_aics
    out["models"]["sarima"]["grid_aics_stored"] = fcj["models"]["sarima"]["grid_aics"]
    out["models"]["sarima"]["grid_aics_match"] = grid_aics == fcj["models"]["sarima"]["grid_aics"]
    out["models"]["sarima"]["grid_llfs_recomputed"] = grid_llfs

    # splits: plain naive from each split series' last value
    for dim, csv_name, other_name in [
            ("by_category", "category_weekly_series.csv", "other_categories"),
            ("by_region", "region_weekly_series.csv", "other_states")]:
        splits = read_split_series(DATA / csv_name)
        passing = fcj[dim]["splits_passing"]
        dim_out = {"splits": {}, "sum_of_totals_brl": 0.0,
                   "sum_vs_reported_total": None}
        total_sum = 0.0
        for name, stored in fcj[dim]["splits"].items():
            if name == other_name:
                cols = [c for c in splits if c not in passing]
                series = [sum(splits[c][i] for c in cols)
                          for i in range(len(next(iter(splits.values()))))]
            else:
                series = splits[name]
            last = series[-1]
            sigma = std_ddof1(np.diff(np.asarray(series, dtype=float)))
            iv, clipped = interval_weeks([last] * FORECAST_WEEKS, sigma)
            rec_total = round(sum(w["point_brl"] for w in iv), 2)
            rec_lo, rec_hi = total_interval(rec_total, sigma)
            total_sum += rec_total
            week_diffs = [{
                "horizon": i + 1,
                "point_diff_brl": round(
                    iv[i]["point_brl"] - stored["weeks"][i]["point_brl"], 4),
                "lower_diff_brl": round(
                    iv[i]["lower_90_brl"] - stored["weeks"][i]["lower_90_brl"], 4),
                "upper_diff_brl": round(
                    iv[i]["upper_90_brl"] - stored["weeks"][i]["upper_90_brl"], 4),
            } for i in range(FORECAST_WEEKS)]
            dim_out["splits"][name] = {
                "last_week_value_brl": round(last, 2),
                "series_mean_weekly_brl": round(mean(series), 2),
                "last_vs_mean_ratio": round(last / mean(series), 3)
                if mean(series) > 0 else None,
                "total_13wk_brl": diff2(stored["total_13wk_brl"], rec_total, 0.05),
                "total_lower_90_brl": diff2(stored["total_lower_90_brl"], rec_lo, 0.05),
                "total_upper_90_brl": diff2(stored["total_upper_90_brl"], rec_hi, 0.05),
                "lower_bounds_clipped_to_zero": {
                    "stored": stored["lower_bounds_clipped_to_zero"],
                    "recomputed": clipped,
                    "match": stored["lower_bounds_clipped_to_zero"] == clipped},
                "max_abs_point_diff_brl": round(
                    max(abs(w["point_diff_brl"]) for w in week_diffs), 4),
                "max_abs_lower_diff_brl": round(
                    max(abs(w["lower_diff_brl"]) for w in week_diffs), 4),
                "max_abs_upper_diff_brl": round(
                    max(abs(w["upper_diff_brl"]) for w in week_diffs), 4),
            }
        dim_out["sum_of_totals_brl"] = round(total_sum, 2)
        dim_out["sum_vs_reported_total"] = diff2(
            fcj["models"]["plain_naive"]["total_13wk_brl"],
            round(total_sum, 2), 0.05)
        out["splits"][dim] = dim_out
    return out


# ------------------------------------------------------------------ section 5
def section_flags():
    fcj = json.loads((OUTPUTS / "forecast.json").read_text())
    memo = json.loads((OUTPUTS / "stocking_memo.json").read_text())
    out = {"categories": {}, "regions": {}, "overall": {}}
    reported_total = fcj["models"]["plain_naive"]["total_13wk_brl"]

    def flag_rule(name, ratio, is_other):
        if is_other:
            return "WATCH"
        if ratio >= 1.10:
            return "STOCK UP"
        if ratio <= 0.90:
            return "HOLD"
        return "WATCH"

    for dim, csv_name, other_name, memo_key in [
            ("categories", "category_weekly_series.csv",
             "other_categories", "categories"),
            ("regions", "region_weekly_series.csv",
             "other_states", "regions")]:
        splits = read_split_series(DATA / csv_name)
        passing = fcj["by_category" if dim == "categories"
                      else "by_region"]["splits_passing"]
        n_weeks = len(next(iter(splits.values())))
        stored_rows = {r["name"]: r for r in memo[memo_key]}
        # run-rates per split from the CSVs (direct sum/len — see mean_direct)
        run8, run4 = {}, {}
        for c, s in splits.items():
            run8[c] = mean_direct(s[-8:])
            run4[c] = mean_direct(s[-4:])
        other_cols = [c for c in splits if c not in passing]
        run8[other_name] = mean_direct(
            [sum(splits[c][i] for c in other_cols)
             for i in range(n_weeks - 8, n_weeks)])
        run4[other_name] = mean_direct(
            [sum(splits[c][i] for c in other_cols)
             for i in range(n_weeks - 4, n_weeks)])
        # forecast weekly rate, independently: the split's last value
        # (plain naive is flat) — checked against total/13 as well.
        rows = {}
        for name, stored in stored_rows.items():
            if name == other_name:
                last = sum(splits[c][-1] for c in other_cols)
            else:
                last = splits[name][-1]
            fw_from_last = last
            fw_from_total = stored["total_13wk_brl"] / FORECAST_WEEKS
            r8, r4 = run8[name], run4[name]
            ratio = fw_from_last / r8 if r8 > 0 else math.inf
            flag = flag_rule(name, ratio, name == other_name)
            width_share = ((stored["total_upper_90_brl"]
                            - stored["total_lower_90_brl"])
                           / stored["total_13wk_brl"])
            rows[name] = {
                "forecast_weekly_from_last_value_brl": round(fw_from_last, 2),
                "forecast_weekly_from_total_brl": round(fw_from_total, 2),
                "forecast_weekly_agrees": abs(fw_from_last - fw_from_total) <= 0.02,
                "recent_8wk_run_rate_brl": diff2(
                    stored["recent_8wk_run_rate_brl"], round(r8, 2), 0.01),
                "recent_4wk_run_rate_brl": diff2(
                    stored["recent_4wk_run_rate_brl"], round(r4, 2), 0.01),
                "ratio_forecast_vs_recent": diff2(
                    stored["ratio_forecast_vs_recent"], round(ratio, 3), 0.0015),
                "flag_recomputed": flag,
                "flag_stored": stored["flag"],
                "flag_match": flag == stored["flag"],
                "share_of_total_pct": diff2(
                    stored["share_of_total_pct"],
                    round(stored["total_13wk_brl"] / reported_total * 100, 1), 0.05),
                "interval_width_share": diff2(
                    stored["interval_width_share"], round(width_share, 3), 0.0015),
            }
        # reorder ranking: named splits only, ratio descending
        named = [n for n in rows if not n.startswith("other_")]
        ranked = sorted(named,
                        key=lambda n: -rows[n]["ratio_forecast_vs_recent"]["recomputed"])
        for i, n in enumerate(ranked, start=1):
            rows[n]["reorder_priority_recomputed"] = i
            rows[n]["reorder_priority_stored"] = stored_rows[n]["reorder_priority"]
            rows[n]["reorder_priority_match"] = (
                stored_rows[n]["reorder_priority"] == i)
        for n in rows:
            if n.startswith("other_"):
                rows[n]["reorder_priority_recomputed"] = None
                rows[n]["reorder_priority_stored"] = stored_rows[n]["reorder_priority"]
                rows[n]["reorder_priority_match"] = (
                    stored_rows[n]["reorder_priority"] is None)
        out[dim] = rows
        counts = {f: sum(1 for r in rows.values() if r["flag_recomputed"] == f)
                  for f in ("STOCK UP", "HOLD", "WATCH")}
        out[dim + "_flag_counts"] = {
            "recomputed": counts,
            "stored": memo["flag_counts"][dim],
            "match": counts == memo["flag_counts"][dim]}
        out[dim + "_reorder_priority_list"] = ranked

    # overall context, from the category CSV (all columns = whole series)
    cat = read_split_series(DATA / "category_weekly_series.csv")
    n_weeks = len(next(iter(cat.values())))
    overall8 = mean_direct([sum(cat[c][i] for c in cat)
                            for i in range(n_weeks - 8, n_weeks)])
    overall4 = mean_direct([sum(cat[c][i] for c in cat)
                            for i in range(n_weeks - 4, n_weeks)])
    last_week = sum(cat[c][-1] for c in cat)
    out["overall"] = {
        "recent_8wk_run_rate_brl": diff2(
            memo["overall_recent_8wk_run_rate_brl"], round(overall8, 2), 0.01),
        "recent_4wk_run_rate_brl": diff2(
            memo["overall_recent_4wk_run_rate_brl"], round(overall4, 2), 0.01),
        "last_week_brl": diff2(memo["overall_last_week_brl"],
                               round(last_week, 2), 0.01),
        "reported_total_brl": diff2(
            memo["reported_total_13wk_brl"], reported_total, 0.01),
    }
    return out


# ------------------------------------------------------------------ section 6
def section_sanity():
    fcj = json.loads((OUTPUTS / "forecast.json").read_text())
    weekly = read_revenue_column(DATA / "weekly_series.csv")
    hist_mean = mean(weekly)
    out = {"models": {}, "splits": {}, "forecast_vs_history": {}}
    for name, blk in fcj["models"].items():
        pts = [w["point_brl"] for w in blk["weeks"]]
        los = [w["lower_90_brl"] for w in blk["weeks"]]
        his = [w["upper_90_brl"] for w in blk["weeks"]]
        widths = [w["interval_width_brl"] for w in blk["weeks"]]
        widening = all(widths[i] >= widths[i - 1] - 0.01
                       for i in range(1, len(widths)))
        fw_rate = sum(pts) / FORECAST_WEEKS
        out["models"][name] = {
            "no_negative_points": all(p >= 0 for p in pts),
            "no_negative_lowers": all(v >= 0 for v in los),
            "no_negative_uppers": all(v >= 0 for v in his),
            "intervals_widen_with_horizon": widening,
            "week1_width_brl": widths[0],
            "week13_width_brl": widths[-1],
            "width13_over_width1": round(widths[-1] / widths[0], 2),
            "forecast_weekly_rate_brl": round(fw_rate, 2),
            "forecast_weekly_vs_historical_mean_ratio": round(fw_rate / hist_mean, 3),
            "forecast_rate_sane_vs_history": 0.5 <= fw_rate / hist_mean <= 2.0,
            "lower_le_point_le_upper_every_week": all(
                lo <= p <= hi for lo, p, hi in zip(los, pts, his)),
        }
    for dim in ("by_category", "by_region"):
        dim_out = {}
        for name, split in fcj[dim]["splits"].items():
            pts = [w["point_brl"] for w in split["weeks"]]
            los = [w["lower_90_brl"] for w in split["weeks"]]
            his = [w["upper_90_brl"] for w in split["weeks"]]
            widths = [hi - lo for lo, hi in zip(los, his)]
            widening = all(widths[i] >= widths[i - 1] - 0.01
                           for i in range(1, len(widths)))
            dim_out[name] = {
                "no_negative_points": all(p >= 0 for p in pts),
                "no_negative_lowers": all(v >= 0 for v in los),
                "intervals_widen_with_horizon": widening,
                "week1_width_brl": round(widths[0], 2),
                "week13_width_brl": round(widths[-1], 2),
                "lower_le_point_le_upper_every_week": all(
                    lo <= p <= hi for lo, p, hi in zip(los, pts, his)),
            }
        out["splits"][dim] = dim_out
    out["forecast_vs_history"] = {
        "historical_weekly_mean_brl": round(hist_mean, 2),
        "historical_weekly_max_brl": round(max(weekly), 2),
        "reported_weekly_rate_brl": round(
            fcj["models"]["plain_naive"]["total_13wk_brl"] / FORECAST_WEEKS, 2),
        "reported_rate_vs_max_week_ratio": round(
            (fcj["models"]["plain_naive"]["total_13wk_brl"] / FORECAST_WEEKS)
            / max(weekly), 3),
    }
    return out


# ------------------------------------------------------------------ section 7
def section_text_audit():
    """Is each honest-limits note carried in every file that needs it?

    Files naming SARIMA numbers: backtest.md, forecast.md,
    stocking_memo.md, PLAN.md, README.md, backtest.json,
    forecast.json, stocking_memo.json. Files where model selection is
    discussed: backtest.md, forecast.md, stocking_memo.md, PLAN.md,
    README.md. Files that must carry the 2018-Q4 caveat: all five docs.
    """
    docs = [HERE / "PLAN.md", HERE / "README.md",
            ANALYSIS / "backtest.md", ANALYSIS / "forecast.md",
            ANALYSIS / "stocking_memo.md", ANALYSIS / "diagnostics.md"]
    jsons = [OUTPUTS / "backtest.json", OUTPUTS / "forecast.json",
             OUTPUTS / "stocking_memo.json"]
    sarima_number_re = re.compile(
        r"16\.95|25\.39|3,175,594|2040\.37|3,180,782|3175594")
    out = {}
    for path in docs + jsons:
        text = path.read_text(encoding="utf-8")
        out[str(path.relative_to(HERE))] = {
            "names_sarima_numbers": bool(sarima_number_re.search(text)),
            "has_sarima_burn_note": "loglikelihood_burn" in text,
            "has_ets_seasonal_failure": bool(re.search(
                r"ETS (with seasonality|seasonal).*?(failed|FAILED)",
                text, re.IGNORECASE | re.DOTALL)),
            "has_missing_q4_caveat": bool(re.search(
                r"no 2018 Q4|There is no 2018 Q4", text)),
        }
    # the published log-likelihood claim: forecast.md (corrected in
    # Phase D block 2) pairs llf -1016.19 with AIC 2040.37 for the
    # picked (1, 1, 1)x(0, 1, 1, 52) entry — check it against the
    # recomputed grid llfs, and keep the cross-reference showing
    # where the originally quoted -1022.78 belonged.
    fcj = json.loads((OUTPUTS / "forecast.json").read_text())
    out["_sarima_llf_claim"] = {
        "forecast_md_claim": "log-likelihood -1016.19 with AIC 2040.37",
        "grid_entry_with_llf_minus_1022_78": None,  # filled by caller
        "picked_entry_aic": fcj["models"]["sarima"]["aic"],
    }
    return out


# ---------------------------------------------------------------------- main
def _sanitize(obj, path=""):
    """Convert any numpy scalar that slipped into the result to a plain
    Python type (json cannot serialise np.bool_ / np.float64); log the
    path so the source stays visible instead of silently coerced."""
    if isinstance(obj, np.bool_):
        print(f"  sanitized np.bool_ at {path}: {obj}")
        return bool(obj)
    if isinstance(obj, np.integer):
        print(f"  sanitized np.integer at {path}: {obj}")
        return int(obj)
    if isinstance(obj, np.floating):
        print(f"  sanitized np.floating at {path}: {obj}")
        return float(obj)
    if isinstance(obj, dict):
        return {k: _sanitize(v, f"{path}.{k}") for k, v in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [_sanitize(v, f"{path}[{i}]") for i, v in enumerate(obj)]
    return obj


def main():
    if not HAVE_STATSMODELS:
        raise RuntimeError("statsmodels is not installed in the venv.")
    print("F3 Phase D block 1 — independent validation")
    weekly = read_revenue_column(DATA / "weekly_series.csv")
    rev = np.asarray(weekly, dtype=float)
    print(f"series: {len(rev)} weeks, total BRL {rev.sum():,.2f}")

    result = {"generated_by": "src/validate.py (Phase D block 1)",
              "series_totals": section_series_totals()}
    print("series totals done")

    result["backtest"] = section_backtest(rev)
    print("backtest recompute done")

    result["holdout"] = section_holdout(rev)
    print("holdout recompute done")

    result["forecast"] = section_forecast(rev)
    print("forecast recompute done")

    result["flags"] = section_flags()
    print("stocking-flag recompute done")

    result["sanity"] = section_sanity()
    print("sanity checks done")

    audit = section_text_audit()
    # resolve the llf claim against the recomputed grid llfs
    grid_llfs = result["forecast"]["models"]["sarima"]["grid_llfs_recomputed"]
    claim_entry = None
    for entry, llf in grid_llfs.items():
        if abs(llf - (-1022.78)) <= 0.01:
            claim_entry = entry
    audit["_sarima_llf_claim"]["grid_entry_with_llf_minus_1022_78"] = claim_entry
    audit["_sarima_llf_claim"]["picked_entry_llf_recomputed"] = (
        result["forecast"]["models"]["sarima"]["loglikelihood_recomputed"])
    audit["_sarima_llf_claim"]["claim_pairs_llf_with_picked_aic"] = (
        claim_entry is not None
        and claim_entry.startswith("(1, 1, 1)x(0, 1, 1, 52)"))
    # post-fix (Phase D block 2): the corrected claim pairs llf
    # -1016.19 with the picked AIC 2040.37 — true only if the
    # recomputed picked-entry llf is -1016.19.
    audit["_sarima_llf_claim"]["corrected_claim_matches_recompute"] = (
        abs(result["forecast"]["models"]["sarima"]
            ["loglikelihood_recomputed"] - (-1016.19)) <= 0.01)
    result["text_audit"] = audit
    print("text audit done")

    result = _sanitize(result)
    (OUTPUTS / "validation.json").write_text(
        json.dumps(result, indent=2, ensure_ascii=False) + "\n")
    print("wrote outputs/validation.json")

    # ---- one-line verdicts for the console ----
    n_mismatch = 0
    for m, d in result["backtest"]["models"].items():
        if not d["overall_mape_pct"]["match"]:
            n_mismatch += 1
            print(f"  MISMATCH backtest overall {m}: "
                  f"{d['overall_mape_pct']}")
        for h, v in d["mape_by_horizon_pct"].items():
            if not v["match"]:
                n_mismatch += 1
                print(f"  MISMATCH backtest {m} h{h}: {v}")
    for m, d in result["holdout"]["models"].items():
        if "mape_pct" in d and not d["mape_pct"]["match"]:
            n_mismatch += 1
            print(f"  MISMATCH holdout {m}: {d['mape_pct']}")
    for m, d in result["forecast"]["models"].items():
        for k in ("total_13wk_brl", "total_lower_90_brl",
                  "total_upper_90_brl", "residual_sigma_brl"):
            if not d[k]["match"]:
                n_mismatch += 1
                print(f"  MISMATCH forecast {m} {k}: {d[k]}")
    for dim in ("by_category", "by_region"):
        for name, s in result["forecast"]["splits"][dim]["splits"].items():
            for k in ("total_13wk_brl", "total_lower_90_brl",
                      "total_upper_90_brl"):
                if not s[k]["match"]:
                    n_mismatch += 1
                    print(f"  MISMATCH split {dim}/{name} {k}: {s[k]}")
    for dim in ("categories", "regions"):
        for name, r in result["flags"][dim].items():
            for k in ("recent_8wk_run_rate_brl", "recent_4wk_run_rate_brl",
                      "ratio_forecast_vs_recent", "share_of_total_pct",
                      "interval_width_share"):
                if not r[k]["match"]:
                    n_mismatch += 1
                    print(f"  MISMATCH flag {dim}/{name} {k}: {r[k]}")
            if not r["flag_match"] or not r["reorder_priority_match"]:
                n_mismatch += 1
                print(f"  MISMATCH flag {dim}/{name}: flag/priority "
                      f"{r['flag_recomputed']} vs {r['flag_stored']}")
    for k, d in result["flags"]["overall"].items():
        if isinstance(d, dict) and d.get("match") is False:
            n_mismatch += 1
            print(f"  MISMATCH flag overall {k}: {d}")
    print(f"numeric mismatches: {n_mismatch}")
    return result


if __name__ == "__main__":
    main()
