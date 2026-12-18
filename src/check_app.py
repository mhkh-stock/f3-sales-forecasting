#!/usr/bin/env python3
"""F3 Phase E checks — the Streamlit app, never trusted.

Asserts every number app/data_layer.py hands to the UI equals its source
value in outputs/*.json / data/*.csv (loaded independently here), that
both app files compile, that streamlit_app imports without Streamlit
installed (import guard), and that no headline number is hard-coded in
the app code.

Run:  python3 src/check_app.py   (exit code 0 = all pass)
"""
import csv
import importlib.util
import json
import py_compile
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
APP, DATA, OUTPUTS = ROOT / "app", ROOT / "data", ROOT / "outputs"
sys.path.insert(0, str(APP))
import data_layer as dl  # noqa: E402

RESULTS = []


def check(name, ok, detail=""):
    RESULTS.append((name, bool(ok)))
    print(f"{'PASS' if ok else 'FAIL'}  {name}" + (f"  — {detail}" if detail else ""))


def load(name):
    return json.loads((OUTPUTS / name).read_text(encoding="utf-8"))


def main():
    summary, forecast = load("summary.json"), load("forecast.json")
    memo, backtest = load("stocking_memo.json"), load("backtest.json")
    sel = forecast["models"][forecast["selected_model"]]

    # --- files compile + import guard + no hard-coded headline numbers ---
    for rel in ("app/data_layer.py", "app/streamlit_app.py", "src/check_app.py"):
        try:
            py_compile.compile(str(ROOT / rel), doraise=True)
            check(f"py_compile {rel}", True)
        except py_compile.PyCompileError as exc:
            check(f"py_compile {rel}", False, str(exc))
    spec = importlib.util.spec_from_file_location(
        "streamlit_app", APP / "streamlit_app.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)  # must not start a server / crash
    check("streamlit_app imports without running a server", True,
          f"streamlit {'installed' if module.st else 'NOT installed (guard active)'}")
    app_text = (APP / "streamlit_app.py").read_text(encoding="utf-8")
    layer_text = (APP / "data_layer.py").read_text(encoding="utf-8")
    for literal in ("3180782", "1223551", "5138014", "13312577", "244675",
                    "21.92", "3570464", "3175594"):
        check(f"no hard-coded headline {literal} in app code",
              literal not in app_text and literal not in layer_text)
    for section in ("Overview", "Forecast", "Category & region splits",
                    "Stocking flags", "Method & honest limits"):
        check(f"app has section: {section}", section in app_text)
    req = (ROOT / "requirements.txt").read_text(encoding="utf-8")
    check("requirements.txt declares streamlit>=1.30",
          "streamlit>=1.30" in req)
    check("app/README.md documents streamlit run",
          "streamlit run app/streamlit_app.py"
          in (APP / "README.md").read_text(encoding="utf-8"))

    # --- overview KPIs equal sources ---
    k = dl.overview_kpis()
    expected_kpis = {
        "selected_model": forecast["selected_model"],
        "horizon_weeks": forecast["horizon_weeks"],
        "forecast_first_week": memo["forecast_window"]["first_week_start"],
        "forecast_last_week": memo["forecast_window"]["last_week_start"],
        "forecast_total_13wk_brl": sel["total_13wk_brl"],
        "forecast_total_lower_90_brl": sel["total_lower_90_brl"],
        "forecast_total_upper_90_brl": sel["total_upper_90_brl"],
        "interval_level": forecast["interval_level"],
        "last_observed_week_brl": forecast["series"]["last_observed_weekly_revenue_brl"],
        "series_total_revenue_brl": summary["total_revenue_brl"],
        "series_total_orders": summary["total_orders"],
        "weekly_points": summary["weekly_points"],
        "series_range": summary["series_range"],
        "mean_weekly_revenue_brl": summary["mean_weekly_revenue_brl"],
        "trend_slope_brl_per_week": summary["trend_slope_brl_per_week"],
        "second_vs_first_half_pct": summary["second_vs_first_half_pct"],
        "peak_month": summary["peak_month"],
        "recent_8wk_run_rate_brl": memo["overall_recent_8wk_run_rate_brl"],
        "recent_4wk_run_rate_brl": memo["overall_recent_4wk_run_rate_brl"],
        "backtest_mape_pct": forecast["backtest_reference"]["selected_model_backtest_mape_pct"],
        "holdout_bar_mape_pct": forecast["backtest_reference"]["phase_a_bar_mape_pct"],
    }
    for key, want in expected_kpis.items():
        check(f"KPI {key} == source", k.get(key) == want,
              f"{k.get(key)!r} vs {want!r}")
    check("KPI forecast total == stocking memo reported total",
          k["forecast_total_13wk_brl"] == memo["reported_total_13wk_brl"])

    # --- history equals CSV, row for row on revenue ---
    with open(DATA / "weekly_series.csv", newline="", encoding="utf-8") as fh:
        csv_rows = list(csv.DictReader(fh))
    history = dl.weekly_history()
    check("history length == CSV rows == summary weekly_points",
          len(history) == len(csv_rows) == summary["weekly_points"])
    check("every history week/revenue/orders == CSV",
          all(h["week_start"] == r["period_start"]
              and h["revenue_brl"] == float(r["revenue_brl"])
              and h["orders"] == int(r["orders"])
              for h, r in zip(history, csv_rows)))
    check("history revenue sum == summary total (to the cent)",
          round(sum(h["revenue_brl"] for h in history), 2)
          == summary["total_revenue_brl"])
    check("last history revenue == forecast last observed week",
          history[-1]["revenue_brl"]
          == forecast["series"]["last_observed_weekly_revenue_brl"])

    # --- forecast table: every week, every field ---
    table = dl.forecast_table()
    check("forecast table has 13 weeks", len(table) == 13)
    for got, want in zip(table, sel["weeks"]):
        check(f"forecast {want['week_start']} point/lower/upper == JSON",
              got["week_start"] == want["week_start"]
              and got["point_brl"] == want["point_brl"]
              and got["lower_90_brl"] == want["lower_90_brl"]
              and got["upper_90_brl"] == want["upper_90_brl"])
    check("forecast weeks == forecast.json forecast_weeks",
          [w["week_start"] for w in table] == forecast["forecast_weeks"])
    check("interval widths widen week1 -> week13 as stored",
          table[0]["interval_width_brl"] == memo["interval_width_week1_brl"]
          and table[-1]["interval_width_brl"] == memo["interval_width_week13_brl"])

    # --- chart series alignment ---
    chart = dl.chart_series()
    check("chart rows == history + forecast weeks",
          len(chart) == len(history) + len(table))
    check("chart history segment == CSV revenue, forecast fields padded",
          all(c["history_brl"] == h["revenue_brl"] and c["forecast_brl"] is None
              for c, h in zip(chart, history)))
    check("chart forecast segment == JSON point/lower/upper, history padded",
          all(c["forecast_brl"] == w["point_brl"]
              and c["lower_90_brl"] == w["lower_90_brl"]
              and c["upper_90_brl"] == w["upper_90_brl"]
              and c["history_brl"] is None
              for c, w in zip(chart[len(history):], table)))

    # --- model comparison equals forecast + backtest JSON ---
    ranking = {r["model"]: r["overall_mape_pct"]
               for r in backtest["backtest_ranking"]}
    for row in dl.model_comparison():
        m = forecast["models"][row["model"]]
        check(f"model {row['model']} totals == forecast.json",
              row["total_13wk_brl"] == m["total_13wk_brl"]
              and row["total_lower_90_brl"] == m["total_lower_90_brl"]
              and row["total_upper_90_brl"] == m["total_upper_90_brl"])
        check(f"model {row['model']} MAPEs == backtest.json",
              row["backtest_mape_pct"] == ranking[row["model"]]
              and row["holdout_mape_pct"]
              == backtest["holdout"]["models"][row["model"]]["mape_pct"])
        check(f"model {row['model']} selected flag correct",
              row["selected"] == (row["model"] == forecast["selected_model"]))
    bt = dl.backtest_ranking()
    check("backtest ranking/origins/ETS failures == backtest.json",
          bt["ranking"] == backtest["backtest_ranking"]
          and bt["n_origins"] == backtest["n_origins"]
          and bt["ets_seasonal_failures"] == backtest["ets_seasonal_failures"])

    # --- splits + stocking flags equal memo AND forecast splits ---
    for kind, memo_key, fc_key, want_n in (
            ("category", "categories", "by_category", 12),
            ("region", "regions", "by_region", 8)):
        rows = dl.stocking_flags(kind)
        check(f"{kind} flag rows == {want_n}", len(rows) == want_n)
        for got, want in zip(rows, memo[memo_key]):
            check(f"{kind} {want['name']} flag row == stocking_memo.json",
                  got == want)
            split = forecast[fc_key]["splits"][want["name"]]
            check(f"{kind} {want['name']} total == forecast.json split",
                  got["total_13wk_brl"] == split["total_13wk_brl"]
                  and got["total_lower_90_brl"] == split["total_lower_90_brl"]
                  and got["total_upper_90_brl"] == split["total_upper_90_brl"])
        check(f"{kind} split totals sum to reported total (to the cent)",
              round(sum(r["total_13wk_brl"] for r in rows), 2)
              == memo["reported_total_13wk_brl"])
        counts = {f: sum(1 for r in rows if r["flag"] == f)
                  for f in ("STOCK UP", "HOLD", "WATCH")}
        check(f"{kind} flag counts == memo flag_counts",
              counts == memo["flag_counts"][memo_key])
    check("flag_rule == stocking_memo.json", dl.flag_rule() == memo["flag_rule"])
    check("flag_counts == stocking_memo.json",
          dl.flag_counts() == memo["flag_counts"])

    # --- split history straight from CSV columns; aggregates empty ---
    for kind, fname, name in (
            ("category", "category_weekly_series.csv", "beleza_saude"),
            ("region", "region_weekly_series.csv", "SP")):
        with open(DATA / fname, newline="", encoding="utf-8") as fh:
            rows = list(csv.DictReader(fh))
        got = dl.split_history(kind, name)
        check(f"{kind} {name} history == CSV column, all weeks",
              len(got) == len(rows)
              and all(g["week_start"] == r["period_start"]
                      and g["revenue_brl"] == float(r[name])
                      for g, r in zip(got, rows)))
    check("other_categories history is [] (aggregate, not recomputed)",
          dl.split_history("category", "other_categories") == [])
    check("other_states history is [] (aggregate, not recomputed)",
          dl.split_history("region", "other_states") == [])

    # --- method & honest limits equal sources ---
    m = dl.method_and_limits()
    check("method selected model + selection note == forecast.json",
          m["selected_model"] == forecast["selected_model"]
          and m["selection_note"] == sel["selection"])
    check("method interval method == forecast.json",
          m["interval_method"] == sel["interval_method"])
    check("method MAPEs == forecast/summary JSON",
          m["backtest_mape_pct"]
          == forecast["backtest_reference"]["selected_model_backtest_mape_pct"]
          and m["holt_holdout_mape_pct"]
          == forecast["backtest_reference"]["holt_holdout_mape_pct"]
          and m["sarima_holdout_mape_pct"]
          == forecast["backtest_reference"]["sarima_holdout_mape_pct"]
          and m["seasonal_naive_holdout_mape_pct"]
          == summary["seasonal_naive_mape_pct"])
    check("method ETS failure count + error == backtest.json",
          m["ets_seasonal_failures"] == backtest["ets_seasonal_failures"] == 17
          and m["ets_seasonal_error"]
          == backtest["holdout"]["models"]["ets_seasonal"]["error"])
    check("method SARIMA burn caveat == stocking_memo.json verbatim",
          m["sarima_phase_b_caveat"] == memo["sarima_phase_b_caveat"]
          and "loglikelihood_burn" in m["sarima_phase_b_caveat"])
    check("method stub tail note == forecast.json",
          m["stub_tail_not_modelled"] == forecast["stub_tail_not_modelled"])
    check("format_brl formats a source value exactly",
          dl.format_brl(sel["total_13wk_brl"])
          == f"BRL {sel['total_13wk_brl']:,.2f}")

    failed = [n for n, ok in RESULTS if not ok]
    print(f"\n{len(RESULTS)} checks, {len(failed)} failures")
    if failed:
        print("FAILED:", *failed, sep="\n  ")
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
