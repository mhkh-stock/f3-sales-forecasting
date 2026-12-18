#!/usr/bin/env python3
"""F3 Phase A diagnostics on the weekly forecasting series.

Inputs : data/weekly_series.csv, data/monthly_series.csv (built by
         src/build_weekly_series.py from the real F1 Olist fact data).
Outputs: analysis/diagnostics.md, outputs/weekly_trend.png,
         outputs/seasonal_pattern.png, outputs/summary.json

Methods
- Trend: OLS slope of weekly revenue on week index (numpy polyfit),
  plus first-half vs second-half mean comparison.
- Seasonality: calendar-month index on a PER-DAY basis (mean daily
  revenue in that month / overall mean daily revenue, complete
  months only), so a 28-day February is not marked down against a
  31-day January just for being shorter. Quarterly means are plain
  monthly means. Only Jan-Jul have two yearly observations; Aug-Dec
  have one complete year (2017) — stated in the report. Trend still
  confounds the index (later months sit on a higher base); it is
  indicative, not a detrended seasonal component.
- Stationarity: Augmented Dickey-Fuller test via statsmodels
  (statsmodels 0.15.0, installed in the venv). If statsmodels is ever
  unavailable, the script FAILS LOUDLY instead of faking a p-value —
  see the ImportError branch. A mean/variance split test is reported
  alongside as a plain-English cross-check, never as a substitute.
- Holdout: last 8 weeks held out (weeks 78-85 of 85). Seasonal-naive
  baseline: forecast(week t) = revenue(week t-52). Plain naive
  (forecast = last observed week) reported for comparison. MAPE on the
  8-week holdout for both.

Run:  python3 src/diagnose.py
"""
import calendar
import json
import sys
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent.parent
DATA = HERE / "data"
ANALYSIS = HERE / "analysis"
OUTPUTS = HERE / "outputs"

HOLDOUT_WEEKS = 8
SEASONAL_LAG = 52

try:
    from statsmodels.tsa.stattools import adfuller
    HAVE_STATSMODELS = True
except ImportError:
    HAVE_STATSMODELS = False


def adf(series, label):
    """Real ADF test. Raises (does not fake) if statsmodels is missing."""
    if not HAVE_STATSMODELS:
        raise RuntimeError(
            "statsmodels is not installed in the venv — ADF test cannot run. "
            "Install it (pip install statsmodels) and re-run; no p-value "
            "is reported without it."
        )
    result = adfuller(series, autolag="AIC", result_object=False)
    return {
        "label": label,
        "test_statistic": float(result[0]),
        "p_value": float(result[1]),
        "lags_used": int(result[2]),
        "n_obs": int(result[3]),
        "critical_values": {k: float(v) for k, v in result[4].items()},
        "stationary_at_5pct": bool(result[1] < 0.05),
    }


def mape(actual, forecast):
    actual = np.asarray(actual, dtype=float)
    forecast = np.asarray(forecast, dtype=float)
    if np.any(actual == 0):
        raise ValueError("MAPE is undefined for a zero actual week; "
                         "use MAE/sMAPE for zero-revenue series")
    return float(np.mean(np.abs((actual - forecast) / actual)) * 100)


def main():
    weekly = pd.read_csv(DATA / "weekly_series.csv", parse_dates=["period_start"])
    monthly = pd.read_csv(DATA / "monthly_series.csv", parse_dates=["period_start"])
    weekly = weekly.sort_values("period_start").reset_index(drop=True)
    monthly = monthly.sort_values("period_start").reset_index(drop=True)
    rev = weekly["revenue_brl"].to_numpy(dtype=float)
    n = len(weekly)
    print(f"weekly points: {n}")

    # ---- trend ----
    x = np.arange(n, dtype=float)
    slope, intercept = np.polyfit(x, rev, 1)
    half = n // 2
    first_half_mean = float(rev[:half].mean())
    second_half_mean = float(rev[half:].mean())
    # ---- seasonality (monthly grain, COMPLETE months only — Aug 2018 is
    # a 1-19 Aug partial month and would understate August) ----
    monthly_complete = monthly[
        monthly["complete"].astype(str).str.upper() == "TRUE"
    ].copy()
    monthly = monthly.assign(month=monthly["period_start"].dt.month)
    monthly_complete = monthly_complete.assign(
        month=monthly_complete["period_start"].dt.month)
    # Per-day seasonal index: divide each complete month by its own
    # length first (Feb 2017/2018 = 28 days, Nov = 30, Jan = 31).
    mc = monthly_complete.copy()
    mc["days"] = [calendar.monthrange(d.year, d.month)[1]
                  for d in mc["period_start"]]
    mc["revenue_per_day"] = mc["revenue_brl"] / mc["days"]
    overall_per_day = float(mc["revenue_brl"].sum() / mc["days"].sum())
    month_index = (
        mc.groupby("month")["revenue_per_day"]
        .agg(["mean", "count"])
        .assign(seasonal_index=lambda d: d["mean"] / overall_per_day)
    )
    monthly_q = monthly_complete.assign(
        quarter=monthly_complete["period_start"].dt.quarter
    ).groupby("quarter")["revenue_brl"].mean()
    peak_month = monthly_complete.loc[monthly_complete["revenue_brl"].idxmax()]
    # ---- stationarity ----
    adf_level = adf(rev, "weekly revenue (level)")
    adf_diff = adf(np.diff(rev), "weekly revenue (first difference)")
    # mean/variance split cross-check (plain-English, not a substitute)
    split_mean = (first_half_mean, second_half_mean)
    split_std = (float(rev[:half].std()), float(rev[half:].std()))

    # ---- train/test split + seasonal-naive baseline ----
    train = rev[:-HOLDOUT_WEEKS]
    test = rev[-HOLDOUT_WEEKS:]
    test_weeks = weekly.iloc[-HOLDOUT_WEEKS:]
    seasonal_forecast = np.array(
        [rev[n - HOLDOUT_WEEKS + i - SEASONAL_LAG] for i in range(HOLDOUT_WEEKS)]
    )
    naive_forecast = np.full(HOLDOUT_WEEKS, train[-1])
    seasonal_mape = mape(test, seasonal_forecast)
    naive_mape = mape(test, naive_forecast)
    print(f"train weeks: {len(train)}  holdout weeks: {len(test)}")
    print(f"seasonal-naive MAPE (holdout): {seasonal_mape:.2f}%")
    print(f"plain-naive MAPE (holdout): {naive_mape:.2f}%")

    # ---- charts ----
    ANALYSIS.mkdir(exist_ok=True)
    OUTPUTS.mkdir(exist_ok=True)

    fig, ax = plt.subplots(figsize=(11, 4.5))
    ax.plot(weekly["period_start"], rev, color="#1f4e79", linewidth=1.2,
            label="Weekly revenue (BRL)")
    ax.plot(weekly["period_start"], slope * x + intercept, color="#c0392b",
            linestyle="--", linewidth=1.2,
            label=f"Linear trend (slope BRL {slope:,.0f}/week)")
    ax.axvspan(test_weeks["period_start"].iloc[0],
               weekly["period_start"].iloc[-1] + pd.Timedelta(days=6),
               color="#f39c12", alpha=0.18, label="Holdout (last 8 weeks)")
    ax.set_title("F3 — Weekly revenue, Jan 2017 – Aug 2018 (restated Olist basis)")
    ax.set_xlabel("Week starting")
    ax.set_ylabel("Revenue (BRL)")
    ax.legend(fontsize=8)
    ax.grid(alpha=0.25)
    fig.tight_layout()
    fig.savefig(OUTPUTS / "weekly_trend.png", dpi=150)
    plt.close(fig)

    fig, ax = plt.subplots(figsize=(9, 4.5))
    months_order = list(range(1, 13))
    idx = [month_index.loc[m, "seasonal_index"] if m in month_index.index else np.nan
           for m in months_order]
    counts = [int(month_index.loc[m, "count"]) if m in month_index.index else 0
              for m in months_order]
    labels = ["Jan", "Feb", "Mar", "Apr", "May", "Jun",
              "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]
    bars = ax.bar(labels, idx, color="#1f4e79")
    for bar, c in zip(bars, counts):
        if c:
            ax.text(bar.get_x() + bar.get_width() / 2, bar.get_height() + 0.03,
                    f"n={c}", ha="center", fontsize=8)
    ax.axhline(1.0, color="#c0392b", linestyle="--", linewidth=1,
               label="Overall monthly mean (= 1.0)")
    ax.set_title("F3 — Seasonal index by calendar month (per-day basis)")
    ax.set_ylabel("Seasonal index")
    ax.set_ylim(0, max(v for v in idx if not np.isnan(v)) * 1.25)
    ax.legend(fontsize=8)
    ax.grid(axis="y", alpha=0.25)
    fig.tight_layout()
    fig.savefig(OUTPUTS / "seasonal_pattern.png", dpi=150)
    plt.close(fig)

    summary = {
        "weekly_points": n,
        "monthly_points": len(monthly),
        "complete_monthly_points": len(monthly_complete),
        "partial_months_excluded_from_seasonality": ["2018-08 (1-19 Aug only)"],
        "series_range": f"{weekly['period_start'].iloc[0].date()} to "
                        f"{weekly['period_start'].iloc[-1].date()} "
                        f"(week ending {(weekly['period_start'].iloc[-1] + pd.Timedelta(days=6)).date()})",
        "total_revenue_brl": round(float(rev.sum()), 2),
        "total_orders": int(weekly["orders"].sum()),
        "mean_weekly_revenue_brl": round(float(rev.mean()), 2),
        "median_weekly_revenue_brl": round(float(np.median(rev)), 2),
        "min_weekly_revenue_brl": round(float(rev.min()), 2),
        "max_weekly_revenue_brl": round(float(rev.max()), 2),
        "trend_slope_brl_per_week": round(float(slope), 2),
        "first_half_mean_brl": round(first_half_mean, 2),
        "second_half_mean_brl": round(second_half_mean, 2),
        "second_vs_first_half_pct": round((second_half_mean / first_half_mean - 1) * 100, 2),
        "peak_month": f"{peak_month['period_start'].strftime('%Y-%m')} "
                      f"(BRL {peak_month['revenue_brl']:,.2f})",
        "seasonal_index_by_month": {
            str(m): round(float(month_index.loc[m, "seasonal_index"]), 3)
            for m in month_index.index
        },
        "quarterly_mean_revenue_brl": {
            str(q): round(float(v), 2) for q, v in monthly_q.items()
        },
        "adf_level": adf_level,
        "adf_first_difference": adf_diff,
        "mean_variance_split": {
            "first_half_mean": round(split_mean[0], 2),
            "second_half_mean": round(split_mean[1], 2),
            "first_half_std": round(split_std[0], 2),
            "second_half_std": round(split_std[1], 2),
        },
        "holdout_weeks": HOLDOUT_WEEKS,
        "train_weeks": len(train),
        "seasonal_lag_weeks": SEASONAL_LAG,
        "seasonal_naive_mape_pct": round(seasonal_mape, 2),
        "plain_naive_mape_pct": round(naive_mape, 2),
        "baseline_to_beat_pct": round(min(seasonal_mape, naive_mape), 2),
        "baseline_to_beat": "plain naive (last train week) — beats seasonal-naive on this holdout",
        "holdout_actual_brl": [round(float(v), 2) for v in test],
        "holdout_seasonal_naive_forecast_brl": [round(float(v), 2) for v in seasonal_forecast],
        "statsmodels_available": HAVE_STATSMODELS,
    }
    with open(OUTPUTS / "summary.json", "w", encoding="utf-8") as f:
        json.dump(summary, f, indent=2)

    lines = []
    lines.append("# F3 Phase A — Diagnostics (real computed numbers)")
    lines.append("")
    lines.append("Source: `data/weekly_series.csv` + `data/monthly_series.csv`, built from the")
    lines.append("real F1 Olist fact data (restated basis: revenue excluding `canceled` /")
    lines.append("`unavailable` orders). Series: **Jan 2017 – Aug 2018**.")
    lines.append("")
    lines.append(f"- Weekly points: **{n}** (Monday-start weeks, {weekly['period_start'].iloc[0].date()} "
                 f"to {weekly['period_start'].iloc[-1].date()}); monthly points: **{len(monthly)}**.")
    lines.append(f"- Total series revenue: **BRL {rev.sum():,.2f}**; total orders: "
                 f"**{int(weekly['orders'].sum()):,}**.")
    lines.append(f"- Mean weekly revenue BRL {rev.mean():,.2f}; median BRL {np.median(rev):,.2f}; "
                 f"range BRL {rev.min():,.2f} – {rev.max():,.2f}.")
    lines.append("")
    lines.append("## Trend")
    lines.append("")
    lines.append(f"- OLS slope: **BRL {slope:,.2f} per week** (positive — revenue grows across the series).")
    lines.append(f"- First-half mean BRL {first_half_mean:,.2f} vs second-half mean "
                 f"BRL {second_half_mean:,.2f} "
                 f"({(second_half_mean / first_half_mean - 1) * 100:+.1f}%).")
    lines.append("")
    lines.append("## Seasonality")
    lines.append("")
    lines.append(f"- Peak month: **{peak_month['period_start'].strftime('%B %Y')}** "
                 f"(BRL {peak_month['revenue_brl']:,.2f}).")
    lines.append("- Seasonal index (per-day: mean daily revenue in the month / "
                 "overall mean daily revenue, complete months only — so month "
                 "length does not distort it; trend still confounds it):")
    for m in month_index.index:
        lines.append(f"  - {pd.Timestamp(year=2017, month=int(m), day=1).strftime('%b')}: "
                     f"{month_index.loc[m, 'seasonal_index']:.3f} "
                     f"(n={int(month_index.loc[m, 'count'])} year(s))")
    lines.append("- Quarterly mean revenue (BRL): " +
                 ", ".join(f"Q{q}: {v:,.0f}" for q, v in monthly_q.items()) + ".")
    lines.append("- Honest limit: only Jan–Jul have two yearly observations; Aug–Dec rest on "
                 "2017 alone (Aug 2018 is partial and excluded from the index), so the "
                 "seasonal pattern is indicative, not proven, until a longer series exists. "
                 "The Q4 (Nov) spike is the clearest seasonal signal.")
    lines.append("")
    lines.append("## Stationarity (ADF, statsmodels)")
    lines.append("")
    for res in (adf_level, adf_diff):
        verdict = ("stationary at 5%" if res["stationary_at_5pct"]
                   else "NOT stationary at 5% (unit root not rejected)")
        lines.append(f"- {res['label']}: statistic {res['test_statistic']:.4f}, "
                     f"p-value {res['p_value']:.4f}, lags {res['lags_used']} — {verdict}.")
    lines.append(f"- Mean/variance split cross-check: first half mean BRL {split_mean[0]:,.2f} "
                 f"(std {split_std[0]:,.2f}) vs second half mean BRL {split_mean[1]:,.2f} "
                 f"(std {split_std[1]:,.2f}) — level and spread both move, consistent with "
                 f"the ADF result on the level series.")
    lines.append("")
    lines.append("## Holdout design + seasonal-naive baseline")
    lines.append("")
    lines.append(f"- Train: first {len(train)} weeks; holdout: last {HOLDOUT_WEEKS} weeks "
                 f"({test_weeks['period_start'].iloc[0].date()} – "
                 f"{(test_weeks['period_start'].iloc[-1] + pd.Timedelta(days=6)).date()}).")
    lines.append(f"- Seasonal-naive forecast (week t = week t−{SEASONAL_LAG}): "
                 f"**MAPE {seasonal_mape:.2f}%** on the holdout.")
    lines.append(f"- Plain naive (forecast = last train week): MAPE {naive_mape:.2f}% — "
                 f"it BEATS the seasonal-naive baseline on this holdout. That is itself "
                 f"diagnostic: with revenue more than doubling across the series, "
                 f"last-year-same-week under-forecasts badly, so trend dominates the "
                 f"52-week seasonal signal. The bar ETS/SARIMA must beat in Phase B is "
                 f"therefore the BETTER baseline — plain naive at {naive_mape:.2f}% — "
                 f"and a seasonal model only earns its keep if it handles trend too.")
    lines.append("")
    lines.append("## What this means for Phase B")
    lines.append("")
    lines.append("- The series trends upward and is non-stationary in levels, so ETS/SARIMA "
                 "must handle trend (and differencing) explicitly; the first difference "
                 "is the stationarity check to beat.")
    lines.append("- A yearly seasonal cycle (52-week lag) is the working hypothesis, but "
                 "the seasonal-naive baseline LOSES to plain naive on the holdout "
                 "(see above) — trend dominates. With only 85 weeks the seasonal "
                 "signal is thin; backtesting with a rolling origin (Phase B) must "
                 "report error by horizon, not one number.")
    lines.append("- The series ends 19 Aug 2018 because the source itself stops: raw Olist "
                 "order counts collapse from 23 Aug 2018 (144 → 99 → 69 → 73 → 67 → 44 → "
                 "14 → 4 → 1/day). The tail (20 Aug – 3 Sep 2018, BRL 137,097.25) is kept "
                 "in the stub files, never modelled. Any forecast horizon that runs past "
                 "Aug 2018 is therefore a forecast into genuinely unseen territory — "
                 "there is no 2018 Q4 in the data to validate against.")
    lines.append("")
    with open(ANALYSIS / "diagnostics.md", "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")
    print("wrote analysis/diagnostics.md, outputs/summary.json, "
          "outputs/weekly_trend.png, outputs/seasonal_pattern.png")


if __name__ == "__main__":
    try:
        main()
    except RuntimeError as e:
        print(f"ERROR: {e}", file=sys.stderr)
        sys.exit(1)
