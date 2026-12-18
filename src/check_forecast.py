#!/usr/bin/env python3
"""F3 Phase C (block 1) checks — the 13-week forecast, never trusted.

Independently recomputes the forecast from the raw weekly series CSV
and the F1 database (read-only) with pure Python + numpy/pandas — no
reuse of src/forecast.py's model code — and verifies:
  * 13 forecast weeks per model, starting the week after the series
    ends (20 Aug 2018) and ending 12 Nov 2018;
  * the plain-naive point forecast equals the last observed week
    (BRL 244,675.59) flat, recomputed from the CSV;
  * no negative weekly values; lower <= point <= upper every week;
  * prediction intervals widen monotonically with horizon for every
    model (week-13 width > week-1 width, and every step non-shrinking);
  * interval half-widths match the stated method: 1.645 * sigma *
    sqrt(horizon), with sigma recomputed (naive: std of first
    differences; Holt/SARIMA: std of the refit residuals);
  * 13-week totals reconcile to the JSON; split totals (category and
    region) sum to the plain-naive total within BRL 0.10;
  * every headline number in outputs/backtest.json and
    outputs/summary.json that this forecast relies on (series end,
    holdout MAPEs, selected model) is quoted correctly;
  * the split gates (mean weekly >= BRL 5,000, <= 5 zero weeks) were
    applied as stated, and the excluded splits are listed with reasons;
  * analysis/forecast.md quotes the same headline numbers as the JSON;
  * the charts exist and are non-empty.

A self-count assertion at the end makes the reported check count
reproducible: EXPECTED_CHECKS is the number of check() calls this
script makes, and the run fails if the count ever drifts.

Run:  python3 src/check_forecast.py   (exit code 0 = all pass)
"""
import json
import math
import re
import sqlite3
import sys
import warnings
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent.parent
DATA = HERE / "data"
ANALYSIS = HERE / "analysis"
OUTPUTS = HERE / "outputs"

RESULTS = []
TOL_BRL = 0.10
TOL_SIGMA = 1.0
Z90 = 1.6448536269514722
EXPECTED_CHECKS = 153  # asserted at the end; update if checks are added


def check(name, ok, detail=""):
    RESULTS.append((name, bool(ok), detail))
    print(f"{'PASS' if ok else 'FAIL'}  {name}" + (f"  — {detail}" if detail else ""))


def main():
    weekly = pd.read_csv(DATA / "weekly_series.csv",
                         parse_dates=["period_start"])
    weekly = weekly.sort_values("period_start").reset_index(drop=True)
    rev = weekly["revenue_brl"].to_numpy(dtype=float)
    n = len(rev)
    check("weekly series has 85 points", n == 85, str(n))
    check("series ends at week starting 2018-08-13",
          str(weekly["period_start"].iloc[-1].date()) == "2018-08-13")
    check("series total is BRL 13,312,577.43",
          abs(float(rev.sum()) - 13312577.43) < 0.01,
          f"{float(rev.sum()):,.2f}")
    last_value = float(rev[-1])
    check("last observed week is BRL 244,675.59",
          abs(last_value - 244675.59) < 0.01, f"{last_value:,.2f}")

    fc = json.loads((OUTPUTS / "forecast.json").read_text())
    check("forecast horizon is 13 weeks", fc["horizon_weeks"] == 13)
    check("selected model is plain_naive",
          fc["selected_model"] == "plain_naive")
    expected_weeks = [d.strftime("%Y-%m-%d") for d in
                      pd.date_range("2018-08-20", periods=13, freq="W-MON")]
    check("forecast weeks are 2018-08-20 to 2018-11-12",
          fc["forecast_weeks"] == expected_weeks, str(fc["forecast_weeks"]))
    check("stub tail recorded as not modelled",
          "137,097.25" in fc["stub_tail_not_modelled"])

    # ---- per-model structural checks ----
    for name in ["plain_naive", "holt", "sarima"]:
        blk = fc["models"][name]
        wks = blk["weeks"]
        check(f"{name}: exactly 13 forecast weeks", len(wks) == 13)
        check(f"{name}: weeks match the expected dates",
              [w["week_start"] for w in wks] == expected_weeks)
        check(f"{name}: horizons are 1..13",
              [w["horizon"] for w in wks] == list(range(1, 14)))
        check(f"{name}: no negative point values",
              all(w["point_brl"] >= 0 for w in wks))
        check(f"{name}: no negative interval bounds",
              all(w["lower_90_brl"] >= 0 and w["upper_90_brl"] >= 0
                  for w in wks))
        check(f"{name}: lower <= point <= upper every week",
              all(w["lower_90_brl"] <= w["point_brl"] <= w["upper_90_brl"]
                  for w in wks))
        widths = [w["interval_width_brl"] for w in wks]
        check(f"{name}: interval widths widen monotonically",
              all(widths[i + 1] >= widths[i] - 0.01 for i in range(12))
              and widths[-1] > widths[0],
              f"w1 {widths[0]:,.2f} -> w13 {widths[-1]:,.2f}")
        check(f"{name}: 13-week total reconciles to its weeks",
              abs(blk["total_13wk_brl"]
                  - sum(w["point_brl"] for w in wks)) <= TOL_BRL,
              f"{blk['total_13wk_brl']:,.2f}")
        # Total interval: cumulative-shock form (18 Dec 2026 fix).
        # Summing weekly bounds is NOT a 90% interval for the total;
        # that sum is stored only as a labelled diagnostic.
        _half = Z90 * blk["residual_sigma_brl"] * math.sqrt(819)
        check(f"{name}: total interval = 1.645*sigma*sqrt(819) form",
              abs(blk["total_lower_90_brl"]
                  - max(blk["total_13wk_brl"] - _half, 0.0)) <= 1.00
              and abs(blk["total_upper_90_brl"]
                      - (blk["total_13wk_brl"] + _half)) <= 1.00
              and abs(blk["sum_of_weekly_bounds_brl"][0]
                      - sum(w["lower_90_brl"] for w in wks)) <= TOL_BRL)

    # ---- plain naive recomputed from scratch ----
    naive = fc["models"]["plain_naive"]
    check("plain naive: every week equals the last observed week",
          all(abs(w["point_brl"] - last_value) < 0.01
              for w in naive["weeks"]))
    check("plain naive: 13-week total is 13 x last week",
          abs(naive["total_13wk_brl"] - 13 * last_value) <= TOL_BRL,
          f"{naive['total_13wk_brl']:,.2f} vs {13 * last_value:,.2f}")
    sigma_naive = float(np.std(np.diff(rev), ddof=1))
    check("plain naive: residual sigma recomputed (std of 1st differences)",
          abs(naive["residual_sigma_brl"] - sigma_naive) <= TOL_SIGMA,
          f"{naive['residual_sigma_brl']:,.2f} vs {sigma_naive:,.2f}")
    for i, w in enumerate(naive["weeks"]):
        h = i + 1
        expected_half = Z90 * sigma_naive * math.sqrt(h)
        lo = max(0.0, last_value - expected_half)
        hi = last_value + expected_half
        check(f"plain naive: week {h} interval matches 1.645*sigma*sqrt(h)",
              abs(w["lower_90_brl"] - round(lo, 2)) <= TOL_BRL
              and abs(w["upper_90_brl"] - round(hi, 2)) <= TOL_BRL,
              f"w{h} [{w['lower_90_brl']:,.2f}, {w['upper_90_brl']:,.2f}]"
              f" vs [{lo:,.2f}, {hi:,.2f}]")
    check("plain naive: exactly 1 lower bound clipped to zero (week 13)",
          naive["lower_bounds_clipped_to_zero"] == 1,
          str(naive["lower_bounds_clipped_to_zero"]))

    # ---- Holt / SARIMA: refit residuals recompute sigma, intervals
    #      checked against the stated method with the stored sigma ----
    try:
        from statsmodels.tsa.holtwinters import ExponentialSmoothing
        from statsmodels.tsa.statespace.sarimax import SARIMAX
        have_sm = True
    except ImportError:
        have_sm = False
    check("statsmodels available for the refit checks", have_sm)
    if have_sm:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            holt_fit = ExponentialSmoothing(rev, trend="add",
                                            seasonal=None).fit(optimized=True)
        holt_resid = np.asarray(holt_fit.resid, dtype=float)
        holt_resid = holt_resid[np.isfinite(holt_resid)]
        sigma_holt = float(np.std(holt_resid, ddof=1))
        holt = fc["models"]["holt"]
        check("holt: residual sigma recomputed from a fresh fit",
              abs(holt["residual_sigma_brl"] - sigma_holt) <= TOL_SIGMA,
              f"{holt['residual_sigma_brl']:,.2f} vs {sigma_holt:,.2f}")
        holt_fc = np.asarray(holt_fit.forecast(13), dtype=float)
        check("holt: point forecast recomputed from a fresh fit",
              all(abs(w["point_brl"] - round(float(v), 2)) <= TOL_BRL
                  for w, v in zip(holt["weeks"], holt_fc)),
              f"first {holt['weeks'][0]['point_brl']:,.2f} vs "
              f"{holt_fc[0]:,.2f}")
        for i, w in enumerate(holt["weeks"]):
            h = i + 1
            expected_half = Z90 * sigma_holt * math.sqrt(h)
            lo = max(0.0, float(holt_fc[i]) - expected_half)
            hi = float(holt_fc[i]) + expected_half
            check(f"holt: week {h} interval matches 1.645*sigma*sqrt(h)",
                  abs(w["lower_90_brl"] - round(lo, 2)) <= TOL_BRL
                  and abs(w["upper_90_brl"] - round(hi, 2)) <= TOL_BRL,
                  f"w{h} [{w['lower_90_brl']:,.2f}, "
                  f"{w['upper_90_brl']:,.2f}]")
        sarima = fc["models"]["sarima"]
        order = eval(sarima["order"])  # noqa: S307 — own JSON, fixed grid
        sorder = eval(sarima["seasonal_order"])  # noqa: S307
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            sar_fit = SARIMAX(rev, order=order, seasonal_order=sorder,
                              enforce_stationarity=False,
                              enforce_invertibility=False,
                              loglikelihood_burn=0).fit(
                                  disp=False, maxiter=200)
        sar_resid = np.asarray(sar_fit.resid, dtype=float)
        sar_resid = sar_resid[np.isfinite(sar_resid)]
        sigma_sar = float(np.std(sar_resid, ddof=1))
        check("sarima: residual sigma recomputed from a fresh fit",
              abs(sarima["residual_sigma_brl"] - sigma_sar) <= TOL_SIGMA,
              f"{sarima['residual_sigma_brl']:,.2f} vs {sigma_sar:,.2f}")
        check("sarima: AIC recomputed from a fresh fit",
              abs(sarima["aic"] - round(float(sar_fit.aic), 2)) <= 0.05,
              f"{sarima['aic']} vs {float(sar_fit.aic):.2f}")
        check("sarima: likelihood is genuinely evaluated (llf < 0)",
              float(sar_fit.llf) < 0, f"llf {float(sar_fit.llf):.2f}")
        sar_fc = np.asarray(sar_fit.forecast(13), dtype=float)
        check("sarima: point forecast recomputed from a fresh fit",
              all(abs(w["point_brl"] - round(float(v), 2)) <= TOL_BRL
                  for w, v in zip(sarima["weeks"], sar_fc)),
              f"first {sarima['weeks'][0]['point_brl']:,.2f} vs "
              f"{sar_fc[0]:,.2f}")
        for i, w in enumerate(sarima["weeks"]):
            h = i + 1
            expected_half = Z90 * sigma_sar * math.sqrt(h)
            lo = max(0.0, float(sar_fc[i]) - expected_half)
            hi = float(sar_fc[i]) + expected_half
            check(f"sarima: week {h} interval matches 1.645*sigma*sqrt(h)",
                  abs(w["lower_90_brl"] - round(lo, 2)) <= TOL_BRL
                  and abs(w["upper_90_brl"] - round(hi, 2)) <= TOL_BRL,
                  f"w{h} [{w['lower_90_brl']:,.2f}, "
                  f"{w['upper_90_brl']:,.2f}]")

    # ---- splits: gates, reconciliation, rebuild from the F1 DB ----
    f1_db = HERE.parent / "f1-ecommerce-revenue-cohort-churn" / "powerbi" / "f1_powerbi.db"
    con = sqlite3.connect(f"file:{f1_db}?mode=ro", uri=True)
    weeks_idx = pd.date_range("2017-01-02", periods=85, freq="W-MON")

    def _weekly(join_sql, group_col):
        q = f"""
        SELECT {group_col} AS g, d.date_id AS dt, SUM(f.price) AS rev
        FROM fact_order_items f
        JOIN dim_date d ON d.date_id = f.date_id
        {join_sql}
        WHERE f.order_status NOT IN ('canceled','unavailable')
          AND d.date_id >= '2017-01-02' AND d.date_id < '2018-08-20'
        GROUP BY {group_col}, d.date_id
        """
        df = pd.read_sql(q, con)
        df["dt"] = pd.to_datetime(df["dt"])
        df["wk"] = df["dt"] - pd.to_timedelta(df["dt"].dt.weekday, unit="D")
        agg = df.groupby(["g", "wk"])["rev"].sum().reset_index()
        return agg.pivot(index="wk", columns="g", values="rev").reindex(
            weeks_idx).fillna(0.0)

    for dim, key, other in [("category", "by_category", "other_categories"),
                            ("region", "by_region", "other_states")]:
        d = fc[key]
        join = ("JOIN dim_product p ON p.product_id = f.product_id"
                if dim == "category" else
                "JOIN dim_customer c ON c.customer_id = f.customer_id")
        gcol = ("p.product_category_name" if dim == "category"
                else "c.customer_state")
        piv = _weekly(join, gcol)
        check(f"{dim}: split series sums to the series total",
              abs(float(piv.values.sum()) - 13312577.43) < 0.01,
              f"{float(piv.values.sum()):,.2f}")
        check(f"{dim}: gates are mean >= BRL 5,000 and <= 5 zero weeks",
              d["gates"]["mean_weekly_revenue_min_brl"] == 5000.0
              and d["gates"]["max_zero_weeks"] == 5)
        passing = []
        for col in piv.columns:
            s = piv[col]
            if float(s.mean()) >= 5000.0 and int((s == 0).sum()) <= 5:
                passing.append(str(col))
        check(f"{dim}: passing splits recomputed from the F1 DB",
              sorted(passing) == sorted(d["splits_passing"]),
              str(sorted(passing)))
        check(f"{dim}: excluded splits count matches the DB",
              len(d["splits_excluded"])
              == len(piv.columns) - len(passing),
              f"{len(d['splits_excluded'])} excluded")
        check(f"{dim}: every excluded split has a reason recorded",
              all("reason" in e and e["reason"] for e in d["splits_excluded"]))
        split_total = sum(v["total_13wk_brl"] for v in d["splits"].values())
        check(f"{dim}: split totals sum to the plain-naive total",
              abs(split_total - naive["total_13wk_brl"]) <= TOL_BRL,
              f"{split_total:,.2f} vs {naive['total_13wk_brl']:,.2f}")
        check(f"{dim}: 'other' split is present",
              other in d["splits"], other)
        for col in passing:
            s = piv[col].to_numpy(dtype=float)
            blk = d["splits"][col]
            check(f"{dim} {col}: 13-week total is 13 x last week",
                  abs(blk["total_13wk_brl"] - 13 * s[-1]) <= TOL_BRL,
                  f"{blk['total_13wk_brl']:,.2f} vs {13 * s[-1]:,.2f}")
            check(f"{dim} {col}: weeks are 13 and non-negative",
                  len(blk["weeks"]) == 13
                  and all(w["point_brl"] >= 0 for w in blk["weeks"]))
    con.close()

    # ---- reconciliation with Phase A / Phase B records ----
    bt = json.loads((OUTPUTS / "backtest.json").read_text())
    sm = json.loads((OUTPUTS / "summary.json").read_text())
    check("backtest.json: selected model is plain_naive",
          bt["selected_model"] == "plain_naive")
    check("backtest.json: plain-naive backtest MAPE is 21.92%",
          bt["models"]["plain_naive"]["overall_mape_pct"] == 21.92)
    check("backtest.json: holt holdout MAPE is 18.19%",
          bt["holdout"]["models"]["holt"]["mape_pct"] == 18.19)
    check("backtest.json: sarima holdout MAPE is 16.95%",
          bt["holdout"]["models"]["sarima"]["mape_pct"] == 16.95)
    check("backtest.json: Phase A bar is 20.56%",
          bt["holdout"]["phase_a_bar_mape_pct"] == 20.56)
    check("summary.json: series total is BRL 13,312,577.43",
          sm["total_revenue_brl"] == 13312577.43)
    check("summary.json: plain-naive holdout MAPE is 20.56%",
          sm["plain_naive_mape_pct"] == 20.56)
    check("forecast.json quotes the backtest MAPEs correctly",
          fc["backtest_reference"]["selected_model_backtest_mape_pct"] == 21.92
          and fc["backtest_reference"]["holt_holdout_mape_pct"] == 18.19
          and fc["backtest_reference"]["sarima_holdout_mape_pct"] == 16.95
          and fc["backtest_reference"]["phase_a_bar_mape_pct"] == 20.56)

    # ---- report agrees with the JSON ----
    report = (ANALYSIS / "forecast.md").read_text()
    for name in ["plain_naive", "holt", "sarima"]:
        blk = fc["models"][name]
        check(f"forecast.md quotes the {name} 13-week total",
              f"{blk['total_13wk_brl']:,.2f}" in report,
              f"{blk['total_13wk_brl']:,.2f}")
    check("forecast.md states the week-1 interval width (plain naive)",
          f"{naive['weeks'][0]['interval_width_brl']:,.2f}" in report)
    check("forecast.md states the week-13 interval width (plain naive)",
          f"{naive['weeks'][12]['interval_width_brl']:,.2f}" in report)
    check("forecast.md names the selected model", "plain_naive" in report)
    check("forecast.md states the missing-2018-Q4 caveat",
          "2018 Q4" in report and "no 2018 q4" in report.lower())

    # ---- charts ----
    for chart in ["forecast_chart.png", "forecast_by_category.png"]:
        p = OUTPUTS / chart
        check(f"chart {chart} exists and is non-empty",
              p.exists() and p.stat().st_size > 10000,
              f"{p.stat().st_size if p.exists() else 'missing'} B")

    # ---- self-count: the reported check count must be reproducible ----
    # (len is read before this check appends itself, hence the +1)
    check("self-count: check total matches EXPECTED_CHECKS",
          len(RESULTS) + 1 == EXPECTED_CHECKS,
          f"ran {len(RESULTS) + 1} checks, expected {EXPECTED_CHECKS}")

    failed = [r for r in RESULTS if not r[1]]
    print(f"\n{len(RESULTS) - len(failed)}/{len(RESULTS)} checks passed, "
          f"{len(failed)} failed")
    if failed:
        for name, _, detail in failed:
            print(f"  FAILED: {name} — {detail}")
        sys.exit(1)
    print("ALL CHECKS PASSED")


if __name__ == "__main__":
    main()
