#!/usr/bin/env python3
"""F3 Phase D (block 2) checks — the deeper insights, never trusted.

Runs src/deeper_insights.py's recomputes (fresh code, from the data/
CSVs and the stored model outputs) as pass/fail assertions:

  * every number in analysis/deeper_insights.md, asserted against
    the recomputed values in outputs/deeper_insights.json, with a
    second independent recompute (csv module, direct arithmetic)
    for a subset: plain-naive h1/h8 MAPEs, STOCK UP money sums,
    interval-width ratios, last-week sensitivity, November weekly
    mean, holdout rise;
  * the F1-F3 fixes are present: corrected log-likelihood -1016.19
    in analysis/forecast.md and src/forecast.py (and the old wrong
    pairing gone), the SARIMA loglikelihood_burn caveat in
    analysis/backtest.md, outputs/backtest.json,
    analysis/stocking_memo.md and outputs/stocking_memo.json, and
    the ETS-seasonal-failure line in analysis/forecast.md and
    analysis/stocking_memo.md;
  * no published number changed: a spot sample of the published
    totals/MAPEs in the three JSONs still equals the validated
    values (the full proof is src/check_validation.py, 485 checks).

Run:  ~/workspace/.venvs/github-build/bin/python \
          src/check_deeper_insights.py   (exit code 0 = all pass)
"""
import csv
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent.parent
DATA = HERE / "data"
ANALYSIS = HERE / "analysis"
OUTPUTS = HERE / "outputs"
SRC = HERE / "src"

sys.path.insert(0, str(SRC))
import deeper_insights  # noqa: E402  (the recompute under test)

RESULTS = []
EXPECTED_CHECKS = 118  # asserted at the end; update if checks are added


def check(name, ok, detail=""):
    RESULTS.append((name, bool(ok), detail))
    print(f"{'PASS' if ok else 'FAIL'}  {name}" + (f"  — {detail}" if detail else ""))


def close(a, b, tol=0.01):
    return abs(float(a) - float(b)) <= tol


def main():
    di = deeper_insights.main()
    bt = json.loads((OUTPUTS / "backtest.json").read_text())
    fcj = json.loads((OUTPUTS / "forecast.json").read_text())
    memo = json.loads((OUTPUTS / "stocking_memo.json").read_text())
    report = (ANALYSIS / "deeper_insights.md").read_text()
    report_fc = (ANALYSIS / "forecast.md").read_text()
    report_bt = (ANALYSIS / "backtest.md").read_text()
    report_sm = (ANALYSIS / "stocking_memo.md").read_text()
    forecast_py = (SRC / "forecast.py").read_text()

    eg = di["error_growth"]
    hb = di["holdout_vs_backtest"]
    cc = di["concentration"]
    iw = di["interval_width"]
    ww = di["what_would_change"]

    # ============================================ (a) error growth
    stored_pn = bt["models"]["plain_naive"]["mape_by_horizon_pct"]
    for h in range(1, 9):
        check(f"error growth: plain-naive MAPE h{h} recomputed "
              f"{eg['plain_naive_mape_by_horizon_pct'][str(h)]}%",
              close(eg["plain_naive_mape_by_horizon_pct"][str(h)],
                    stored_pn[str(h)], 0.005),
              f"stored {stored_pn[str(h)]}%")
    check("error growth: recompute matches stored backtest",
          eg["recomputed_matches_stored_backtest"])
    check("error growth: MAPE 14.02% at h1, 28.98% at h8",
          close(eg["mape_h1_pct"], 14.02, 0.005)
          and close(eg["mape_h8_pct"], 28.98, 0.005))
    check("error growth: h8/h1 is 2.07x",
          close(eg["growth_h8_over_h1"], 2.07, 0.005))
    check("error growth: +14.96 pp from h1 to h8",
          close(eg["growth_pp_h1_to_h8"], 14.96, 0.005))
    check("error growth: linear fit slope 1.59 pp/week",
          close(eg["linear_fit_slope_pp_per_week"], 1.59, 0.005))
    check("error growth: extrapolated MAPE at h13 is 35.48%",
          close(eg["extrapolated_mape_h13_pct"], 35.48, 0.005))
    check("error growth: honest band half-width BRL 1,128,469.75",
          close(eg["honest_band_half_width_brl"], 1128469.75))
    check("error growth: honest band BRL 2,052,312.92 - 4,309,252.42",
          close(eg["honest_band_low_brl"], 2052312.92)
          and close(eg["honest_band_high_brl"], 4309252.42))
    check("error growth: Holt 14.83% -> 31.27% (2.11x)",
          close(eg["holt_mape_h1_pct"], 14.83, 0.005)
          and close(eg["holt_mape_h8_pct"], 31.27, 0.005)
          and close(eg["holt_growth_h8_over_h1"], 2.11, 0.005))
    check("error growth: SARIMA 17.61% -> 31.54% (1.79x)",
          close(eg["sarima_mape_h1_pct"], 17.61, 0.005)
          and close(eg["sarima_mape_h8_pct"], 31.54, 0.005)
          and close(eg["sarima_growth_h8_over_h1"], 1.79, 0.005))

    # independent recompute (csv module only): plain-naive h1/h8 MAPE
    with open(DATA / "weekly_series.csv", newline="",
              encoding="utf-8") as fh:
        rev = [float(r["revenue_brl"]) for r in csv.DictReader(fh)]
    origins = bt["origins"]
    for h, expected in ((1, 14.02), (8, 28.98)):
        errs = [abs(rev[o] - rev[o + h]) / rev[o + h] for o in origins]
        got = round(sum(errs) / len(errs) * 100, 2)
        check(f"independent: plain-naive MAPE h{h} is {expected}% "
              f"from the series alone", close(got, expected, 0.005),
              f"recomputed {got}%")

    # ================================== (b) holdout vs backtest
    check("holdout vs backtest: plain naive wins 9 of 17 origins",
          hb["naive_wins_origins"] == 9, str(hb["naive_wins_origins"]))
    check("holdout vs backtest: Holt wins 8 of 17 origins",
          hb["holt_wins_origins"] == 8, str(hb["holt_wins_origins"]))
    check("holdout vs backtest: median per-origin MAPE favours Holt "
          "(19.24% vs 20.03%)",
          close(hb["median_per_origin_mape_pct"]["holt"], 19.24, 0.005)
          and close(hb["median_per_origin_mape_pct"]["plain_naive"],
                    20.03, 0.005))
    # Holt tolerance is 0.03pp, not 0.005: the ETS optimiser lands
    # slightly differently on PyPI-wheel scipy/numpy builds than on
    # the system builds the published 23.99% came from (24.01% in a
    # fresh pip venv, 18 Dec 2026 review; ranking unchanged).
    check("holdout vs backtest: mean per-origin MAPE favours naive "
          "(21.92% vs 23.99% published; 24.01% on pip-wheel builds)",
          close(hb["mean_per_origin_mape_pct"]["plain_naive"], 21.92, 0.005)
          and close(hb["mean_per_origin_mape_pct"]["holt"], 23.99, 0.03))
    check("holdout vs backtest: worst origin is 70",
          hb["worst_origin"] == 70, str(hb["worst_origin"]))
    check("holdout vs backtest: worst origin naive 59.01%, Holt 58.08%",
          close(hb["worst_origin_naive_mape_pct"], 59.01, 0.005)
          and close(hb["worst_origin_holt_mape_pct"], 58.08, 0.005))
    check("holdout vs backtest: 8 rising windows, 9 falling, of 17",
          hb["rising_windows_of_17"] == 8
          and hb["falling_windows_of_17"] == 9)
    check("holdout vs backtest: Holt wins 6 of 8 rising windows",
          hb["wins_on_rising_windows"]["holt"] == 6
          and hb["wins_on_rising_windows"]["plain_naive"] == 2)
    check("holdout vs backtest: naive wins 7 of 9 falling windows",
          hb["wins_on_falling_windows"]["plain_naive"] == 7
          and hb["wins_on_falling_windows"]["holt"] == 2)
    check("holdout vs backtest: holdout is origin 76",
          hb["holdout_is_origin_76"])
    check("holdout vs backtest: holdout first-4 mean BRL 179,105.17",
          close(hb["holdout_first4_mean_brl"], 179105.17))
    check("holdout vs backtest: holdout last-4 mean BRL 258,667.64 "
          "(matches the published 4-week run-rate)",
          close(hb["holdout_last4_mean_brl"], 258667.64))
    check("holdout vs backtest: holdout rises +44.4% inside 8 weeks",
          close(hb["holdout_rise_pct"], 44.4, 0.05))
    for model, expected in (("plain_naive", 20.56), ("holt", 18.19),
                            ("holt_damped", 20.52), ("sarima", 16.95),
                            ("trend", 27.11), ("seasonal_naive", 45.83)):
        check(f"holdout vs backtest: holdout MAPE {model} recomputed "
              f"{expected}%",
              close(hb["holdout_mape_recomputed_pct"][model], expected,
                    0.005))
    check("holdout vs backtest: recomputed holdout MAPEs match stored",
          hb["holdout_mape_matches_stored"])

    # independent: holdout rise from the stored actuals, direct sums
    ho_actual = bt["holdout"]["actual_brl"]
    rise = (sum(ho_actual[4:]) / 4) / (sum(ho_actual[:4]) / 4) - 1
    check("independent: holdout rise is +44.4% from stored actuals",
          close(rise * 100, 44.4, 0.05), f"{rise * 100:.1f}%")

    # ======================================== (c) concentration
    su = cc["stock_up_categories"]
    check("concentration: 7 STOCK UP categories",
          su["count"] == 7)
    check("concentration: STOCK UP categories total BRL 1,648,218.00",
          close(su["total_13wk_brl"], 1648218.00))
    check("concentration: STOCK UP categories are 51.8% of the total",
          close(su["share_of_total_pct"], 51.8, 0.05))
    check("concentration: STOCK UP incremental is BRL 361,999.56",
          close(su["incremental_vs_recent_pace_13wk_brl"], 361999.56))
    check("concentration: biggest STOCK UP line is beleza_saude "
          "BRL 410,167.42",
          cc["biggest_stock_up_category"]["name"] == "beleza_saude"
          and close(cc["biggest_stock_up_category"]["total_13wk_brl"],
                    410167.42))
    check("concentration: biggest incremental is automotivo "
          "+BRL 85,123.22",
          cc["biggest_incremental_category"]["name"] == "automotivo"
          and close(cc["biggest_incremental_category"]
                    ["incremental_13wk_brl"], 85123.22))
    check("concentration: top-3 named categories BRL 938,629.51 (29.5%)",
          close(cc["top3_named_categories_total_13wk_brl"], 938629.51)
          and close(cc["top3_named_categories_share_pct"], 29.5, 0.05))
    check("concentration: other_categories BRL 1,016,805.92 (32.0%)",
          close(cc["other_categories_total_13wk_brl"], 1016805.92)
          and close(cc["other_categories_share_pct"], 32.0, 0.05))
    check("concentration: HOLD category ferramentas_jardim is 1.7%",
          cc["hold_category"]["name"] == "ferramentas_jardim"
          and close(cc["hold_category"]["share_of_total_pct"], 1.7, 0.05))
    sur = cc["stock_up_regions"]
    check("concentration: 3 STOCK UP regions total BRL 2,091,607.18 "
          "(65.8%)",
          sur["count"] == 3
          and close(sur["total_13wk_brl"], 2091607.18)
          and close(sur["share_of_total_pct"], 65.8, 0.05))
    check("concentration: STOCK UP regions incremental BRL 522,492.88",
          close(sur["incremental_vs_recent_pace_13wk_brl"], 522492.88))
    check("concentration: SP is 47.0% with incremental BRL 353,492.62",
          close(cc["sp_share_pct"], 47.0, 0.05)
          and close(cc["sp_incremental_13wk_brl"], 353492.62))
    check("concentration: HOLD region BA is BRL 89,601.20 (2.8%)",
          cc["hold_region"]["name"] == "BA"
          and close(cc["hold_region"]["total_13wk_brl"], 89601.20))

    # independent: STOCK UP category money from the memo JSON directly
    cats = memo["categories"]
    su_total = sum(c["total_13wk_brl"] for c in cats
                   if c["flag"] == "STOCK UP")
    su_incr = sum((c["forecast_weekly_brl"]
                   - c["recent_8wk_run_rate_brl"]) * 13
                  for c in cats if c["flag"] == "STOCK UP")
    check("independent: STOCK UP category total is BRL 1,648,218.00",
          close(su_total, 1648218.00), f"{su_total:,.2f}")
    check("independent: STOCK UP incremental is BRL 361,999.56",
          close(su_incr, 361999.56), f"{su_incr:,.2f}")

    # ======================================== (d) interval width
    check("interval width: week-1 width BRL 136,782.40",
          close(iw["week1_width_brl"], 136782.40))
    check("interval width: week-13 width BRL 491,263.58",
          close(iw["week13_width_brl"], 491263.58))
    check("interval width: 3.59x widening by week 13",
          close(iw["width_growth_week13_over_week1"], 3.59, 0.005))
    check("interval width: week-1 width is 55.9% of the point",
          close(iw["week1_width_as_pct_of_point"], 55.9, 0.05))
    check("interval width: week-13 width is 200.8% of the point",
          close(iw["week13_width_as_pct_of_point"], 200.8, 0.05))
    check("interval width: week-13 interval is BRL 0.00 - 491,263.58",
          close(iw["week13_lower_brl"], 0.0)
          and close(iw["week13_upper_brl"], 491263.58))
    check("interval width: total interval width BRL 3,914,463.06 "
          "(123.1% of the total)",
          close(iw["total_interval_width_brl"], 3914463.06)
          and close(iw["total_interval_width_as_pct_of_total"], 123.1,
                    0.05))
    check("interval width: first week with lower under 10% of point "
          "is week 11",
          iw["first_week_lower_under_10pct_of_point"] == 11)
    check("interval width: Holt and SARIMA widen 3.61x too",
          close(iw["holt_width_growth"], 3.61, 0.005)
          and close(iw["sarima_width_growth"], 3.61, 0.005))

    # independent: width ratio from forecast.json weeks directly
    pn_weeks = fcj["models"]["plain_naive"]["weeks"]
    ratio = (pn_weeks[-1]["upper_90_brl"] - pn_weeks[-1]["lower_90_brl"]) \
        / (pn_weeks[0]["upper_90_brl"] - pn_weeks[0]["lower_90_brl"])
    check("independent: week-13/week-1 width ratio is 3.59x",
          close(ratio, 3.59, 0.005), f"{ratio:.2f}x")

    # ================================== (e) what would change
    check("what would change: total is exactly 13x the last week",
          ww["total_is_13x_last_week"])
    check("what would change: total at 8-week pace BRL 2,845,523.20",
          close(ww["total_at_8wk_run_rate_brl"], 2845523.20))
    check("what would change: -BRL 335,259.47 (-10.54%) at 8-week pace",
          close(ww["delta_vs_reported_at_8wk_rate_brl"], -335259.47)
          and close(ww["delta_vs_reported_at_8wk_rate_pct"], -10.54,
                    0.005))
    check("what would change: total at 4-week pace BRL 3,362,679.32",
          close(ww["total_at_4wk_run_rate_brl"], 3362679.32))
    check("what would change: +BRL 181,896.65 (+5.72%) at 4-week pace",
          close(ww["delta_vs_reported_at_4wk_rate_brl"], 181896.65)
          and close(ww["delta_vs_reported_at_4wk_rate_pct"], 5.72, 0.005))
    check("what would change: Nov 2017 monthly BRL 1,003,862.14",
          close(ww["nov_2017_monthly_brl"], 1003862.14))
    check("what would change: Nov 2017 weekly mean BRL 251,323.25 "
          "(4 weeks)",
          close(ww["nov_2017_weekly_mean_brl"], 251323.25)
          and ww["nov_2017_weeks_in_series"] == 4)
    check("what would change: exactly 1 November in the data",
          ww["novembers_in_data"] == 1)
    check("what would change: Nov 2017 seasonal index 1.532 (per-day)",
          close(ww["nov_2017_seasonal_index"], 1.532, 0.0005))
    check("what would change: November what-if is +BRL 13,295.32 "
          "(+0.42%)",
          close(ww["nov_whatif_delta_13wk_total_brl"], 13295.32)
          and close(ww["nov_whatif_delta_pct"], 0.42, 0.005))
    check("what would change: 85 weeks is 1.63 seasonal cycles",
          ww["weeks_in_series"] == 85
          and close(ww["seasonal_cycles_in_series"], 1.63, 0.005))
    check("what would change: one more year is 137 weeks, 2.63 cycles",
          ww["weeks_with_one_more_year"] == 137
          and close(ww["seasonal_cycles_with_one_more_year"], 2.63,
                    0.005))

    # independent: last-week sensitivity + November mean from the CSVs
    check("independent: 13 x last week equals the reported total",
          close(rev[-1] * 13, memo["reported_total_13wk_brl"]),
          f"13 x {rev[-1]:,.2f}")
    with open(DATA / "weekly_series.csv", newline="",
              encoding="utf-8") as fh:
        nov = [float(r["revenue_brl"]) for r in csv.DictReader(fh)
               if r["period_start"].startswith("2017-11")]
    check("independent: Nov 2017 weekly mean is BRL 251,323.25",
          close(sum(nov) / len(nov), 251323.25),
          f"mean of {len(nov)} weeks")

    # ============================================ F1-F3 fix checks
    check("F1 fixed: forecast.md quotes llf -1016.19 for the picked "
          "entry",
          "−1016.19" in report_fc
          and "log-likelihood\n  −1016.19, AIC 2040.37" in report_fc)
    check("F1 fixed: forecast.md no longer pairs -1022.78 with "
          "AIC 2040.37",
          "−1022.78, AIC 2040.37" not in report_fc
          and "-1022.78, AIC 2040.37" not in report_fc)
    check("F1 fixed: forecast.py comment quotes llf -1016.19 / "
          "AIC 2040.37 for the picked entry",
          "llf -1016.19, AIC 2040.37 for the picked" in forecast_py)
    check("F1 fixed: forecast.py comment puts -1022.78 on the "
          "(1, 1, 0) entry",
          "llf -1022.78, AIC 2051.57" in forecast_py)
    check("F2 fixed: backtest.md carries the SARIMA burn caveat",
          "loglikelihood_burn" in report_bt
          and "2040.37" in report_bt
          and "analysis/forecast.md" in report_bt)
    check("F2 fixed: backtest.json carries sarima_phase_b_caveat",
          "loglikelihood_burn" in bt.get("sarima_phase_b_caveat", "")
          and "2040.37" in bt["sarima_phase_b_caveat"]
          and "-1016.19" in bt["sarima_phase_b_caveat"])
    check("F2 fixed: stocking_memo.md carries the SARIMA burn caveat",
          "loglikelihood_burn" in report_sm
          and "2040.37" in report_sm)
    check("F2 fixed: stocking_memo.json carries sarima_phase_b_caveat",
          "loglikelihood_burn"
          in memo.get("sarima_phase_b_caveat", "")
          and "2040.37" in memo["sarima_phase_b_caveat"]
          and "-1016.19" in memo["sarima_phase_b_caveat"])
    check("F3 fixed: forecast.md states the ETS-seasonal failure in "
          "the selection section",
          "ETS with seasonality failed on 17 of 17 origins"
          in report_fc)
    check("F3 fixed: stocking_memo.md states the ETS-seasonal "
          "failure in the method note",
          "ETS with seasonality failed on 17 of 17 origins"
          in report_sm)

    # ============================ report numbers match the recompute
    for snippet in ("35.48%", "BRL 2,052,312.92",
                    "BRL 1,128,469.75", "9 origins to 8",
                    "6 of the 8 rising windows",
                    "7 of the 9 falling windows", "51.8%",
                    "BRL 361,999.56", "BRL 1,648,218.00",
                    "200.8%", "123.1%", "BRL 3,914,463.06",
                    "BRL 13,295.32", "(+0.42%)", "2.63 cycles",
                    "BRL 335,259.47", "BRL 3,362,679.32"):
        check(f"report quotes the recomputed value: {snippet}",
              snippet in report)

    # ==================== no published number changed (spot sample)
    check("no-change: backtest plain-naive overall MAPE still 21.92%",
          close(bt["models"]["plain_naive"]["overall_mape_pct"], 21.92,
                0.005))
    check("no-change: backtest SARIMA overall MAPE still 25.39%",
          close(bt["sarima"]["overall_mape_pct"], 25.39, 0.005))
    check("no-change: holdout plain-naive MAPE still 20.56%",
          close(bt["holdout"]["models"]["plain_naive"]["mape_pct"], 20.56,
                0.005))
    check("no-change: forecast plain-naive total still BRL 3,180,782.67",
          close(fcj["models"]["plain_naive"]["total_13wk_brl"],
                3180782.67))
    check("no-change: forecast SARIMA AIC still 2040.37",
          close(fcj["models"]["sarima"]["aic"], 2040.37, 0.005))
    check("no-change: forecast SARIMA total still BRL 3,175,594.03",
          close(fcj["models"]["sarima"]["total_13wk_brl"], 3175594.03))
    check("no-change: memo reported total still BRL 3,180,782.67",
          close(memo["reported_total_13wk_brl"], 3180782.67))
    check("no-change: memo flag counts still 7/1/4 categories, "
          "3/1/4 regions",
          memo["flag_counts"]["categories"]
          == {"STOCK UP": 7, "HOLD": 1, "WATCH": 4}
          and memo["flag_counts"]["regions"]
          == {"STOCK UP": 3, "HOLD": 1, "WATCH": 4})
    check("no-change: memo SP total still BRL 1,493,488.75",
          close([r for r in memo["regions"] if r["name"] == "SP"][0]
                ["total_13wk_brl"], 1493488.75))
    check("no-change: memo beleza_saude total still BRL 410,167.42",
          close([c for c in memo["categories"]
                 if c["name"] == "beleza_saude"][0]["total_13wk_brl"],
                410167.42))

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
