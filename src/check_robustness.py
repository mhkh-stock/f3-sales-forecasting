#!/usr/bin/env python3
"""F3 robustness / regression checks — added in my 18 Dec 2026 review.

I test the variant inputs the original checks never tried: zero and
negative weeks, a declining forecast that wants to go below zero, a
zero run-rate split, date gaps and duplicates in every series file,
split sums, and the total-interval formula (the first published
version summed the weekly bounds and called that a 90% interval for
the total — these checks pin the corrected cumulative-shock form so
that bug cannot come back).

Run:  python3 src/check_robustness.py   (exit 0 = all pass)
"""
import csv
import json
import math
import sys
from datetime import date, timedelta
from pathlib import Path

HERE = Path(__file__).resolve().parent.parent
DATA = HERE / "data"
OUTPUTS = HERE / "outputs"
sys.path.insert(0, str(HERE / "src"))

RESULTS = []


def check(name, ok, detail=""):
    RESULTS.append((name, bool(ok), detail))
    print(f"{'PASS' if ok else 'FAIL'}  {name}"
          + (f"  — {detail}" if detail else ""))


def main():
    import forecast as fc_mod
    import stock_memo as sm_mod

    # ---- total interval: cumulative-shock form, never summed bounds
    lo, hi = fc_mod.total_interval(3180782.67, 41578.90)
    half = 1.6448536269514722 * 41578.90 * math.sqrt(819)
    check("total interval half-width = 1.645*sigma*sqrt(819)",
          abs((hi - lo) / 2 - half) < 0.02, f"half BRL {half:,.2f}")
    check("total interval is narrower than summed weekly bounds",
          hi - lo < 5427745.25 - 935732.49,
          f"width BRL {hi - lo:,.2f} vs summed-bounds BRL 4,492,012.76")
    lo0, hi0 = fc_mod.total_interval(100.0, 0.0)
    check("zero sigma gives a zero-width total interval",
          lo0 == hi0 == 100.0)
    try:
        fc_mod.total_interval(100.0, -1.0)
        check("negative sigma is rejected", False)
    except ValueError:
        check("negative sigma is rejected", True)

    # ---- variant forecasts: declining / negative / zero inputs
    iv, clipped = fc_mod.make_intervals(
        [1000.0, 500.0, -200.0, 0.0], sigma=100.0, horizon=4)
    check("negative point forecast is clipped to zero, never shipped",
          iv[2][0] == 0.0 and all(p >= 0 for p, _, _ in iv), str(iv))
    check("lower bounds never go below zero on variant inputs",
          all(lo >= 0 for _, lo, _ in iv) and clipped >= 1)
    iv_flat, _ = fc_mod.make_intervals([0.0] * 13, sigma=0.0, horizon=13)
    check("all-zero series forecasts all-zero weeks",
          all(p == lo == hi == 0.0 for p, lo, hi in iv_flat))

    # ---- MAPE guards (zero actual is undefined, must say so)
    import backtest as bt_mod
    try:
        bt_mod.mape([100.0, 0.0], [90.0, 10.0])
        check("MAPE with a zero actual raises instead of inf/nan", False)
    except ValueError:
        check("MAPE with a zero actual raises instead of inf/nan", True)
    check("MAPE on normal inputs still computes",
          abs(bt_mod.mape([100.0, 200.0], [110.0, 180.0]) - 10.0) < 1e-9)
    try:
        bt_mod.seasonal_naive_forecast([1.0] * 30, 8)
        check("seasonal-naive refuses a too-short training series", False)
    except ValueError:
        check("seasonal-naive refuses a too-short training series", True)
    snaive = bt_mod.seasonal_naive_forecast(
        [float(i) for i in range(60)], 8)
    check("seasonal-naive reads exactly t-52 on a variant series",
          list(snaive) == [float(i) for i in range(8, 16)])

    # ---- stocking flags on zero variants: valid JSON, no Infinity
    split = {"total_13wk_brl": 0.0, "total_lower_90_brl": 0.0,
             "total_upper_90_brl": 0.0,
             "weeks": [{"point_brl": 0.0}]}
    built = sm_mod.build_split("variant_zero", split, 0.0, 0.0,
                               False, 0)
    check("zero run-rate split gets WATCH with ratio None, not inf",
          built["flag"] == "WATCH"
          and built["ratio_forecast_vs_recent"] is None
          and built["interval_width_share"] is None)
    check("zero-variant split serialises as strict JSON",
          "Infinity" not in json.dumps(built, allow_nan=False))

    # ---- every series file: dates, gaps, duplicates, signs
    def read_csv(name):
        with open(DATA / name, newline="", encoding="utf-8") as fh:
            return list(csv.DictReader(fh))

    weekly = read_csv("weekly_series.csv")
    wdates = [date.fromisoformat(r["period_start"]) for r in weekly]
    check("weekly series: 85 Mondays, 7-day steps, no duplicates",
          len(wdates) == 85 and len(set(wdates)) == 85
          and all(d.weekday() == 0 for d in wdates)
          and all((b - a) == timedelta(days=7)
                  for a, b in zip(wdates, wdates[1:])))
    check("weekly series: no zero/negative revenue, orders or items",
          all(float(r["revenue_brl"]) > 0 and int(r["orders"]) > 0
              and int(r["items"]) >= int(r["orders"]) for r in weekly))
    monthly = read_csv("monthly_series.csv")
    check("monthly series: 20 consecutive months, only Aug 2018 partial",
          len(monthly) == 20
          and [r["period_label"] for r in monthly
               if r["complete"] != "TRUE"] == ["2018-08"])
    for stub in ("weekly_series_2016_stub.csv",
                 "monthly_series_2016_stub.csv",
                 "weekly_series_tail_stub.csv",
                 "monthly_series_tail_stub.csv"):
        rows = read_csv(stub)
        check(f"{stub}: every fragment row flagged complete=FALSE",
              rows and all(r["complete"] == "FALSE" for r in rows))

    # ---- split CSVs reconcile to the weekly series, week by week
    wrev = [float(r["revenue_brl"]) for r in weekly]
    for fname, ncols in (("category_weekly_series.csv", 74),
                         ("region_weekly_series.csv", 27)):
        with open(DATA / fname, newline="", encoding="utf-8") as fh:
            rows = list(csv.reader(fh))
        header, body = rows[0], rows[1:]
        check(f"{fname}: {ncols} named columns, no blank header",
              len(header) - 1 == ncols and "" not in header
              and len(body) == 85)
        sums = [sum(float(x) if x else 0.0 for x in row[1:])
                for row in body]
        check(f"{fname}: weekly sums match the series to the cent",
              all(abs(a - b) <= 0.01 for a, b in zip(sums, wrev)),
              f"max diff BRL {max(abs(a - b) for a, b in zip(sums, wrev)):.4f}")
        check(f"{fname}: no negative cells",
              all(not x or float(x) >= 0 for row in body for x in row[1:]))

    # ---- stored forecast: totals, splits, interval coherence
    fc = json.loads((OUTPUTS / "forecast.json").read_text())
    for name, blk in fc["models"].items():
        pts = [w["point_brl"] for w in blk["weeks"]]
        check(f"{name}: 13 weeks, points sum to the stored total",
              len(pts) == 13
              and abs(sum(pts) - blk["total_13wk_brl"]) <= 0.01)
        exp_lo, exp_hi = fc_mod.total_interval(
            blk["total_13wk_brl"], blk["residual_sigma_brl"])
        check(f"{name}: stored total interval = cumulative-shock form",
              abs(blk["total_lower_90_brl"] - exp_lo) <= 1.00
              and abs(blk["total_upper_90_brl"] - exp_hi) <= 1.00,
              f"BRL {blk['total_lower_90_brl']:,.2f} – "
              f"{blk['total_upper_90_brl']:,.2f}")
        check(f"{name}: total interval is not the summed weekly bounds",
              abs(blk["total_lower_90_brl"]
                  - blk["sum_of_weekly_bounds_brl"][0]) > 1000)
        widths = [w["interval_width_brl"] for w in blk["weeks"]]
        check(f"{name}: weekly widths widen with horizon, bounds >= 0",
              all(b >= a for a, b in zip(widths, widths[1:]))
              and all(w["lower_90_brl"] >= 0 and w["point_brl"] >= 0
                      for w in blk["weeks"]))
    total = fc["models"]["plain_naive"]["total_13wk_brl"]
    for dim in ("by_category", "by_region"):
        splits = fc[dim]["splits"]
        check(f"{dim}: split point totals sum to the reported total",
              abs(sum(s["total_13wk_brl"] for s in splits.values())
                  - total) <= 0.05,
              f"{len(splits)} lines")
        check(f"{dim}: every split total inside its own interval",
              all(s["total_lower_90_brl"] <= s["total_13wk_brl"]
                  <= s["total_upper_90_brl"] for s in splits.values()))
    check("forecast horizon is 13 Monday-start weeks after the series",
          fc["forecast_weeks"][0] == "2018-08-20"
          and fc["forecast_weeks"][-1] == "2018-11-12"
          and len(fc["forecast_weeks"]) == 13)

    # ---- manifest / requirements hygiene
    manifest = (DATA / "data_manifest.json").read_text()
    check("manifest ships no local absolute path",
          "/home/" not in manifest and "C:\\" not in manifest)
    req = (HERE / "requirements.txt").read_text()
    check("requirements cover every third-party import I use",
          all(pkg in req for pkg in
              ("pandas", "numpy", "matplotlib", "statsmodels",
               "scipy", "reportlab", "streamlit", "pyarrow")))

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
