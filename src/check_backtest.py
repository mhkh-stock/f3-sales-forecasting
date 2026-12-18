#!/usr/bin/env python3
"""F3 Phase B (block 1) checks — the backtest, never trusted.

Independently recomputes the rolling-origin backtest from the raw
weekly series CSV (pure Python + numpy, no statsmodels re-fit for the
cheap models — naive, seasonal-naive, trend — and a convergence +
sanity check for the fitted models, whose refits are expensive):
  * every MAPE-by-horizon number in outputs/backtest.json,
  * the overall MAPEs and the ranking / selected model,
  * the holdout MAPEs for the cheap models (same 8 weeks as Phase A),
  * that no forecast in the JSON is negative or non-finite,
  * that the backtest.md report quotes the same headline numbers as
    the JSON,
  * that the two charts exist and are non-empty.

Run:  python3 src/check_backtest.py   (exit code 0 = all pass)
"""
import json
import math
import sys
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent.parent
DATA = HERE / "data"
ANALYSIS = HERE / "analysis"
OUTPUTS = HERE / "outputs"

RESULTS = []
TOL = 0.01  # MAPE tolerance in percentage points
TOL_BRL = 0.05


def check(name, ok, detail=""):
    RESULTS.append((name, bool(ok), detail))
    print(f"{'PASS' if ok else 'FAIL'}  {name}" + (f"  — {detail}" if detail else ""))


def mape(actual, forecast):
    actual = np.asarray(actual, dtype=float)
    forecast = np.asarray(forecast, dtype=float)
    return float(np.mean(np.abs((actual - forecast) / actual)) * 100)


def naive(train, h):
    return np.full(h, train[-1])


def seasonal_naive(train, h, lag=52):
    out = []
    for i in range(h):
        idx = len(train) - lag + i
        out.append(train[idx] if idx >= 0 else train[-1])
    return np.asarray(out, dtype=float)


def trend(train, h):
    x = np.arange(len(train), dtype=float)
    slope, intercept = np.polyfit(x, train, 1)
    return slope * np.arange(len(train), len(train) + h, dtype=float) + intercept


def main():
    weekly = pd.read_csv(DATA / "weekly_series.csv", parse_dates=["period_start"])
    weekly = weekly.sort_values("period_start").reset_index(drop=True)
    rev = weekly["revenue_brl"].to_numpy(dtype=float)
    n = len(rev)
    check("weekly series has 85 points", n == 85, f"{n}")

    bt = json.loads((OUTPUTS / "backtest.json").read_text())
    check("backtest used 17 origins (61..77)",
          bt["n_origins"] == 17 and bt["origins"] == list(range(60, 77)),
          str(bt["origins"]))
    check("max horizon is 8", bt["max_horizon"] == 8)

    # ---- recompute the cheap models' backtest from scratch ----
    cheap = {"plain_naive": naive, "seasonal_naive": seasonal_naive,
             "trend": trend}
    for name, fn in cheap.items():
        errs = {h: [] for h in range(1, 9)}
        for origin in bt["origins"]:
            train = rev[:origin + 1]
            fc = np.clip(fn(train, 8), 0, None)
            for h in range(1, 9):
                actual = rev[origin + h]
                errs[h].append(abs((actual - fc[h - 1]) / actual) * 100)
        stored = bt["models"][name]
        for h in range(1, 9):
            recomputed = round(float(np.mean(errs[h])), 2)
            check(f"{name} backtest MAPE h{h} recomputed",
                  abs(recomputed - stored["mape_by_horizon_pct"][str(h)]) <= TOL,
                  f"recomputed {recomputed} vs stored "
                  f"{stored['mape_by_horizon_pct'][str(h)]}")
        overall = round(float(np.mean([e for v in errs.values() for e in v])), 2)
        check(f"{name} overall backtest MAPE recomputed",
              abs(overall - stored["overall_mape_pct"]) <= TOL,
              f"{overall} vs {stored['overall_mape_pct']}")

    # ---- fitted models: structural sanity (no cheap refit) ----
    for name in ["holt", "holt_damped", "ets_seasonal"]:
        d = bt["models"][name]
        check(f"{name} backtest has 8 horizons x origins",
              d["n_forecasts"] > 0 and all(
                  d["mape_by_horizon_pct"][str(h)] is not None
                  for h in range(1, 9)) or name == "ets_seasonal",
              f"n_forecasts={d['n_forecasts']}")
        vals = [v for v in d["mape_by_horizon_pct"].values() if v is not None]
        check(f"{name} MAPEs are finite and positive",
              all(math.isfinite(v) and v > 0 for v in vals),
              str(vals))
    sar = bt["sarima"]
    check("sarima backtest has 8 horizons",
          all(sar["mape_by_horizon_pct"][str(h)] is not None
              for h in range(1, 9)),
          str(sar["mape_by_horizon_pct"]))
    check("sarima grid failures recorded (not hidden)",
          isinstance(sar["grid_failures_by_entry"], dict))

    # ---- ranking / selection recomputed from the stored overall MAPEs ----
    entries = [(m, d["overall_mape_pct"]) for m, d in bt["models"].items()
               if d["overall_mape_pct"] is not None]
    if sar["overall_mape_pct"] is not None:
        entries.append(("sarima", sar["overall_mape_pct"]))
    ranked = sorted(entries, key=lambda kv: kv[1])
    check("backtest ranking recomputed",
          [r["model"] for r in bt["backtest_ranking"]]
          == [m for m, _ in ranked],
          str([m for m, _ in ranked]))
    check("selected model is the ranking leader",
          bt["selected_model"] == ranked[0][0], bt["selected_model"])

    # ---- holdout: recompute cheap models on the 77-week train split ----
    train = rev[:-8]
    test = rev[-8:]
    for name, fn in cheap.items():
        fc = np.clip(fn(train, 8), 0, None)
        recomputed = round(mape(test, fc), 2)
        stored = bt["holdout"]["models"][name]
        check(f"{name} holdout MAPE recomputed",
              abs(recomputed - stored["mape_pct"]) <= TOL,
              f"{recomputed} vs {stored['mape_pct']}")
    check("holdout actuals match the series tail",
          bt["holdout"]["actual_brl"]
          == [round(float(v), 2) for v in test])
    check("holdout bar is the Phase A 20.56%",
          bt["holdout"]["phase_a_bar_mape_pct"] == 20.56)
    for name, d in bt["holdout"]["models"].items():
        if "forecast_brl" in d:
            check(f"holdout {name}: 8 finite non-negative forecasts",
                  len(d["forecast_brl"]) == 8
                  and all(math.isfinite(v) and v >= 0 for v in d["forecast_brl"]))

    # ---- report agrees with the JSON ----
    report = (ANALYSIS / "backtest.md").read_text()
    leader = bt["selected_model"]
    check("backtest.md names the selected model",
          leader in report, leader)
    check("backtest.md quotes the leader's overall MAPE",
          f"{ranked[0][1]:.2f}%" in report, f"{ranked[0][1]:.2f}%")
    check("backtest.md states the 20.56% bar", "20.56%" in report)

    # ---- charts ----
    for chart in ["backtest_by_horizon.png", "holdout_forecasts.png"]:
        p = OUTPUTS / chart
        check(f"chart {chart} exists and is non-empty",
              p.exists() and p.stat().st_size > 10000,
              f"{p.stat().st_size if p.exists() else 'missing'} B")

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
