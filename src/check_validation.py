#!/usr/bin/env python3
"""F3 Phase D (block 1) checks — the validation, never trusted.

Runs src/validate.py's independent recomputes (fresh code, from the
data/ CSVs and the F1 model DB) as pass/fail assertions, plus the
forecast sanity checks and the honest-limits text audit:

  * every Phase B backtest MAPE (per horizon + overall, all 7 models)
    and the ranking / selected model, recomputed from the weekly series;
  * every Phase B holdout MAPE vs the 20.56% bar, recomputed from the
    77-week train split, including the SARIMA grid pick (order, AIC,
    and the parameter-count tie-break the default loglikelihood_burn
    causes) and the ETS-seasonal failure;
  * every Phase C 13-week forecast total + interval (all 3 models),
    every split total (12 categories + 8 regions), and the
    category/region sums vs the reported total;
  * every stocking flag: run-rates, ratios, flags, reorder ranking,
    flag counts, and the overall run-rates — recomputed from the
    split CSVs;
  * series totals + stub reconciliation + the F1-database second source;
  * sanity: no negative forecast weeks anywhere, intervals widen with
    horizon, forecast weekly rate sane vs history;
  * honest limits: the 2018-Q4 caveat in every doc, the ETS-seasonal
    failure where model selection is decided, the SARIMA burn note
    where SARIMA numbers are named — with the gaps validate.py found
    recorded as findings (see analysis/validation.md), not hidden.

Run:  python3 src/check_validation.py   (exit code 0 = all pass;
      takes ~6 minutes: it re-runs validate.py's refits)
"""
import json
import math
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent.parent
DATA = HERE / "data"
ANALYSIS = HERE / "analysis"
OUTPUTS = HERE / "outputs"
SRC = HERE / "src"

sys.path.insert(0, str(SRC))
import validate  # noqa: E402  (the independent recompute under test)

RESULTS = []
EXPECTED_CHECKS = 485  # asserted at the end; update if checks are added


def check(name, ok, detail=""):
    RESULTS.append((name, bool(ok), detail))
    print(f"{'PASS' if ok else 'FAIL'}  {name}" + (f"  — {detail}" if detail else ""))


def main():
    v = validate.main()
    bt = json.loads((OUTPUTS / "backtest.json").read_text())
    fcj = json.loads((OUTPUTS / "forecast.json").read_text())
    memo = json.loads((OUTPUTS / "stocking_memo.json").read_text())
    report_bt = (ANALYSIS / "backtest.md").read_text()
    report_fc = (ANALYSIS / "forecast.md").read_text()
    report_sm = (ANALYSIS / "stocking_memo.md").read_text()

    # ============================================================ (e) series
    st = v["series_totals"]
    check("weekly series has 85 points", st["weekly_points"] == 85,
          str(st["weekly_points"]))
    check("weekly series sum is BRL 13,312,577.43",
          st["weekly_sum_vs_published"]["match"],
          f"recomputed {st['weekly_sum_brl']}")
    check("monthly series sums to the same total as the weekly series",
          st["monthly_sum_vs_weekly_sum"]["match"],
          f"monthly {st['monthly_sum_brl']} vs weekly {st['weekly_sum_brl']}")
    check("weekly series covers 96,731 orders",
          st["weekly_orders_total"] == 96731, str(st["weekly_orders_total"]))
    check("2016 stub reconciles to BRL 44,726.06",
          st["stub_2016_vs_published"]["match"],
          f"weekly stub {st['stub_2016_weekly_brl']}, "
          f"monthly stub {st['stub_2016_monthly_brl']}")
    check("tail stub reconciles to BRL 137,097.25",
          st["stub_tail_vs_published"]["match"],
          f"weekly stub {st['stub_tail_weekly_brl']}, "
          f"monthly stub {st['stub_tail_monthly_brl']}")
    check("series + stubs reconcile to the restated BRL 13,494,400.74",
          st["reconciled_vs_restated_basis"]["match"],
          f"reconciled {st['reconciled_total_brl']}")
    check("F1 model DB (second source) gives the same restated total",
          st["f1_db_total_vs_restated_basis"]["match"],
          f"F1 DB BRL {st['f1_db_restated_total_brl']} over "
          f"{st['f1_db_restated_rows']} rows")
    check("series last week is BRL 244,675.59 (week starting 2018-08-13)",
          st["series_last_week_brl"] == 244675.59,
          str(st["series_last_week_brl"]))

    # ====================================================== (a) backtest MAPEs
    for name, d in v["backtest"]["models"].items():
        for h in range(1, 9):
            cell = d["mape_by_horizon_pct"][str(h)]
            check(f"backtest {name} MAPE h{h} recomputed",
                  cell["match"],
                  f"recomputed {cell['recomputed']} vs stored {cell['stored']}")
        check(f"backtest {name} overall MAPE recomputed",
              d["overall_mape_pct"]["match"],
              f"recomputed {d['overall_mape_pct']['recomputed']} vs stored "
              f"{d['overall_mape_pct']['stored']}")
        check(f"backtest {name} forecast count is 136 (17 origins x 8)",
              d["n_forecasts_recomputed"] == 136
              and d["n_forecasts_stored"] == 136,
              f"recomputed {d['n_forecasts_recomputed']}")
    check("backtest ranking recomputed from the recomputed MAPEs",
          v["backtest"]["ranking_match"],
          str(v["backtest"]["ranking_recomputed"]))
    check("selected model is still plain_naive on the recomputed ranking",
          v["backtest"]["selected_recomputed"] == "plain_naive"
          and v["backtest"]["selected_stored"] == "plain_naive",
          v["backtest"]["selected_recomputed"])
    check("ETS seasonal failed on all 17 origins in the recompute",
          v["backtest"]["ets_seasonal_failures_recomputed"] == 17
          and v["backtest"]["ets_seasonal_failures_stored"] == 17,
          str(v["backtest"]["ets_seasonal_failures_recomputed"]))
    check("ETS failure message is the seasonal-initialisation error",
          all("less than two full seasonal cycles" in m
              for m in v["backtest"]["ets_failure_messages"]),
          str(v["backtest"]["ets_failure_messages"]))
    # backtest.md quotes the same headlines as the JSON
    check("backtest.md quotes plain_naive overall MAPE 21.92%",
          "21.92%" in report_bt)
    check("backtest.md quotes the holdout bar 20.56%", "20.56%" in report_bt)
    check("backtest.md states the ETS-seasonal failure",
          "failed on 17 of 17 origins" in report_bt)

    # ====================================================== (b) holdout MAPEs
    for name, d in v["holdout"]["models"].items():
        if "mape_pct" not in d:
            continue
        check(f"holdout {name} MAPE recomputed",
              d["mape_pct"]["match"],
              f"recomputed {d['mape_pct']['recomputed']} vs stored "
              f"{d['mape_pct']['first']}")
        check(f"holdout {name} beats-bar verdict agrees",
              d["beats_bar_recomputed"] == d["beats_bar_stored"],
              f"recomputed beats bar: {d['beats_bar_recomputed']}")
        check(f"holdout {name} forecast values recomputed",
              d["forecast_brl_match"],
              f"max abs diff BRL {d['forecast_brl_max_abs_diff']}")
    check("holdout actuals are the series tail (last 8 weeks)",
          v["holdout"]["actual_brl_match_series_tail"])
    check("holdout bar is the Phase A 20.56%",
          v["holdout"]["phase_a_bar_mape_pct"] == 20.56)
    sar_h = v["holdout"]["models"]["sarima"]
    check("holdout SARIMA grid pick is (1, 1, 0)x(0, 1, 1, 52)",
          sar_h["order_recomputed"] == "(1, 1, 0)"
          and sar_h["seasonal_order_recomputed"] == "(0, 1, 1, 52)",
          f"{sar_h['order_recomputed']} x {sar_h['seasonal_order_recomputed']}")
    check("holdout SARIMA AIC is 6.00 (the default-burn tie-break)",
          sar_h["aic_recomputed"] == 6.0 and sar_h["aic_stored"] == 6.0,
          f"recomputed AIC {sar_h['aic_recomputed']}, "
          f"log-likelihood {sar_h['loglikelihood_recomputed']}")
    check("holdout SARIMA log-likelihood is 0.0 (default burn swallows it)",
          sar_h["loglikelihood_recomputed"] == 0.0)
    check("holdout ETS seasonal fails with the same message",
          v["holdout"]["models"]["ets_seasonal"]["expected_failure"]
          and v["holdout"]["models"]["ets_seasonal"]["error_match"],
          v["holdout"]["models"]["ets_seasonal"].get("error_recomputed", ""))

    # ================================================ (c) 13-week forecast
    for name, d in v["forecast"]["models"].items():
        check(f"forecast {name} 13-week total recomputed",
              d["total_13wk_brl"]["match"],
              f"recomputed {d['total_13wk_brl']['recomputed']} vs stored "
              f"{d['total_13wk_brl']['first']}")
        check(f"forecast {name} total 90% lower bound recomputed",
              d["total_lower_90_brl"]["match"],
              f"recomputed {d['total_lower_90_brl']['recomputed']} vs stored "
              f"{d['total_lower_90_brl']['first']}")
        check(f"forecast {name} total 90% upper bound recomputed",
              d["total_upper_90_brl"]["match"],
              f"recomputed {d['total_upper_90_brl']['recomputed']} vs stored "
              f"{d['total_upper_90_brl']['first']}")
        check(f"forecast {name} residual sigma recomputed",
              d["residual_sigma_brl"]["match"],
              f"recomputed {d['residual_sigma_brl']['recomputed']} vs stored "
              f"{d['residual_sigma_brl']['first']}")
        check(f"forecast {name} clipped-lower-bound count agrees",
              d["lower_bounds_clipped_to_zero"]["match"],
              f"recomputed {d['lower_bounds_clipped_to_zero']['recomputed']}")
        check(f"forecast {name} all 13 weekly points recomputed",
              all(w["point_match"] for w in d["weeks"]),
              f"max abs point diff BRL {d['max_abs_point_diff_brl']}")
        check(f"forecast {name} all 13 weekly lower bounds recomputed",
              all(w["lower_match"] for w in d["weeks"]),
              f"max abs lower diff BRL {d['max_abs_lower_diff_brl']}")
        check(f"forecast {name} all 13 weekly upper bounds recomputed",
              all(w["upper_match"] for w in d["weeks"]),
              f"max abs upper diff BRL {d['max_abs_upper_diff_brl']}")
    sar_f = v["forecast"]["models"]["sarima"]
    check("forecast SARIMA refit pick is (1, 1, 1)x(0, 1, 1, 52)",
          sar_f["order_recomputed"] == "(1, 1, 1)"
          and sar_f["seasonal_order_recomputed"] == "(0, 1, 1, 52)",
          f"{sar_f['order_recomputed']} x {sar_f['seasonal_order_recomputed']}")
    check("forecast SARIMA refit AIC is 2040.37 (loglikelihood_burn=0)",
          sar_f["aic_recomputed"] == 2040.37
          and sar_f["aic_stored"] == 2040.37,
          f"recomputed AIC {sar_f['aic_recomputed']}, "
          f"log-likelihood {sar_f['loglikelihood_recomputed']}")
    check("forecast SARIMA full grid AICs recomputed",
          sar_f["grid_aics_match"], str(sar_f["grid_aics_recomputed"]))
    check("forecast SARIMA refit log-likelihood is genuinely evaluated",
          sar_f["loglikelihood_recomputed"] < -1000,
          f"llf {sar_f['loglikelihood_recomputed']}")
    check("plain_naive forecast is flat at the last week, all 13 weeks",
          all(w["point_brl"] == 244675.59
              for w in fcj["models"]["plain_naive"]["weeks"]))
    check("forecast.md quotes the plain-naive total BRL 3,180,782.67",
          "3,180,782.67" in report_fc)
    check("forecast.md quotes the Holt total BRL 3,570,464.10",
          "3,570,464.10" in report_fc)
    check("forecast.md quotes the SARIMA total BRL 3,175,594.03",
          "3,175,594.03" in report_fc)

    # splits: totals + sums
    for dim in ("by_category", "by_region"):
        for name, s in v["forecast"]["splits"][dim]["splits"].items():
            check(f"split {dim}/{name} 13-week total recomputed",
                  s["total_13wk_brl"]["match"],
                  f"recomputed {s['total_13wk_brl']['recomputed']} vs stored "
                  f"{s['total_13wk_brl']['first']}")
            check(f"split {dim}/{name} total lower bound recomputed",
                  s["total_lower_90_brl"]["match"],
                  f"max abs lower diff BRL {s['max_abs_lower_diff_brl']}")
            check(f"split {dim}/{name} total upper bound recomputed",
                  s["total_upper_90_brl"]["match"],
                  f"max abs upper diff BRL {s['max_abs_upper_diff_brl']}")
            check(f"split {dim}/{name} clipped-lower-bound count agrees",
                  s["lower_bounds_clipped_to_zero"]["match"],
                  f"recomputed "
                  f"{s['lower_bounds_clipped_to_zero']['recomputed']}")
        check(f"{dim} split totals sum to the reported total",
              v["forecast"]["splits"][dim]["sum_vs_reported_total"]["match"],
              f"sum {v['forecast']['splits'][dim]['sum_of_totals_brl']} vs "
              f"reported {fcj['models']['plain_naive']['total_13wk_brl']}")
    check("forecast.json category splits sum exactly to the reported total",
          abs(sum(s["total_13wk_brl"]
                  for s in fcj["by_category"]["splits"].values())
              - fcj["models"]["plain_naive"]["total_13wk_brl"]) <= 0.05)
    check("forecast.json region splits sum exactly to the reported total",
          abs(sum(s["total_13wk_brl"]
                  for s in fcj["by_region"]["splits"].values())
              - fcj["models"]["plain_naive"]["total_13wk_brl"]) <= 0.05)
    check("11 categories + other pass the weekly-grain gates",
          len(fcj["by_category"]["splits_passing"]) == 11
          and len(fcj["by_category"]["splits"]) == 12)
    check("7 states + other pass the weekly-grain gates",
          len(fcj["by_region"]["splits_passing"]) == 7
          and len(fcj["by_region"]["splits"]) == 8)

    # ======================================================= (d) stocking flags
    for dim in ("categories", "regions"):
        for name, r in v["flags"][dim].items():
            check(f"flag {dim}/{name} recent 8-week run-rate recomputed",
                  r["recent_8wk_run_rate_brl"]["match"],
                  f"recomputed "
                  f"{r['recent_8wk_run_rate_brl']['recomputed']} vs stored "
                  f"{r['recent_8wk_run_rate_brl']['first']}")
            check(f"flag {dim}/{name} recent 4-week run-rate recomputed",
                  r["recent_4wk_run_rate_brl"]["match"],
                  f"recomputed "
                  f"{r['recent_4wk_run_rate_brl']['recomputed']} vs stored "
                  f"{r['recent_4wk_run_rate_brl']['first']}")
            check(f"flag {dim}/{name} forecast weekly rate is the split's "
                  "last value (plain naive is flat)",
                  r["forecast_weekly_agrees"],
                  f"last value "
                  f"{r['forecast_weekly_from_last_value_brl']} vs total/13 "
                  f"{r['forecast_weekly_from_total_brl']}")
            check(f"flag {dim}/{name} ratio recomputed",
                  r["ratio_forecast_vs_recent"]["match"],
                  f"recomputed {r['ratio_forecast_vs_recent']['recomputed']} "
                  f"vs stored {r['ratio_forecast_vs_recent']['first']}")
            check(f"flag {dim}/{name} flag re-derived from the rule",
                  r["flag_match"],
                  f"recomputed {r['flag_recomputed']} vs stored {r['flag_stored']}")
            check(f"flag {dim}/{name} reorder priority recomputed",
                  r["reorder_priority_match"],
                  f"recomputed {r['reorder_priority_recomputed']} vs stored "
                  f"{r['reorder_priority_stored']}")
            check(f"flag {dim}/{name} share of total recomputed",
                  r["share_of_total_pct"]["match"],
                  f"recomputed {r['share_of_total_pct']['recomputed']}% vs "
                  f"stored {r['share_of_total_pct']['first']}%")
            check(f"flag {dim}/{name} interval-width share recomputed",
                  r["interval_width_share"]["match"],
                  f"recomputed {r['interval_width_share']['recomputed']} vs "
                  f"stored {r['interval_width_share']['first']}")
        check(f"flag counts {dim} recomputed",
              v["flags"][dim + "_flag_counts"]["match"],
              str(v["flags"][dim + "_flag_counts"]["recomputed"]))
    check("category reorder priority is automotivo first",
          v["flags"]["categories_reorder_priority_list"][0] == "automotivo",
          str(v["flags"]["categories_reorder_priority_list"]))
    check("region reorder priority is SC first",
          v["flags"]["regions_reorder_priority_list"][0] == "SC",
          str(v["flags"]["regions_reorder_priority_list"]))
    check("overall recent 8-week run-rate is BRL 218,886.40",
          v["flags"]["overall"]["recent_8wk_run_rate_brl"]["match"],
          f"recomputed "
          f"{v['flags']['overall']['recent_8wk_run_rate_brl']['recomputed']}")
    check("overall recent 4-week run-rate is BRL 258,667.64",
          v["flags"]["overall"]["recent_4wk_run_rate_brl"]["match"],
          f"recomputed "
          f"{v['flags']['overall']['recent_4wk_run_rate_brl']['recomputed']}")
    check("overall last week is BRL 244,675.59",
          v["flags"]["overall"]["last_week_brl"]["match"])
    check("stocking memo reports 7 STOCK UP / 1 HOLD / 4 WATCH categories",
          memo["flag_counts"]["categories"]
          == {"STOCK UP": 7, "HOLD": 1, "WATCH": 4})
    check("stocking memo reports 3 STOCK UP / 1 HOLD / 4 WATCH regions",
          memo["flag_counts"]["regions"]
          == {"STOCK UP": 3, "HOLD": 1, "WATCH": 4})
    check("stocking_memo.md quotes the reported total BRL 3,180,782.67",
          "3,180,782.67" in report_sm)

    # ============================================================ sanity checks
    for name, s in v["sanity"]["models"].items():
        check(f"sanity {name}: no negative forecast points",
              s["no_negative_points"])
        check(f"sanity {name}: no negative interval bounds",
              s["no_negative_lowers"] and s["no_negative_uppers"])
        check(f"sanity {name}: intervals widen with horizon",
              s["intervals_widen_with_horizon"],
              f"week-1 width {s['week1_width_brl']} -> week-13 width "
              f"{s['week13_width_brl']} ({s['width13_over_width1']}x)")
        check(f"sanity {name}: lower <= point <= upper every week",
              s["lower_le_point_le_upper_every_week"])
        check(f"sanity {name}: forecast weekly rate sane vs history",
              s["forecast_rate_sane_vs_history"],
              f"ratio {s['forecast_weekly_vs_historical_mean_ratio']} "
              f"(weekly rate {s['forecast_weekly_rate_brl']} vs historical "
              f"mean {v['sanity']['forecast_vs_history']['historical_weekly_mean_brl']})")
    for dim in ("by_category", "by_region"):
        for name, s in v["sanity"]["splits"][dim].items():
            check(f"sanity split {dim}/{name}: no negative points or lowers",
                  s["no_negative_points"] and s["no_negative_lowers"])
            check(f"sanity split {dim}/{name}: intervals widen with horizon",
                  s["intervals_widen_with_horizon"],
                  f"week-1 width {s['week1_width_brl']} -> week-13 width "
                  f"{s['week13_width_brl']}")
            check(f"sanity split {dim}/{name}: lower <= point <= upper",
                  s["lower_le_point_le_upper_every_week"])
    check("sanity: reported weekly rate is below the best week ever",
          v["sanity"]["forecast_vs_history"]["reported_rate_vs_max_week_ratio"] < 1.0,
          f"ratio "
          f"{v['sanity']['forecast_vs_history']['reported_rate_vs_max_week_ratio']} "
          f"(max week "
          f"{v['sanity']['forecast_vs_history']['historical_weekly_max_brl']})")
    check("sanity: plain-naive week-13 interval is 3.6x the week-1 interval",
          3.5 <= v["sanity"]["models"]["plain_naive"]["width13_over_width1"] <= 3.7,
          str(v["sanity"]["models"]["plain_naive"]["width13_over_width1"]))
    # split last-week vs mean ratios: no split's forecast week is absurd
    worst = max(
        (s["last_vs_mean_ratio"], name)
        for dim in ("by_category", "by_region")
        for name, s in v["forecast"]["splits"][dim]["splits"].items())
    check("sanity: no split forecast week is more than 5x its own mean",
          worst[0] <= 5.0, f"worst {worst[1]} at {worst[0]}x its mean")

    # ====================================================== honest-limits audit
    audit = v["text_audit"]
    for fname in ("PLAN.md", "README.md", "analysis/backtest.md",
                  "analysis/forecast.md", "analysis/stocking_memo.md",
                  "analysis/diagnostics.md"):
        check(f"honest limits: {fname} carries the missing-2018-Q4 caveat",
              audit[fname]["has_missing_q4_caveat"])
    for fname in ("analysis/backtest.md", "PLAN.md", "README.md"):
        check(f"honest limits: {fname} states the ETS-seasonal failure",
              audit[fname]["has_ets_seasonal_failure"])
    for fname in ("analysis/forecast.md", "outputs/forecast.json",
                  "PLAN.md", "README.md"):
        check(f"honest limits: {fname} carries the SARIMA burn note",
              audit[fname]["has_sarima_burn_note"])
    # the gaps validate.py found in block 1, fixed in block 2
    # (F1-F3) — these checks now verify the fixes are present:
    check("fix verified (F2): backtest.md now carries the SARIMA "
          "burn note",
          audit["analysis/backtest.md"]["names_sarima_numbers"]
          and audit["analysis/backtest.md"]["has_sarima_burn_note"])
    check("fix verified (F2): stocking_memo.md now carries the "
          "SARIMA burn note",
          audit["analysis/stocking_memo.md"]["names_sarima_numbers"]
          and audit["analysis/stocking_memo.md"]["has_sarima_burn_note"])
    check("fix verified (F3): forecast.md now states the "
          "ETS-seasonal failure",
          audit["analysis/forecast.md"]["has_ets_seasonal_failure"])
    check("fix verified (F3): stocking_memo.md now states the "
          "ETS-seasonal failure",
          audit["analysis/stocking_memo.md"]["has_ets_seasonal_failure"])
    check("fix verified (F1): the corrected -1016.19 log-likelihood "
          "matches the recomputed picked entry, and -1022.78 belongs "
          "to the (1, 1, 0) grid entry, not the picked (1, 1, 1)",
          audit["_sarima_llf_claim"]["corrected_claim_matches_recompute"]
          and audit["_sarima_llf_claim"]
          ["grid_entry_with_llf_minus_1022_78"]
          == "(1, 1, 0)x(0, 1, 1, 52)"
          and "−1016.19" in report_fc,
          f"llf -1022.78 belongs to "
          f"{audit['_sarima_llf_claim']['grid_entry_with_llf_minus_1022_78']}; "
          f"picked entry llf "
          f"{audit['_sarima_llf_claim']['picked_entry_llf_recomputed']}")

    # ---- self-count guard (same convention as check_forecast.py) ----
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
