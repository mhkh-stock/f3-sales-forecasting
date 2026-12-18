#!/usr/bin/env python3
"""F3 Phase A data-quality checks — all must pass, 0 failures.

Three independent sources are reconciled, F1-style:
  (a) the F1 Power BI model DB (source of the series),
  (b) the built series CSVs + manifest,
  (c) the raw Olist CSVs (pure-Python recompute, no SQL).
Plus structural checks on the series, the holdout split, the baseline
MAPE recomputation, and the diagnostics summary.

Run:  python3 src/checks.py   (exit code 0 = all pass)
"""
import csv
import hashlib
import json
import sqlite3
import sys
from datetime import date, timedelta
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent.parent
F1 = HERE.parent / "f1-ecommerce-revenue-cohort-churn"
F1_DB = F1 / "powerbi" / "f1_powerbi.db"
RAW_ORDERS = F1 / "data" / "raw" / "olist_orders_dataset.csv"
RAW_ITEMS = F1 / "data" / "raw" / "olist_order_items_dataset.csv"
DATA = HERE / "data"
OUTPUTS = HERE / "outputs"

# Published F1 constants (PLAN.md / verified_measures.json)
F1_RESTATEMENT_REVENUE = 13494400.74   # excl. canceled/unavailable
F1_ALL_STATUS_REVENUE = 13591643.70
F1_RESTATEMENT_ROWS = 112101
F1_RESTATEMENT_ORDERS = 98199
TOL = 0.01

RESULTS = []


def check(name, ok, detail=""):
    RESULTS.append((name, bool(ok), detail))
    print(f"{'PASS' if ok else 'FAIL'}  {name}" + (f"  — {detail}" if detail else ""))


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def raw_restated_totals():
    """Pure-Python recompute from raw Olist CSVs (no SQL, no DB)."""
    status = {}
    order_date = {}
    with open(RAW_ORDERS, newline="", encoding="utf-8") as f:
        for row in csv.DictReader(f):
            status[row["order_id"]] = row["order_status"]
            order_date[row["order_id"]] = row["order_purchase_timestamp"][:10]
    total = 0.0
    total_rows = 0
    series_total = 0.0
    series_rows = 0
    orders = set()
    with open(RAW_ITEMS, newline="", encoding="utf-8") as f:
        for row in csv.DictReader(f):
            oid = row["order_id"]
            if status.get(oid) in ("canceled", "unavailable"):
                continue
            price = float(row["price"])
            total += price
            total_rows += 1
            orders.add(oid)
            d = order_date[oid]
            if "2017-01-02" <= d <= "2018-08-19":
                series_total += price
                series_rows += 1
    return total, total_rows, len(orders), series_total, series_rows


def main():
    weekly = pd.read_csv(DATA / "weekly_series.csv", parse_dates=["period_start"])
    monthly = pd.read_csv(DATA / "monthly_series.csv", parse_dates=["period_start"])
    stub_w = pd.read_csv(DATA / "weekly_series_2016_stub.csv", parse_dates=["period_start"])
    stub_m = pd.read_csv(DATA / "monthly_series_2016_stub.csv", parse_dates=["period_start"])
    tail_w = pd.read_csv(DATA / "weekly_series_tail_stub.csv", parse_dates=["period_start"])
    tail_m = pd.read_csv(DATA / "monthly_series_tail_stub.csv", parse_dates=["period_start"])
    manifest = json.loads((DATA / "data_manifest.json").read_text())
    summary = json.loads((OUTPUTS / "summary.json").read_text())

    con = sqlite3.connect(f"file:{F1_DB}?mode=ro", uri=True)
    cur = con.cursor()
    db_rows, db_rev = cur.execute(
        "SELECT COUNT(*), ROUND(SUM(price),2) FROM fact_order_items "
        "WHERE order_status NOT IN ('canceled','unavailable')").fetchone()
    db_all_rev = cur.execute(
        "SELECT ROUND(SUM(price),2) FROM fact_order_items").fetchone()[0]
    db_orders = cur.execute(
        "SELECT COUNT(DISTINCT order_id) FROM fact_order_items "
        "WHERE order_status NOT IN ('canceled','unavailable')").fetchone()[0]
    db_min, db_max = cur.execute(
        "SELECT MIN(date_id), MAX(date_id) FROM fact_order_items").fetchone()
    con.close()

    w_rev = float(weekly["revenue_brl"].sum())
    m_rev = float(monthly["revenue_brl"].sum())
    stub_rev = float(stub_w["revenue_brl"].sum())
    tail_rev = float(tail_w["revenue_brl"].sum())

    # ---- (1) reconciliation vs F1 ----
    check("DB restated rows = F1 112,101", db_rows == F1_RESTATEMENT_ROWS, f"{db_rows:,}")
    check("DB restated revenue = BRL 13,494,400.74",
          abs(db_rev - F1_RESTATEMENT_REVENUE) <= TOL, f"BRL {db_rev:,.2f}")
    check("DB all-status revenue = BRL 13,591,643.70",
          abs(db_all_rev - F1_ALL_STATUS_REVENUE) <= TOL, f"BRL {db_all_rev:,.2f}")
    check("DB restated orders = 98,199", db_orders == F1_RESTATEMENT_ORDERS, f"{db_orders:,}")
    check("DB date range covers series (2016-09-04 to 2018-09-03)",
          db_min == "2016-09-04" and db_max == "2018-09-03", f"{db_min} to {db_max}")
    check("weekly + 2016 stub + tail stub = F1 restated total",
          abs(w_rev + stub_rev + tail_rev - F1_RESTATEMENT_REVENUE) <= TOL,
          f"{w_rev:,.2f} + {stub_rev:,.2f} + {tail_rev:,.2f} = {w_rev + stub_rev + tail_rev:,.2f}")
    check("weekly sum = monthly sum",
          abs(w_rev - m_rev) <= TOL, f"weekly {w_rev:,.2f} vs monthly {m_rev:,.2f}")
    check("weekly orders + stub orders + tail orders = 98,199",
          int(weekly["orders"].sum() + stub_w["orders"].sum() + tail_w["orders"].sum())
          == F1_RESTATEMENT_ORDERS,
          f"{int(weekly['orders'].sum()):,} + {int(stub_w['orders'].sum()):,} + "
          f"{int(tail_w['orders'].sum()):,}")
    check("2016 stub revenue = BRL 44,726.06 (restated; F1's 49,785.92 is all-status)",
          abs(stub_rev - 44726.06) <= TOL, f"BRL {stub_rev:,.2f}")
    check("tail stub revenue = BRL 137,097.25 (20 Aug - 3 Sep 2018)",
          abs(tail_rev - 137097.25) <= TOL, f"BRL {tail_rev:,.2f}")
    check("manifest restated total = F1 figure",
          abs(manifest["restated_total_revenue_brl"] - F1_RESTATEMENT_REVENUE) <= TOL)
    check("manifest weekly points = actual rows",
          manifest["weekly_points"] == len(weekly), f"{manifest['weekly_points']}")

    # ---- (2) independent raw-CSV recompute (no SQL, no DB) ----
    raw_total, raw_rows, raw_orders, raw_series, raw_series_rows = raw_restated_totals()
    check("raw-CSV restated revenue = F1 restated total",
          abs(raw_total - F1_RESTATEMENT_REVENUE) <= TOL, f"BRL {raw_total:,.2f}")
    check("raw-CSV restated rows = 112,101", raw_rows == F1_RESTATEMENT_ROWS, f"{raw_rows:,}")
    check("raw-CSV restated orders = 98,199", raw_orders == F1_RESTATEMENT_ORDERS,
          f"{raw_orders:,}")
    check("raw-CSV series-range revenue = weekly series total",
          abs(raw_series - w_rev) <= TOL, f"BRL {raw_series:,.2f} vs {w_rev:,.2f}")
    check("raw-CSV series-range rows = weekly items total",
          raw_series_rows == int(weekly["items"].sum()),
          f"{raw_series_rows:,} vs {int(weekly['items'].sum()):,}")

    # ---- (3) series structure ----
    check("weekly points = 85", len(weekly) == 85, f"{len(weekly)}")
    check("monthly points = 20 (19 complete + Aug 2018 partial)", len(monthly) == 20,
          f"{len(monthly)}")
    check("complete months = 19",
          int((monthly["complete"].astype(str).str.upper() == "TRUE").sum()) == 19)
    check("only 2018-08 flagged incomplete in monthly",
          monthly.loc[monthly["complete"].astype(str).str.upper() != "TRUE",
                        "period_label"].tolist() == ["2018-08"])
    check("all weekly rows flagged complete",
          bool((weekly["complete"].astype(str).str.upper() == "TRUE").all()))
    expected_starts = pd.date_range("2017-01-02", "2018-08-13", freq="7D")
    check("weekly starts are consecutive Mondays 2017-01-02 to 2018-08-13",
          list(weekly["period_start"]) == list(expected_starts))
    expected_months = pd.date_range("2017-01-01", "2018-08-01", freq="MS")
    check("monthly starts are consecutive 1st-of-month Jan 2017 to Aug 2018",
          list(monthly["period_start"]) == list(expected_months))
    check("no 2016 dates in main series",
          bool((weekly["period_start"] >= "2017-01-01").all()
               and (monthly["period_start"] >= "2017-01-01").all()))
    check("no dates after 2018-08-19 in main series",
          bool((weekly["period_start"] <= "2018-08-13").all()
               and (monthly["period_start"] <= "2018-08-01").all()))
    check("all weekly revenue > 0 and orders > 0",
          bool((weekly["revenue_brl"] > 0).all() and (weekly["orders"] > 0).all()))
    check("all weekly items >= orders",
          bool((weekly["items"] >= weekly["orders"]).all()))
    check("weekly AOV = revenue / orders (every row)",
          bool(np.allclose(weekly["revenue_brl"] / weekly["orders"],
                           weekly["avg_order_value_brl"], atol=0.01)))
    check("monthly AOV = revenue / orders (every row)",
          bool(np.allclose(monthly["revenue_brl"] / monthly["orders"],
                           monthly["avg_order_value_brl"], atol=0.01)))
    check("weekly period_label matches ISO week of period_start",
          all(f"{d.isocalendar()[0]}-W{d.isocalendar()[1]:02d}" == lbl
              for d, lbl in zip(weekly["period_start"].dt.date, weekly["period_label"])))
    check("2016 stub has 5 weekly / 3 monthly points (Sep, Oct, Dec; Nov = 0 orders)",
          len(stub_w) == 5 and len(stub_m) == 3,
          f"weekly {len(stub_w)}, monthly {len(stub_m)}")
    check("manifest file hashes match the series CSVs",
          manifest["files"]["weekly_series.csv"] == sha256(DATA / "weekly_series.csv")
          and manifest["files"]["monthly_series.csv"] == sha256(DATA / "monthly_series.csv"))

    # ---- (4) holdout split + baseline MAPE recomputation ----
    rev = weekly["revenue_brl"].to_numpy(dtype=float)
    n = len(rev)
    train, test = rev[:-8], rev[-8:]
    check("train = 77 weeks, holdout = last 8 weeks",
          len(train) == 77 and len(test) == 8, f"{len(train)} / {len(test)}")
    check("holdout actuals in summary = last 8 weekly revenues",
          [round(float(v), 2) for v in test] == summary["holdout_actual_brl"])
    s_forecast = np.array([rev[n - 8 + i - 52] for i in range(8)])
    check("seasonal-naive forecast = revenue 52 weeks earlier (recomputed)",
          [round(float(v), 2) for v in s_forecast]
          == summary["holdout_seasonal_naive_forecast_brl"])
    s_mape = float(np.mean(np.abs((test - s_forecast) / test)) * 100)
    check("seasonal-naive MAPE recomputed = summary value",
          abs(s_mape - summary["seasonal_naive_mape_pct"]) <= 0.01,
          f"{s_mape:.2f}%")
    n_mape = float(np.mean(np.abs((test - train[-1]) / test)) * 100)
    check("plain-naive MAPE recomputed = summary value",
          abs(n_mape - summary["plain_naive_mape_pct"]) <= 0.01, f"{n_mape:.2f}%")
    check("plain naive beats seasonal-naive on this holdout (trend dominates)",
          summary["plain_naive_mape_pct"] < summary["seasonal_naive_mape_pct"],
          f"{summary['plain_naive_mape_pct']:.2f}% < {summary['seasonal_naive_mape_pct']:.2f}%")

    # ---- (5) diagnostics summary recomputation ----
    check("summary weekly points = 85", summary["weekly_points"] == 85)
    check("summary total revenue = weekly sum",
          abs(summary["total_revenue_brl"] - w_rev) <= TOL)
    slope, _ = np.polyfit(np.arange(n, dtype=float), rev, 1)
    check("trend slope recomputed = summary value",
          abs(slope - summary["trend_slope_brl_per_week"]) <= 0.01,
          f"BRL {slope:,.2f}/week")
    from statsmodels.tsa.stattools import adfuller
    p_level = float(adfuller(rev, autolag="AIC", result_object=False)[1])
    check("ADF level p-value recomputed = summary value",
          abs(p_level - summary["adf_level"]["p_value"]) <= 0.001,
          f"p = {p_level:.4f} (non-stationary at 5%)")
    check("ADF says level non-stationary, first difference stationary",
          summary["adf_level"]["stationary_at_5pct"] is False
          and summary["adf_first_difference"]["stationary_at_5pct"] is True)
    mc = monthly[monthly["complete"].astype(str).str.upper() == "TRUE"].copy()
    mc = mc.assign(month=mc["period_start"].dt.month)
    # Per-day basis (18 Dec 2026 fix): Nov has 30 days, Feb 28 — the
    # old monthly-mean index marked short months down for their length.
    import calendar as _cal
    mc["days"] = [_cal.monthrange(d.year, d.month)[1]
                  for d in mc["period_start"]]
    nov_idx = float((mc[mc["month"] == 11]["revenue_brl"] / 30).mean()
                    / (mc["revenue_brl"].sum() / mc["days"].sum()))
    check("Nov seasonal index recomputed = 1.532 (per-day)",
          abs(nov_idx - summary["seasonal_index_by_month"]["11"]) <= 0.001,
          f"{nov_idx:.3f}")
    check("peak month = 2017-11, BRL 1,003,862.14",
          summary["peak_month"].startswith("2017-11")
          and abs(mc["revenue_brl"].max() - 1003862.14) <= TOL)
    check("charts exist and are non-empty",
          (OUTPUTS / "weekly_trend.png").stat().st_size > 10000
          and (OUTPUTS / "seasonal_pattern.png").stat().st_size > 10000)
    diag = (HERE / "analysis" / "diagnostics.md").read_text()
    check("diagnostics.md reports both holdout MAPEs",
          "45.83%" in diag and "20.56%" in diag)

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
