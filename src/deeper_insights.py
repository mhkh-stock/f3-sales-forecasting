#!/usr/bin/env python3
"""F3 Phase D (block 2) — deeper insights on the validated numbers.

Recomputes every figure in analysis/deeper_insights.md from the
data/ CSVs and the stored model outputs — never hand-typed:

  * (a) error growth by horizon: plain-naive per-horizon MAPE
    recomputed from the weekly series (17 origins, horizons 1-8),
    plus a linear MAPE-vs-horizon fit extrapolated to horizon 13,
    turned into an honest error band on the 13-week total;
  * (b) holdout-vs-backtest tension: per-origin overall MAPE for
    plain naive (recomputed) and Holt (refit per origin, own code),
    win counts, medians, and whether each origin's 8-week window
    rose or fell — plus the holdout window's own rise, recomputed
    from the stored holdout actuals;
  * (c) category concentration in money terms: STOCK UP totals,
    shares and the incremental stock the flags imply, from
    outputs/stocking_memo.json;
  * (d) the interval-width story: widths as a share of the point
    forecast, from outputs/forecast.json;
  * (e) what would change the answer: last-week sensitivity (the
    flat forecast is 13 x the last week), the November-2017
    what-if, and the seasonal-cycle arithmetic — from the weekly
    and monthly series.

Run:  ~/workspace/.venvs/github-build/bin/python src/deeper_insights.py
Writes outputs/deeper_insights.json. No published number is changed.
"""
import csv
import json
import math
import statistics
from pathlib import Path

import numpy as np
from statsmodels.tsa.holtwinters import ExponentialSmoothing

HERE = Path(__file__).resolve().parent.parent
DATA = HERE / "data"
OUTPUTS = HERE / "outputs"
ANALYSIS = HERE / "analysis"

HORIZON = 13
N_ORIGINS = 17


def read_revenue(path):
    with open(path, newline="", encoding="utf-8") as fh:
        return [(r["period_start"], float(r["revenue_brl"]))
                for r in csv.DictReader(fh)]


def mape(actual, forecast):
    return float(np.mean([abs(a - f) / a for a, f in zip(actual, forecast)]))


def section_error_growth(rev, backtest):
    """(a) Plain-naive MAPE by horizon, recomputed from the series."""
    origins = backtest["origins"]  # [60..76]: last train week, 0-based
    by_horizon = {}
    for h in range(1, 9):
        errs = []
        for o in origins:
            errs.append(abs(rev[o] - rev[o + h]) / rev[o + h])
        by_horizon[h] = round(float(np.mean(errs)) * 100, 2)
    # cross-check against the stored backtest MAPEs (must match exactly)
    stored = {int(k): v for k, v in
              backtest["models"]["plain_naive"]["mape_by_horizon_pct"].items()}
    match = all(abs(by_horizon[h] - stored[h]) <= 0.005
                for h in by_horizon)
    hs = np.array(sorted(by_horizon), dtype=float)
    ms = np.array([by_horizon[int(h)] for h in hs])
    slope, intercept = np.polyfit(hs, ms, 1)  # MAPE pp per horizon week
    mape_h13 = float(slope * 13 + intercept)
    forecast = json.loads((OUTPUTS / "forecast.json").read_text())
    total = forecast["models"]["plain_naive"]["total_13wk_brl"]
    band = total * mape_h13 / 100.0
    # stored per-horizon MAPEs for the other models (cross-checked in
    # validation.json to 0.00 pp; not refit here — see the report)
    out = {
        "plain_naive_mape_by_horizon_pct": {str(h): by_horizon[h]
                                            for h in by_horizon},
        "recomputed_matches_stored_backtest": match,
        "mape_h1_pct": by_horizon[1],
        "mape_h8_pct": by_horizon[8],
        "growth_h8_over_h1": round(by_horizon[8] / by_horizon[1], 2),
        "growth_pp_h1_to_h8": round(by_horizon[8] - by_horizon[1], 2),
        "linear_fit_slope_pp_per_week": round(float(slope), 2),
        "linear_fit_intercept_pct": round(float(intercept), 2),
        "extrapolated_mape_h13_pct": round(mape_h13, 2),
        "honest_band_half_width_brl": round(band, 2),
        "honest_band_low_brl": round(total - band, 2),
        "honest_band_high_brl": round(total + band, 2),
        "honest_band_method": ("rough planning band, not a prediction "
                               "interval: extrapolated horizon-13 MAPE "
                               "(a mean absolute error, not a quantile) "
                               "applied to the 13-week total"),
        "holt_mape_h1_pct": backtest["models"]["holt"]["mape_by_horizon_pct"]["1"],
        "holt_mape_h8_pct": backtest["models"]["holt"]["mape_by_horizon_pct"]["8"],
        "holt_growth_h8_over_h1": round(
            backtest["models"]["holt"]["mape_by_horizon_pct"]["8"]
            / backtest["models"]["holt"]["mape_by_horizon_pct"]["1"], 2),
        "sarima_mape_h1_pct": backtest["sarima"]["mape_by_horizon_pct"]["1"],
        "sarima_mape_h8_pct": backtest["sarima"]["mape_by_horizon_pct"]["8"],
        "sarima_growth_h8_over_h1": round(
            backtest["sarima"]["mape_by_horizon_pct"]["8"]
            / backtest["sarima"]["mape_by_horizon_pct"]["1"], 2),
    }
    return out


def section_holdout_vs_backtest(rev, backtest):
    """(b) 17 origins vs the one holdout stretch."""
    origins = backtest["origins"]
    per_origin_naive, per_origin_holt = {}, {}
    rising_windows = 0
    rising_flag = {}
    for o in origins:
        train = rev[:o + 1]
        actual = rev[o + 1:o + 9]
        per_origin_naive[o] = round(
            mape(actual, [train[-1]] * 8) * 100, 2)
        fit = ExponentialSmoothing(train, trend="add",
                                   seasonal=None).fit(optimized=True)
        per_origin_holt[o] = round(
            mape(actual, list(fit.forecast(8))) * 100, 2)
        rising_flag[o] = (sum(actual[4:]) / 4
                          > sum(actual[:4]) / 4)
        if rising_flag[o]:
            rising_windows += 1
    naive_wins_rising = sum(
        1 for o in origins if rising_flag[o]
        and per_origin_naive[o] < per_origin_holt[o])
    holt_wins_rising = sum(
        1 for o in origins if rising_flag[o]
        and per_origin_holt[o] < per_origin_naive[o])
    naive_wins_falling = sum(
        1 for o in origins if not rising_flag[o]
        and per_origin_naive[o] < per_origin_holt[o])
    holt_wins_falling = sum(
        1 for o in origins if not rising_flag[o]
        and per_origin_holt[o] < per_origin_naive[o])
    naive_wins = sum(1 for o in origins
                     if per_origin_naive[o] < per_origin_holt[o])
    holt_wins = sum(1 for o in origins
                    if per_origin_holt[o] < per_origin_naive[o])
    # holdout MAPEs recomputed from the stored holdout forecasts/actuals
    ho = backtest["holdout"]
    actual = ho["actual_brl"]
    holdout_recomputed = {}
    for name in ("plain_naive", "holt", "holt_damped", "sarima", "trend",
                 "seasonal_naive"):
        holdout_recomputed[name] = round(
            mape(actual, ho["models"][name]["forecast_brl"]) * 100, 2)
    stored_holdout = {m: ho["models"][m]["mape_pct"]
                      for m in holdout_recomputed}
    holdout_match = all(
        abs(holdout_recomputed[m] - stored_holdout[m]) <= 0.005
        for m in holdout_recomputed)
    # the holdout IS origin 76's window (train 77 weeks, forecast 8).
    # Direct sum/len means (not numpy.mean): the F4 float-summation
    # boundary — the last-4 mean must match the published 4-week
    # run-rate BRL 258,667.64 to the cent.
    holdout_first4 = round(sum(actual[:4]) / 4, 2)
    holdout_last4 = round(sum(actual[4:]) / 4, 2)
    return {
        "per_origin_mape_pct": {
            "plain_naive": {str(o): per_origin_naive[o] for o in origins},
            "holt": {str(o): per_origin_holt[o] for o in origins},
        },
        "naive_wins_origins": naive_wins,
        "holt_wins_origins": holt_wins,
        "n_origins": len(origins),
        "median_per_origin_mape_pct": {
            "plain_naive": round(
                statistics.median(per_origin_naive.values()), 2),
            "holt": round(statistics.median(per_origin_holt.values()), 2),
        },
        "mean_per_origin_mape_pct": {
            "plain_naive": round(
                float(np.mean(list(per_origin_naive.values()))), 2),
            "holt": round(float(np.mean(list(per_origin_holt.values()))), 2),
        },
        "worst_origin": max(per_origin_naive, key=per_origin_naive.get),
        "worst_origin_naive_mape_pct": max(per_origin_naive.values()),
        "worst_origin_holt_mape_pct": per_origin_holt[
            max(per_origin_naive, key=per_origin_naive.get)],
        "rising_windows_of_17": rising_windows,
        "falling_windows_of_17": len(origins) - rising_windows,
        "wins_on_rising_windows": {
            "plain_naive": naive_wins_rising,
            "holt": holt_wins_rising,
        },
        "wins_on_falling_windows": {
            "plain_naive": naive_wins_falling,
            "holt": holt_wins_falling,
        },
        "holdout_is_origin_76": origins[-1] == 76,
        "holdout_first4_mean_brl": holdout_first4,
        "holdout_last4_mean_brl": holdout_last4,
        "holdout_rise_pct": round(
            (holdout_last4 / holdout_first4 - 1) * 100, 1),
        "holdout_mape_recomputed_pct": holdout_recomputed,
        "holdout_mape_matches_stored": holdout_match,
        "backtest_overall_mape_pct": {
            "plain_naive": backtest["models"]["plain_naive"]["overall_mape_pct"],
            "holt": backtest["models"]["holt"]["overall_mape_pct"],
            "sarima": backtest["sarima"]["overall_mape_pct"],
        },
    }


def section_concentration(memo):
    """(c) Which categories/regions drive the total, in money terms."""
    cats = memo["categories"]
    regs = memo["regions"]
    total = memo["reported_total_13wk_brl"]
    stock_up_cats = [c for c in cats if c["flag"] == "STOCK UP"]
    stock_up_regs = [r for r in regs if r["flag"] == "STOCK UP"]
    # incremental stock the STOCK UP flags imply: forecast pace minus
    # recent pace, over the 13 weeks, per split
    for split in cats + regs:
        split["incremental_13wk_brl"] = round(
            (split["forecast_weekly_brl"]
             - split["recent_8wk_run_rate_brl"]) * 13, 2)
    su_cat_total = round(sum(c["total_13wk_brl"]
                             for c in stock_up_cats), 2)
    su_cat_incr = round(sum(c["incremental_13wk_brl"]
                            for c in stock_up_cats), 2)
    su_reg_total = round(sum(r["total_13wk_brl"]
                             for r in stock_up_regs), 2)
    su_reg_incr = round(sum(r["incremental_13wk_brl"]
                            for r in stock_up_regs), 2)
    named_cats = [c for c in cats if c["name"] != "other_categories"]
    top3 = sorted(named_cats, key=lambda c: -c["total_13wk_brl"])[:3]
    biggest_su = max(stock_up_cats, key=lambda c: c["total_13wk_brl"])
    biggest_incr = max(stock_up_cats,
                       key=lambda c: c["incremental_13wk_brl"])
    hold_cat = [c for c in cats if c["flag"] == "HOLD"][0]
    hold_reg = [r for r in regs if r["flag"] == "HOLD"][0]
    other_cat = [c for c in cats if c["name"] == "other_categories"][0]
    sp = [r for r in regs if r["name"] == "SP"][0]
    return {
        "reported_total_13wk_brl": total,
        "stock_up_categories": {
            "count": len(stock_up_cats),
            "total_13wk_brl": su_cat_total,
            "share_of_total_pct": round(su_cat_total / total * 100, 1),
            "incremental_vs_recent_pace_13wk_brl": su_cat_incr,
            "names": [c["name"] for c in stock_up_cats],
        },
        "biggest_stock_up_category": {
            "name": biggest_su["name"],
            "total_13wk_brl": biggest_su["total_13wk_brl"],
            "incremental_13wk_brl": biggest_su["incremental_13wk_brl"],
        },
        "biggest_incremental_category": {
            "name": biggest_incr["name"],
            "incremental_13wk_brl": biggest_incr["incremental_13wk_brl"],
            "total_13wk_brl": biggest_incr["total_13wk_brl"],
        },
        "top3_named_categories_total_13wk_brl": round(
            sum(c["total_13wk_brl"] for c in top3), 2),
        "top3_named_categories_share_pct": round(
            sum(c["total_13wk_brl"] for c in top3) / total * 100, 1),
        "top3_named_categories": [c["name"] for c in top3],
        "other_categories_total_13wk_brl": other_cat["total_13wk_brl"],
        "other_categories_share_pct": other_cat["share_of_total_pct"],
        "hold_category": {
            "name": hold_cat["name"],
            "total_13wk_brl": hold_cat["total_13wk_brl"],
            "share_of_total_pct": hold_cat["share_of_total_pct"],
        },
        "stock_up_regions": {
            "count": len(stock_up_regs),
            "total_13wk_brl": su_reg_total,
            "share_of_total_pct": round(su_reg_total / total * 100, 1),
            "incremental_vs_recent_pace_13wk_brl": su_reg_incr,
            "names": [r["name"] for r in stock_up_regs],
        },
        "sp_total_13wk_brl": sp["total_13wk_brl"],
        "sp_share_pct": sp["share_of_total_pct"],
        "sp_incremental_13wk_brl": sp["incremental_13wk_brl"],
        "hold_region": {
            "name": hold_reg["name"],
            "total_13wk_brl": hold_reg["total_13wk_brl"],
            "share_of_total_pct": hold_reg["share_of_total_pct"],
        },
    }


def section_interval_width(forecast):
    """(d) What the widening interval means for a stocking decision."""
    pn = forecast["models"]["plain_naive"]
    weeks = pn["weeks"]
    w1, w13 = weeks[0], weeks[-1]
    total = pn["total_13wk_brl"]
    total_width = round(pn["total_upper_90_brl"]
                        - pn["total_lower_90_brl"], 2)
    # first week whose lower bound is under 10% of the point forecast
    first_thin = next((w["horizon"] for w in weeks
                       if w["lower_90_brl"] < 0.10 * w["point_brl"]), None)
    return {
        "week1_width_brl": w1["interval_width_brl"],
        "week13_width_brl": w13["interval_width_brl"],
        "width_growth_week13_over_week1": round(
            w13["interval_width_brl"] / w1["interval_width_brl"], 2),
        "week1_width_as_pct_of_point": round(
            w1["interval_width_brl"] / w1["point_brl"] * 100, 1),
        "week13_width_as_pct_of_point": round(
            w13["interval_width_brl"] / w13["point_brl"] * 100, 1),
        "week13_lower_brl": w13["lower_90_brl"],
        "week13_upper_brl": w13["upper_90_brl"],
        "point_brl": w1["point_brl"],
        "total_13wk_brl": total,
        "total_interval_width_brl": total_width,
        "total_interval_width_as_pct_of_total": round(
            total_width / total * 100, 1),
        "total_lower_90_brl": pn["total_lower_90_brl"],
        "total_upper_90_brl": pn["total_upper_90_brl"],
        "first_week_lower_under_10pct_of_point": first_thin,
        "holt_width_growth": round(
            forecast["models"]["holt"]["weeks"][-1]["interval_width_brl"]
            / forecast["models"]["holt"]["weeks"][0]["interval_width_brl"], 2),
        "sarima_width_growth": round(
            forecast["models"]["sarima"]["weeks"][-1]["interval_width_brl"]
            / forecast["models"]["sarima"]["weeks"][0]["interval_width_brl"], 2),
    }


def section_what_would_change(rev, weekly_rows, monthly_rows, memo):
    """(e) Sensitivities: the last week, November, one more year."""
    last_week = rev[-1]
    run8 = memo["overall_recent_8wk_run_rate_brl"]
    run4 = memo["overall_recent_4wk_run_rate_brl"]
    total = memo["reported_total_13wk_brl"]
    # November 2017: the four Monday-start weeks in the weekly series
    nov_weeks = [v for d, v in weekly_rows if d.startswith("2017-11")]
    nov_month = [v for d, v in monthly_rows if d.startswith("2017-11")][0]
    # Complete months only: Aug 2018 is a 1-19 Aug partial month and
    # must not drag the monthly mean (it did in the first version:
    # index 1.508 instead of the diagnostics 1.514 on the old basis).
    # Per-day basis, matching src/diagnose.py: Nov 2017 has 30 days.
    import calendar as _cal
    complete = [(d, v) for d, v in monthly_rows if d != "2018-08-01"]
    total_days = sum(_cal.monthrange(int(d[:4]), int(d[5:7]))[1]
                     for d, _ in complete)
    mean_daily = sum(v for _, v in complete) / total_days
    mean_monthly = float(np.mean([v for _, v in complete]))
    # the forecast's two November weeks (starting 5 and 12 Nov 2018)
    nov_week_mean = float(np.mean(nov_weeks))
    nov_whatif = round(2 * (nov_week_mean - last_week), 2)
    novembers_in_data = len({d[:7] for d, _ in monthly_rows
                             if d[5:7] == "11"})
    return {
        "last_week_brl": round(float(last_week), 2),
        "total_is_13x_last_week": round(float(last_week) * 13, 2) == total,
        "total_at_8wk_run_rate_brl": round(run8 * 13, 2),
        "delta_vs_reported_at_8wk_rate_brl": round(run8 * 13 - total, 2),
        "delta_vs_reported_at_8wk_rate_pct": round(
            (run8 * 13 / total - 1) * 100, 2),
        "total_at_4wk_run_rate_brl": round(run4 * 13, 2),
        "delta_vs_reported_at_4wk_rate_brl": round(run4 * 13 - total, 2),
        "delta_vs_reported_at_4wk_rate_pct": round(
            (run4 * 13 / total - 1) * 100, 2),
        "nov_2017_monthly_brl": round(float(nov_month), 2),
        "nov_2017_weekly_mean_brl": round(nov_week_mean, 2),
        "nov_2017_weeks_in_series": len(nov_weeks),
        "novembers_in_data": novembers_in_data,
        "nov_2017_seasonal_index": round(
            (float(nov_month) / 30) / mean_daily, 3),
        "mean_monthly_brl": round(mean_monthly, 2),
        "nov_whatif_delta_13wk_total_brl": nov_whatif,
        "nov_whatif_delta_pct": round(nov_whatif / total * 100, 2),
        "seasonal_cycles_in_series": round(len(rev) / 52, 2),
        "weeks_in_series": len(rev),
        "weeks_with_one_more_year": len(rev) + 52,
        "seasonal_cycles_with_one_more_year": round((len(rev) + 52) / 52, 2),
    }


def main():
    weekly_rows = read_revenue(DATA / "weekly_series.csv")
    monthly_rows = read_revenue(DATA / "monthly_series.csv")
    rev = np.array([v for _, v in weekly_rows], dtype=float)
    backtest = json.loads((OUTPUTS / "backtest.json").read_text())
    forecast = json.loads((OUTPUTS / "forecast.json").read_text())
    memo = json.loads((OUTPUTS / "stocking_memo.json").read_text())

    result = {
        "generated_by": "src/deeper_insights.py (Phase D block 2)",
        "error_growth": section_error_growth(rev, backtest),
        "holdout_vs_backtest": section_holdout_vs_backtest(rev, backtest),
        "concentration": section_concentration(memo),
        "interval_width": section_interval_width(forecast),
        "what_would_change": section_what_would_change(
            rev, weekly_rows, monthly_rows, memo),
    }
    (OUTPUTS / "deeper_insights.json").write_text(
        json.dumps(result, indent=2, ensure_ascii=False) + "\n")
    print("wrote outputs/deeper_insights.json")
    return result


if __name__ == "__main__":
    main()
