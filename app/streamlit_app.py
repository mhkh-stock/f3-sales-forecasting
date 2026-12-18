#!/usr/bin/env python3
"""Flagship 3 — Sales Forecasting & Demand Planning (Streamlit app, Phase E).

Reads ONLY the existing verified outputs/data files through
app/data_layer.py (pure Python, unit-checked by src/check_app.py).
No number is recomputed or invented in this file.

Run (from the project root):
    pip install -r requirements.txt
    streamlit run app/streamlit_app.py

Import-guarded: if Streamlit is not installed, running this file as a
plain script prints the install/run instructions instead of crashing,
and importing it (as src/check_app.py does) never starts a server.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import data_layer as dl  # noqa: E402

try:
    import streamlit as st
except ModuleNotFoundError:  # honest fallback, e.g. the build venv
    st = None


def _overview():
    k = dl.overview_kpis()
    st.header("Overview")
    st.caption(
        f"Real Olist history, {k['weekly_points']} modelled weeks "
        f"({k['series_range']}). Reported model: {k['selected_model']} "
        f"(selected on the rolling-origin backtest, never on the holdout)."
    )
    c1, c2, c3 = st.columns(3)
    c1.metric(f"{k['horizon_weeks']}-week forecast "
              f"({k['forecast_first_week']} to {k['forecast_last_week']})",
              dl.format_brl(k["forecast_total_13wk_brl"]))
    # Rounded to whole BRL so the metric does not truncate in its column
    # (live-run fix, 12 Dec 2026); exact values are in the table below.
    c2.metric("90% interval total (BRL)",
              f"{k['forecast_total_lower_90_brl']:,.0f} – "
              f"{k['forecast_total_upper_90_brl']:,.0f}")
    c3.metric("Last observed week", dl.format_brl(k["last_observed_week_brl"]))
    c1, c2, c3 = st.columns(3)
    c1.metric("Series revenue", dl.format_brl(k["series_total_revenue_brl"]),
              f"{k['series_total_orders']:,} orders")
    c2.metric("Mean weekly revenue", dl.format_brl(k["mean_weekly_revenue_brl"]))
    c3.metric("Trend slope", f"{dl.format_brl(k['trend_slope_brl_per_week'])}/week",
              f"2nd half vs 1st half {k['second_vs_first_half_pct']:+.2f}%")
    st.write(f"Peak month: {k['peak_month']}. Recent run-rates: "
             f"8-week {dl.format_brl(k['recent_8wk_run_rate_brl'])}/week, "
             f"4-week {dl.format_brl(k['recent_4wk_run_rate_brl'])}/week. "
             f"Backtest MAPE (selected model): {k['backtest_mape_pct']:.2f}%; "
             f"holdout bar: {k['holdout_bar_mape_pct']:.2f}%.")
    st.subheader("Model comparison (13-week totals)")
    st.dataframe(dl.model_comparison(), use_container_width=True)


def _forecast():
    st.header("History + 13-week forecast")
    model = st.selectbox("Model", ["plain_naive", "holt", "sarima"],
                         help="plain_naive is the reported forecast; "
                              "Holt and SARIMA are comparisons.")
    rows = dl.chart_series(model)
    # Native Streamlit line chart: history, point forecast, 90% bounds.
    st.line_chart(rows, x="week_start",
                  y=["history_brl", "forecast_brl", "lower_90_brl", "upper_90_brl"])
    st.caption("Intervals widen with horizon by construction "
               "(see Method & honest limits). Lower bounds are clipped at 0 "
               "in the source file.")
    st.dataframe(dl.forecast_table(model), use_container_width=True)


def _splits():
    st.header("Category & region splits")
    kind = st.radio("Split by", ["category", "region"], horizontal=True)
    rows = dl.stocking_flags(kind)
    st.dataframe(
        [{key: r[key] for key in
          ("name", "total_13wk_brl", "total_lower_90_brl", "total_upper_90_brl",
           "share_of_total_pct", "forecast_weekly_brl", "flag")}
         for r in rows],
        use_container_width=True)
    name = st.selectbox("Historical weekly series for one named split",
                        [r["name"] for r in rows])
    history = dl.split_history(kind, name)
    if history:
        st.line_chart(history, x="week_start", y="revenue_brl")
    else:
        st.info(f"{name} is an aggregate of thin splits, not a single series "
                "in the data files, so no historical line is drawn for it. "
                "Its forecast total above comes from the source JSON.")


def _stocking():
    st.header("Stocking flags")
    rule = dl.flag_rule()
    counts = dl.flag_counts()
    st.write(
        f"Rule (from outputs/stocking_memo.json): forecast weekly rate vs "
        f"last-{rule['run_rate_window_weeks']}-week run-rate — STOCK UP at "
        f"ratio >= {rule['stock_up_ratio_min']}, HOLD at ratio "
        f"<= {rule['hold_ratio_max']}, else WATCH; other_* aggregates are "
        f"always WATCH. Categories: {counts['categories']}. "
        f"Regions: {counts['regions']}.")
    kind = st.radio("Flags for", ["category", "region"], horizontal=True,
                    key="stocking_kind")
    st.dataframe(dl.stocking_flags(kind), use_container_width=True)


def _method():
    st.header("Method & honest limits")
    m = dl.method_and_limits()
    st.write(f"**Selected model:** {m['selected_model']} — {m['selection_note']}")
    st.write(f"**Accuracy:** backtest MAPE {m['backtest_mape_pct']:.2f}% "
             f"(17 origins); holdout bar {m['phase_a_bar_mape_pct']:.2f}%; "
             f"Holt holdout {m['holt_holdout_mape_pct']:.2f}%, SARIMA holdout "
             f"{m['sarima_holdout_mape_pct']:.2f}%, seasonal-naive holdout "
             f"{m['seasonal_naive_holdout_mape_pct']:.2f}%. Selection stayed on "
             "the backtest even though Holt/SARIMA beat the bar on the single "
             "holdout stretch.")
    st.write(f"**Intervals:** {m['interval_method']} Width grows from "
             f"{dl.format_brl(m['interval_width_week1_brl'])} in week 1 to "
             f"{dl.format_brl(m['interval_width_week13_brl'])} in week 13.")
    st.write(f"**ETS with seasonality failed** on "
             f"{m['ets_seasonal_failures']} of 17 backtest origins "
             f"({m['ets_seasonal_error']}) — {m['weekly_points']} weekly points "
             "give only about 1.6 seasonal cycles, so it never entered "
             "model selection. The failure is shown, not hidden.")
    st.write(f"**SARIMA caveat:** {m['sarima_phase_b_caveat']}")
    st.write("**No 2018 Q4 in the data:** the source stops in August 2018 "
             "(extract truncation, not a demand collapse), so the forecast "
             "runs into genuinely unseen territory and cannot be validated "
             "against a real November 2018. "
             f"Not modelled: {m['stub_tail_not_modelled']}.")
    st.write("**Basis:** revenue = SUM(price) excluding cancelled/unavailable "
             "orders; freight is delivery cost, kept separate. Every number "
             "on every page is read from outputs/*.json or data/*.csv by "
             "app/data_layer.py and asserted equal to its source by "
             "src/check_app.py.")


def main():
    if st is None:
        print("Streamlit is not installed in this Python environment.")
        print("Install and run from the project root:")
        print("    pip install -r requirements.txt")
        print("    streamlit run app/streamlit_app.py")
        return 1
    st.set_page_config(page_title="F3 — Sales Forecasting", layout="wide")
    st.title("Sales Forecasting & Demand Planning")
    page = st.sidebar.radio(
        "Page",
        ["Overview", "Forecast", "Category & region splits",
         "Stocking flags", "Method & honest limits"])
    {"Overview": _overview, "Forecast": _forecast,
     "Category & region splits": _splits, "Stocking flags": _stocking,
     "Method & honest limits": _method}[page]()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
