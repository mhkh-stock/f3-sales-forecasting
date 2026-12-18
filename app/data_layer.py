#!/usr/bin/env python3
"""F3 Phase E app data layer — pure Python (stdlib only), no Streamlit.

Every value returned here is read verbatim from the existing verified
outputs/data files. Nothing is recomputed or invented: totals, MAPEs,
flags and intervals come from outputs/*.json; history comes from
data/*.csv. src/check_app.py asserts each displayed value equals its
source file value.
"""
import csv
import json
from pathlib import Path

APP_DIR = Path(__file__).resolve().parent
ROOT = APP_DIR.parent
DATA = ROOT / "data"
OUTPUTS = ROOT / "outputs"


def _json(name):
    return json.loads((OUTPUTS / name).read_text(encoding="utf-8"))


def load_summary():
    return _json("summary.json")


def load_forecast():
    return _json("forecast.json")


def load_stocking():
    return _json("stocking_memo.json")


def load_backtest():
    return _json("backtest.json")


def weekly_history():
    """85 modelled weeks from data/weekly_series.csv, values as stored."""
    with open(DATA / "weekly_series.csv", newline="", encoding="utf-8") as fh:
        return [
            {
                "week_start": r["period_start"],
                "period_label": r["period_label"],
                "revenue_brl": float(r["revenue_brl"]),
                "orders": int(r["orders"]),
            }
            for r in csv.DictReader(fh)
        ]


def split_history(kind, name):
    """Historical weekly series for one named split, straight from its CSV
    column. Returns [] for the other_* aggregates: they are not a single
    CSV column, and this layer does not recompute them."""
    fname = {"category": "category_weekly_series.csv",
             "region": "region_weekly_series.csv"}[kind]
    with open(DATA / fname, newline="", encoding="utf-8") as fh:
        reader = csv.DictReader(fh)
        if name not in (reader.fieldnames or []):
            return []
        return [{"week_start": r["period_start"], "revenue_brl": float(r[name])}
                for r in reader]


def overview_kpis():
    """Headline KPIs, each copied from summary/forecast/stocking JSON."""
    s, f, m = load_summary(), load_forecast(), load_stocking()
    sel = f["models"][f["selected_model"]]
    return {
        "selected_model": f["selected_model"],
        "horizon_weeks": f["horizon_weeks"],
        "forecast_first_week": m["forecast_window"]["first_week_start"],
        "forecast_last_week": m["forecast_window"]["last_week_start"],
        "forecast_total_13wk_brl": sel["total_13wk_brl"],
        "forecast_total_lower_90_brl": sel["total_lower_90_brl"],
        "forecast_total_upper_90_brl": sel["total_upper_90_brl"],
        "interval_level": f["interval_level"],
        "last_observed_week_brl": f["series"]["last_observed_weekly_revenue_brl"],
        "series_total_revenue_brl": s["total_revenue_brl"],
        "series_total_orders": s["total_orders"],
        "weekly_points": s["weekly_points"],
        "series_range": s["series_range"],
        "mean_weekly_revenue_brl": s["mean_weekly_revenue_brl"],
        "trend_slope_brl_per_week": s["trend_slope_brl_per_week"],
        "second_vs_first_half_pct": s["second_vs_first_half_pct"],
        "peak_month": s["peak_month"],
        "recent_8wk_run_rate_brl": m["overall_recent_8wk_run_rate_brl"],
        "recent_4wk_run_rate_brl": m["overall_recent_4wk_run_rate_brl"],
        "backtest_mape_pct": f["backtest_reference"]["selected_model_backtest_mape_pct"],
        "holdout_bar_mape_pct": f["backtest_reference"]["phase_a_bar_mape_pct"],
    }


def forecast_table(model=None):
    """13 forecast weeks (point + 90% interval) for one model, as stored."""
    f = load_forecast()
    model = model or f["selected_model"]
    return [dict(w) for w in f["models"][model]["weeks"]]


def model_comparison():
    """Three forecast models: 13-week totals from forecast.json, MAPEs
    from backtest.json (ranking) and its holdout block."""
    f, b = load_forecast(), load_backtest()
    ranking = {r["model"]: r["overall_mape_pct"] for r in b["backtest_ranking"]}
    rows = []
    for name in ("plain_naive", "holt", "sarima"):
        m = f["models"][name]
        rows.append({
            "model": name,
            "selected": name == f["selected_model"],
            "total_13wk_brl": m["total_13wk_brl"],
            "total_lower_90_brl": m["total_lower_90_brl"],
            "total_upper_90_brl": m["total_upper_90_brl"],
            "backtest_mape_pct": ranking.get(name),
            "holdout_mape_pct": b["holdout"]["models"][name]["mape_pct"],
            "selection_note": m["selection"],
        })
    return rows


def backtest_ranking():
    b = load_backtest()
    return {"n_origins": b["n_origins"], "max_horizon": b["max_horizon"],
            "selected_model": b["selected_model"],
            "ranking": [dict(r) for r in b["backtest_ranking"]],
            "ets_seasonal_failures": b["ets_seasonal_failures"]}


def chart_series(model=None):
    """History + forecast aligned for one chart. Values are copied;
    None only pads the series that does not cover that week."""
    rows = [{"week_start": h["week_start"], "history_brl": h["revenue_brl"],
             "forecast_brl": None, "lower_90_brl": None, "upper_90_brl": None}
            for h in weekly_history()]
    for w in forecast_table(model):
        rows.append({"week_start": w["week_start"], "history_brl": None,
                     "forecast_brl": w["point_brl"],
                     "lower_90_brl": w["lower_90_brl"],
                     "upper_90_brl": w["upper_90_brl"]})
    return rows


def stocking_flags(kind):
    """Category (12) or region (8) flag rows from stocking_memo.json."""
    m = load_stocking()
    key = {"category": "categories", "region": "regions"}[kind]
    return [dict(r) for r in m[key]]


def flag_counts():
    return load_stocking()["flag_counts"]


def flag_rule():
    return load_stocking()["flag_rule"]


def method_and_limits():
    """Method + honest limits, numbers/text taken from the source files."""
    f, b, m, s = load_forecast(), load_backtest(), load_stocking(), load_summary()
    sel = f["models"][f["selected_model"]]
    return {
        "selected_model": f["selected_model"],
        "selection_note": sel["selection"],
        "interval_method": sel["interval_method"],
        "interval_level": f["interval_level"],
        "backtest_mape_pct": f["backtest_reference"]["selected_model_backtest_mape_pct"],
        "holt_holdout_mape_pct": f["backtest_reference"]["holt_holdout_mape_pct"],
        "sarima_holdout_mape_pct": f["backtest_reference"]["sarima_holdout_mape_pct"],
        "phase_a_bar_mape_pct": f["backtest_reference"]["phase_a_bar_mape_pct"],
        "seasonal_naive_holdout_mape_pct": s["seasonal_naive_mape_pct"],
        "ets_seasonal_failures": b["ets_seasonal_failures"],
        "ets_seasonal_error": b["holdout"]["models"]["ets_seasonal"]["error"],
        "sarima_phase_b_caveat": m["sarima_phase_b_caveat"],
        "stub_tail_not_modelled": f["stub_tail_not_modelled"],
        "weekly_points": s["weekly_points"],
        "series_range": s["series_range"],
        "interval_width_week1_brl": m["interval_width_week1_brl"],
        "interval_width_week13_brl": m["interval_width_week13_brl"],
    }


def format_brl(value):
    return f"BRL {value:,.2f}"
