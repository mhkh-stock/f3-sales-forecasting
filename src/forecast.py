#!/usr/bin/env python3
"""F3 Phase C (block 1) — 13-week forecast with prediction intervals.

Inputs : data/weekly_series.csv (85 Monday-start weeks, 2017-01-02 ->
         2018-08-13, built by src/build_weekly_series.py from the real
         F1 Olist fact data, restated basis BRL 13,494,400.74).
         Category / region weekly splits are built here from the same
         F1 database (read-only) on the same restated basis and window,
         and saved as data/category_weekly_series.csv and
         data/region_weekly_series.csv.
Outputs: outputs/forecast.json, outputs/forecast_chart.png,
         outputs/forecast_by_category.png,
         data/category_weekly_series.csv, data/region_weekly_series.csv

Method
- Horizon: 13 weeks, Monday-start, 2018-08-20 -> 2018-11-12 — the week
  AFTER the series ends (last modelled week starts 2018-08-13). The
  stub tail (20 Aug - 3 Sep 2018, BRL 137,097.25) is NEVER modelled
  and is never used as a forecast input (PLAN.md limit 1).
- Models (all fit on the full 85-week series):
  * plain_naive — the SELECTED model (backtest overall MAPE 21.92%,
    the winner on the 17-origin rolling backtest). Forecast = last
    observed week (BRL 244,675.59) flat for all 13 weeks.
  * holt — comparison (holdout MAPE 18.19%, beats the 20.56% bar).
  * sarima — comparison (holdout MAPE 16.95%, beats the bar).
    Same 6-entry grid as src/backtest.py, best entry by in-sample AIC
    on the full series; the chosen order + AIC are recorded in the JSON.
- Prediction intervals (stated plainly, same method for all three
  models so the widths are comparable): 90% residual-based intervals.
  sigma = standard deviation of the model's in-sample one-step-ahead
  residuals (for plain naive the one-step errors are the first
  differences of the series). Half-width at horizon h =
  1.645 * sigma * sqrt(h), so the interval WIDENS with the square root
  of the horizon — uncertainty grows the further out we look, exactly
  as the backtest showed (MAPE roughly doubles from h1 to h8).
  Lower bounds are clipped at zero (revenue cannot be negative) and
  the clip is counted. No model ships a point forecast without its
  interval.
- Total (13-week) interval: NOT the sum of the weekly bounds. Summing
  weekly 90% bounds assumes every week lands at its bound together
  and is not a 90% interval for the total (my 18 Dec 2026 review
  caught exactly that in the first published version). Under the
  same cumulative-shock assumption behind sqrt(h) — a shock in week
  i persists in every later week, so it enters the 13-week total
  with weight (14 - i) — the total's half-width is
  1.645 * sigma * sqrt(sum of weights^2) = 1.645 * sigma * sqrt(819).
  The sum of weekly bounds is kept in the JSON as a labelled
  diagnostic only. Split total intervals use the same formula, so
  split intervals do not add up to the total interval (only the
  point totals do) — that is expected: split shocks partly cancel.
- Splits (plain naive only — the selected model; Holt/SARIMA are
  total-level comparisons): a split is forecast at weekly grain only
  if it passes BOTH gates — mean weekly revenue >= BRL 5,000 AND at
  most 5 zero-revenue weeks out of 85. Splits that pass: 11 product
  categories + 7 states. Everything else is aggregated into one
  "other" series per split dimension and forecast the same way, so
  the splits sum to the total forecast exactly (plain naive is
  additive: the sum of the last values equals the last total value).
  Thin splits are never forecast individually and never silently
  fudged — the excluded categories/states are listed in the JSON and
  in analysis/forecast.md with their totals.

Run:  python3 src/forecast.py
"""
import json
import sqlite3
import warnings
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

HORIZON = 13
Z90 = 1.6448536269514722  # 90% two-sided normal quantile
MEAN_WEEKLY_MIN_BRL = 5000.0
MAX_ZERO_WEEKS = 5
F1_DB = HERE.parent / "f1-ecommerce-revenue-cohort-churn" / "powerbi" / "f1_powerbi.db"
SERIES_START = "2017-01-02"
SERIES_END_EXCLUSIVE = "2018-08-20"  # last modelled week starts 2018-08-13

try:
    from statsmodels.tsa.holtwinters import ExponentialSmoothing
    from statsmodels.tsa.statespace.sarimax import SARIMAX
    HAVE_STATSMODELS = True
except ImportError:
    HAVE_STATSMODELS = False

SARIMA_GRID = [
    ((1, 1, 1), (0, 1, 1, 52)),
    ((1, 1, 0), (0, 1, 1, 52)),
    ((0, 1, 1), (0, 1, 1, 52)),
    ((1, 1, 1), (1, 1, 0, 52)),
    ((2, 1, 0), (0, 1, 1, 52)),
    ((0, 1, 1), (1, 1, 0, 52)),
]


def build_split_series():
    """Weekly revenue by category and by customer state, restated basis.

    Same window and basis as the model series; verified against the
    series total (must sum to BRL 13,312,577.43). Returns
    (category_df, region_df) indexed by Monday-start week.
    """
    if not F1_DB.exists():
        # Fresh-clone route: the F1 database is not part of this repo,
        # so rebuild the splits from the committed split CSVs (the
        # same numbers, verified against the series total by caller).
        print("F1 DB not found — using committed split CSVs")
        out = []
        for fname in ("category_weekly_series.csv",
                      "region_weekly_series.csv"):
            df = pd.read_csv(DATA / fname, parse_dates=["period_start"])
            df = df.set_index("period_start")
            df.columns = ["uncategorised" if str(c).startswith("Unnamed")
                          or c == "" else c for c in df.columns]
            out.append(df.fillna(0.0))
        return out[0], out[1]
    con = sqlite3.connect(f"file:{F1_DB}?mode=ro", uri=True)
    weeks = pd.date_range(SERIES_START, periods=85, freq="W-MON")

    def _weekly(join_sql, group_col):
        q = f"""
        SELECT {group_col} AS g, d.date_id AS dt, SUM(f.price) AS rev
        FROM fact_order_items f
        JOIN dim_date d ON d.date_id = f.date_id
        {join_sql}
        WHERE f.order_status NOT IN ('canceled','unavailable')
          AND d.date_id >= '{SERIES_START}'
          AND d.date_id < '{SERIES_END_EXCLUSIVE}'
        GROUP BY {group_col}, d.date_id
        """
        df = pd.read_sql(q, con)
        df["dt"] = pd.to_datetime(df["dt"])
        df["wk"] = df["dt"] - pd.to_timedelta(df["dt"].dt.weekday, unit="D")
        agg = df.groupby(["g", "wk"])["rev"].sum().reset_index()
        piv = agg.pivot(index="wk", columns="g", values="rev")
        piv = piv.reindex(weeks).fillna(0.0)
        piv.index.name = "period_start"
        # Orders with no category name arrive as an empty/NaN column;
        # name it honestly instead of shipping a blank CSV header.
        piv.columns = ["uncategorised" if (c is None or str(c) in ("", "nan"))
                       else c for c in piv.columns]
        return piv.round(2)

    cat = _weekly("JOIN dim_product p ON p.product_id = f.product_id",
                  "p.product_category_name")
    reg = _weekly("JOIN dim_customer c ON c.customer_id = f.customer_id",
                  "c.customer_state")
    con.close()
    return cat, reg


def passing_splits(piv):
    """Splits meeting the weekly-grain gates; the rest go to 'other'."""
    passed, excluded = [], []
    for col in piv.columns:
        s = piv[col]
        mean_wk = float(s.mean())
        zero_wks = int((s == 0).sum())
        if mean_wk >= MEAN_WEEKLY_MIN_BRL and zero_wks <= MAX_ZERO_WEEKS:
            passed.append(col)
        else:
            excluded.append({"name": str(col),
                             "mean_weekly_brl": round(mean_wk, 2),
                             "zero_weeks": zero_wks,
                             "total_brl": round(float(s.sum()), 2),
                             "reason": ("mean weekly revenue below BRL 5,000"
                                        if mean_wk < MEAN_WEEKLY_MIN_BRL
                                        else "more than 5 zero-revenue weeks")})
    return passed, excluded


def residual_sigma_naive(rev):
    """One-step naive errors are the first differences of the series."""
    return float(np.std(np.diff(rev), ddof=1))


def residual_sigma_fit(fit):
    resid = np.asarray(fit.resid, dtype=float)
    resid = resid[np.isfinite(resid)]
    return float(np.std(resid, ddof=1))


def make_intervals(point, sigma, horizon):
    """90% residual-based intervals, widening as sqrt(horizon).

    Point forecasts are clipped at zero first (revenue cannot be
    negative — a declining Holt/SARIMA variant must not ship a
    negative week), then lower bounds are clipped at zero. Both
    clips are counted by the caller via the returned count of
    clipped lower bounds; point clips are visible as point == 0.
    """
    if sigma < 0 or not np.isfinite(sigma):
        raise ValueError(f"residual sigma must be finite and >= 0, got {sigma}")
    out = []
    n_clipped = 0
    for h in range(1, horizon + 1):
        pt = max(float(point[h - 1]), 0.0)
        half = Z90 * sigma * np.sqrt(h)
        lo = pt - half
        hi = pt + half
        if lo < 0:
            lo = 0.0
            n_clipped += 1
        out.append((round(pt, 2), round(lo, 2), round(hi, 2)))
    return out, n_clipped


def total_interval(total, sigma, horizon=HORIZON):
    """90% interval for the horizon TOTAL, cumulative-shock form.

    Weekly half-widths grow as sqrt(h), i.e. forecast error variance
    grows linearly because shocks accumulate. A shock in week i then
    stays in every later week's level, so in the horizon total it
    carries weight (horizon + 1 - i). Total error variance is
    sigma^2 * sum(weights^2); for 13 weeks sum(weights^2) = 819.
    This is deliberately NOT sum(weekly lower) .. sum(weekly upper).
    """
    if sigma < 0 or not np.isfinite(sigma):
        raise ValueError(f"residual sigma must be finite and >= 0, got {sigma}")
    weights_sq = sum(k * k for k in range(1, horizon + 1))
    half = Z90 * sigma * np.sqrt(weights_sq)
    return round(max(total - half, 0.0), 2), round(total + half, 2)


def main():
    if not HAVE_STATSMODELS:
        raise RuntimeError(
            "statsmodels is not installed in the venv — Phase C cannot run.")
    weekly = pd.read_csv(DATA / "weekly_series.csv",
                         parse_dates=["period_start"])
    weekly = weekly.sort_values("period_start").reset_index(drop=True)
    rev = weekly["revenue_brl"].to_numpy(dtype=float)
    n = len(rev)
    assert n == 85, f"expected 85 weekly points, got {n}"
    last_week_start = weekly["period_start"].iloc[-1]
    assert str(last_week_start.date()) == "2018-08-13", last_week_start
    series_total = float(rev.sum())
    assert abs(series_total - 13312577.43) < 0.01, series_total
    print(f"series: {n} weeks, last week starts {last_week_start.date()}, "
          f"last value BRL {rev[-1]:,.2f}")

    forecast_weeks = pd.date_range("2018-08-20", periods=HORIZON,
                                   freq="W-MON")
    week_labels = [d.strftime("%Y-%m-%d") for d in forecast_weeks]

    # ---- models on the full series ----
    # plain naive (selected)
    naive_fc = np.full(HORIZON, rev[-1])
    naive_sigma = residual_sigma_naive(rev)
    naive_iv, naive_clipped = make_intervals(naive_fc, naive_sigma, HORIZON)

    # Holt (ETS additive trend, no seasonality)
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        holt_fit = ExponentialSmoothing(rev, trend="add",
                                        seasonal=None).fit(optimized=True)
    holt_fc = np.asarray(holt_fit.forecast(HORIZON), dtype=float)
    holt_sigma = residual_sigma_fit(holt_fit)
    holt_iv, holt_clipped = make_intervals(holt_fc, holt_sigma, HORIZON)

    # SARIMA — best-by-AIC grid entry on the full series.
    # IMPORTANT (found while building Phase C, verified live): statsmodels'
    # default loglikelihood_burn equals k_states, and for a seasonal
    # period of 52 on 85 points k_states = 106 > nobs = 85, so the
    # default burn swallows ALL observations — the log-likelihood is
    # identically 0.0, the optimiser stops after 0 iterations at the
    # starting params, and "AIC" is just 2 x n_params (6.00 / 8.00).
    # That is exactly what Phase B recorded (holdout AIC 6.00): its
    # SARIMA forecasts are real forecasts from the start-params model,
    # so the backtest MAPEs stand, but its "best-by-AIC" grid pick was
    # a parameter-count tie-break, not a fit comparison. Phase C fits
    # SARIMA with loglikelihood_burn=0 so the likelihood is genuinely
    # evaluated (verified: llf -1016.19, AIC 2040.37 for the picked
    # (1, 1, 1)x(0, 1, 1, 52) entry; the (1, 1, 0)x(0, 1, 1, 52)
    # entry is llf -1022.78, AIC 2051.57) and the grid pick is a real
    # AIC comparison.
    best = None
    grid_failures = []
    grid_aics = {}
    for order, sorder in SARIMA_GRID:
        try:
            with warnings.catch_warnings():
                warnings.simplefilter("ignore")
                fit = SARIMAX(rev, order=order, seasonal_order=sorder,
                              enforce_stationarity=False,
                              enforce_invertibility=False,
                              loglikelihood_burn=0).fit(
                                  disp=False, maxiter=200)
        except Exception as exc:  # noqa: BLE001 — recorded, never hidden
            grid_failures.append(f"{order}x{sorder}: {exc}")
            continue
        grid_aics[f"{order}x{sorder}"] = round(float(fit.aic), 2)
        if best is None or fit.aic < best[0]:
            best = (float(fit.aic), order, sorder, fit)
    if best is None:
        raise RuntimeError("no SARIMA grid entry converged on the full series")
    sarima_fit = best[3]
    sarima_fc = np.asarray(sarima_fit.forecast(HORIZON), dtype=float)
    sarima_sigma = residual_sigma_fit(sarima_fit)
    sarima_iv, sarima_clipped = make_intervals(sarima_fc, sarima_sigma,
                                               HORIZON)
    print(f"SARIMA full-series pick: order {best[1]} seasonal {best[2]} "
          f"AIC {best[0]:.2f}")

    def model_block(name, fc_iv, sigma, clipped, extra=None):
        weeks_out = []
        for i, (pt, lo, hi) in enumerate(fc_iv):
            weeks_out.append({
                "week_start": week_labels[i],
                "horizon": i + 1,
                "point_brl": pt, "lower_90_brl": lo, "upper_90_brl": hi,
                "interval_width_brl": round(hi - lo, 2),
            })
        total = round(sum(w["point_brl"] for w in weeks_out), 2)
        tot_lo, tot_hi = total_interval(total, sigma)
        block = {
            "model": name,
            "weeks": weeks_out,
            "total_13wk_brl": total,
            "total_lower_90_brl": tot_lo,
            "total_upper_90_brl": tot_hi,
            "sum_of_weekly_bounds_brl": [
                round(sum(w["lower_90_brl"] for w in weeks_out), 2),
                round(sum(w["upper_90_brl"] for w in weeks_out), 2)],
            "interval_method": ("90% residual-based: weekly half-width = "
                                "1.645 * sigma * sqrt(horizon), sigma = std "
                                "of the model's in-sample one-step-ahead "
                                "residuals (plain naive: std of first "
                                "differences); lower bounds clipped at 0. "
                                "Total interval half-width = 1.645 * sigma "
                                "* sqrt(819) (cumulative-shock weights "
                                "13..1), NOT the sum of weekly bounds"),
            "residual_sigma_brl": round(sigma, 2),
            "lower_bounds_clipped_to_zero": clipped,
        }
        if extra:
            block.update(extra)
        return block

    models = {
        "plain_naive": model_block(
            "plain_naive", naive_iv, naive_sigma, naive_clipped,
            {"selection": "SELECTED on the 17-origin rolling backtest "
                          "(overall MAPE 21.92%); reported forecast"}),
        "holt": model_block(
            "holt", holt_iv, holt_sigma, holt_clipped,
            {"selection": "comparison — holdout MAPE 18.19% (beats the "
                          "20.56% bar)"}),
        "sarima": model_block(
            "sarima", sarima_iv, sarima_sigma, sarima_clipped,
            {"selection": "comparison — holdout MAPE 16.95% (beats the "
                          "20.56% bar). NOTE: Phase B's SARIMA was fit "
                          "with the default loglikelihood_burn, which "
                          "zeroes the likelihood on this series (see "
                          "src/forecast.py); its MAPEs are real forecasts "
                          "but its grid pick was a parameter-count "
                          "tie-break. This Phase C SARIMA is refit with "
                          "loglikelihood_burn=0, so its AIC comparison "
                          "is real.",
             "order": str(best[1]), "seasonal_order": str(best[2]),
             "aic": round(best[0], 2),
             "grid_aics": grid_aics,
             "grid_failures": grid_failures}),
    }
    for name, blk in models.items():
        print(f"{name}: 13wk total BRL {blk['total_13wk_brl']:,.2f} "
              f"(90% interval BRL {blk['total_lower_90_brl']:,.2f} - "
              f"{blk['total_upper_90_brl']:,.2f}); week-1 width "
              f"BRL {blk['weeks'][0]['interval_width_brl']:,.2f}, week-13 "
              f"width BRL {blk['weeks'][12]['interval_width_brl']:,.2f}")

    # ---- category / region splits (plain naive only) ----
    cat, reg = build_split_series()
    for label, piv in [("category", cat), ("region", reg)]:
        total = float(piv.values.sum())
        assert abs(total - series_total) < 0.01, (label, total)
    cat.to_csv(DATA / "category_weekly_series.csv")
    reg.to_csv(DATA / "region_weekly_series.csv")

    def split_forecast(piv, dim_name, other_name):
        passed, excluded = passing_splits(piv)
        splits = {}
        for col in passed:
            s = piv[col].to_numpy(dtype=float)
            fc = np.full(HORIZON, s[-1])
            sigma = residual_sigma_naive(s)
            iv, clipped = make_intervals(fc, sigma, HORIZON)
            splits[str(col)] = {
                "weeks": [{"week_start": week_labels[i],
                           "point_brl": iv[i][0],
                           "lower_90_brl": iv[i][1],
                           "upper_90_brl": iv[i][2]} for i in range(HORIZON)],
                "total_13wk_brl": round(sum(v[0] for v in iv), 2),
                "total_lower_90_brl": total_interval(
                    round(sum(v[0] for v in iv), 2), sigma)[0],
                "total_upper_90_brl": total_interval(
                    round(sum(v[0] for v in iv), 2), sigma)[1],
                "sum_of_weekly_bounds_brl": [
                    round(sum(v[1] for v in iv), 2),
                    round(sum(v[2] for v in iv), 2)],
                "mean_weekly_brl": round(float(s.mean()), 2),
                "zero_weeks": int((s == 0).sum()),
                "lower_bounds_clipped_to_zero": clipped,
            }
        # "other" = everything that did not pass, as one series
        other_cols = [c for c in piv.columns if c not in passed]
        other_s = piv[other_cols].sum(axis=1).to_numpy(dtype=float)
        fc = np.full(HORIZON, other_s[-1])
        sigma = residual_sigma_naive(other_s)
        iv, clipped = make_intervals(fc, sigma, HORIZON)
        splits[other_name] = {
            "weeks": [{"week_start": week_labels[i],
                       "point_brl": iv[i][0],
                       "lower_90_brl": iv[i][1],
                       "upper_90_brl": iv[i][2]} for i in range(HORIZON)],
            "total_13wk_brl": round(sum(v[0] for v in iv), 2),
            "total_lower_90_brl": total_interval(
                round(sum(v[0] for v in iv), 2), sigma)[0],
            "total_upper_90_brl": total_interval(
                round(sum(v[0] for v in iv), 2), sigma)[1],
            "sum_of_weekly_bounds_brl": [
                round(sum(v[1] for v in iv), 2),
                round(sum(v[2] for v in iv), 2)],
            "mean_weekly_brl": round(float(other_s.mean()), 2),
            "zero_weeks": int((other_s == 0).sum()),
            "lower_bounds_clipped_to_zero": clipped,
            "note": (f"aggregate of the {len(other_cols)} {dim_name} splits "
                     f"below the weekly-grain threshold"),
        }
        return {
            "model": "plain_naive",
            "gates": {"mean_weekly_revenue_min_brl": MEAN_WEEKLY_MIN_BRL,
                      "max_zero_weeks": MAX_ZERO_WEEKS},
            "splits_passing": sorted(passed, key=str),
            "splits_excluded": excluded,
            "splits": splits,
        }

    cat_fc = split_forecast(cat, "category", "other_categories")
    reg_fc = split_forecast(reg, "region (customer state)", "other_states")
    print(f"category splits passing: {len(cat_fc['splits_passing'])} "
          f"(+ other_categories); excluded: {len(cat_fc['splits_excluded'])}")
    print(f"region splits passing: {len(reg_fc['splits_passing'])} "
          f"(+ other_states); excluded: {len(reg_fc['splits_excluded'])}")

    forecast = {
        "series": {"weekly_points": n,
                   "series_start": "2017-01-02",
                   "series_end_week_start": "2018-08-13",
                   "series_end_week_end": "2018-08-19",
                   "last_observed_weekly_revenue_brl": round(float(rev[-1]), 2),
                   "series_total_revenue_brl": round(series_total, 2),
                   "restated_basis_total_brl": 13494400.74},
        "forecast_weeks": week_labels,
        "horizon_weeks": HORIZON,
        "selected_model": "plain_naive",
        "interval_level": 0.90,
        "stub_tail_not_modelled": ("20 Aug - 3 Sep 2018 (BRL 137,097.25) "
                                   "lives in the stub files only"),
        "models": models,
        "by_category": cat_fc,
        "by_region": reg_fc,
        "backtest_reference": {
            "selected_model_backtest_mape_pct": 21.92,
            "holt_holdout_mape_pct": 18.19,
            "sarima_holdout_mape_pct": 16.95,
            "phase_a_bar_mape_pct": 20.56,
            "sarima_phase_b_caveat": ("Phase B SARIMA grid pick was a "
                "parameter-count tie-break, not an AIC comparison: "
                "statsmodels' default loglikelihood_burn (106 states) "
                "exceeds the 85 observations, so its likelihood was "
                "identically 0. Phase C refits SARIMA with "
                "loglikelihood_burn=0; see src/forecast.py."),
        },
    }
    (OUTPUTS / "forecast.json").write_text(json.dumps(forecast, indent=2))
    print("wrote outputs/forecast.json")

    # ---- chart 1: history + forecast with shaded intervals ----
    hist_x = weekly["period_start"]
    fig, ax = plt.subplots(figsize=(11, 5.5))
    ax.plot(hist_x, rev, color="#1f77b4", linewidth=1.2,
            label="actual weekly revenue (85 weeks)")
    fc_x = forecast_weeks
    for name, color in [("plain_naive", "#d62728"),
                        ("holt", "#2ca02c"),
                        ("sarima", "#9467bd")]:
        blk = models[name]
        pts = [w["point_brl"] for w in blk["weeks"]]
        lo = [w["lower_90_brl"] for w in blk["weeks"]]
        hi = [w["upper_90_brl"] for w in blk["weeks"]]
        ax.fill_between(fc_x, lo, hi, color=color, alpha=0.13)
        ax.plot(fc_x, pts, marker="o", markersize=3, color=color,
                label=f"{name} (13wk BRL {blk['total_13wk_brl']:,.0f})")
    ax.axvline(pd.Timestamp("2018-08-20"), color="grey", linestyle="--",
               linewidth=0.9, label="forecast starts 20 Aug 2018")
    ax.set_xlabel("Week starting")
    ax.set_ylabel("Revenue (BRL)")
    ax.set_title("F3 — 13-week forecast (20 Aug – 12 Nov 2018) with 90% "
                 "prediction intervals\nplain naive = reported forecast; "
                 "Holt + SARIMA = comparisons")
    ax.legend(fontsize=8, loc="upper left")
    ax.grid(alpha=0.3)
    fig.tight_layout()
    fig.savefig(OUTPUTS / "forecast_chart.png", dpi=150)
    plt.close(fig)

    # ---- chart 2: category splits (plain naive 13-week totals) ----
    cat_totals = {k: v["total_13wk_brl"]
                  for k, v in cat_fc["splits"].items()}
    order = sorted(cat_totals, key=cat_totals.get, reverse=True)
    fig, ax = plt.subplots(figsize=(11, 5.5))
    vals = [cat_totals[k] for k in order]
    ax.bar(order, vals, color="#1f77b4")
    ax.set_ylabel("13-week forecast revenue (BRL)")
    ax.set_title("F3 — 13-week forecast by product category "
                 "(plain naive; 'other_categories' = 63 thin categories)")
    ax.tick_params(axis="x", rotation=35, labelsize=8)
    for i, v in enumerate(vals):
        ax.text(i, v, f"{v:,.0f}", ha="center", va="bottom", fontsize=7)
    ax.grid(axis="y", alpha=0.3)
    fig.tight_layout()
    fig.savefig(OUTPUTS / "forecast_by_category.png", dpi=150)
    plt.close(fig)
    print("wrote outputs/forecast_chart.png, outputs/forecast_by_category.png")


if __name__ == "__main__":
    main()
