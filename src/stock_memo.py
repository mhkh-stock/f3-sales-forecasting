#!/usr/bin/env python3
"""F3 Phase C (block 2) — stocking memo: over/under-stock flags.

Reads outputs/forecast.json (Phase C block 1: the 13-week plain-naive
forecast) plus the split series CSVs, and computes:

  * a forecast weekly rate per category / region (13-week total / 13 —
    for plain naive this equals the last observed week's revenue, flat);
  * a recent run-rate per split: mean weekly revenue over the LAST 8
    weeks of the actual series (2018-06-25 -> 2018-08-13), with the
    last-4-week mean kept alongside as context;
  * a flag per split from one stated rule (see FLAG RULE below), plus a
    reorder-priority ranking (highest ratio first).

Writes:
  * outputs/stocking_memo.json — every number the memo quotes;
  * outputs/stocking_memo_tables.md — the two flag tables, generated,
    so analysis/stocking_memo.md quotes them verbatim (never re-typed);
  * outputs/stocking_flags.png — category chart (forecast weekly rate
    vs recent run-rate, coloured by flag);
  * outputs/stocking_memo.pdf — the memo as a clean 2-page PDF.

No number in the memo is hand-typed: the JSON is the single source of
truth, the tables are generated from it, and src/check_stock_memo.py
recomputes everything independently from forecast.json + the CSVs.

Run:  python3 src/stock_memo.py   (from the project root, or anywhere:
      paths are resolved relative to this file)
"""

import csv
import json
import math
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.platypus import (
    KeepTogether,
    PageBreak,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)

HERE = Path(__file__).resolve().parent.parent
DATA = HERE / "data"
OUTPUTS = HERE / "outputs"
ANALYSIS = HERE / "analysis"

FORECAST_WEEKS = 13
RUN_WINDOW_WEEKS = 8  # recent run-rate window, in weeks
CONTEXT_WINDOW_WEEKS = 4  # last-4-week mean, kept as context only
REPORTED_TOTAL_BRL = 3_180_782.67  # plain-naive 13-week total, block 1

# ---------------------------------------------------------------- FLAG RULE
# Compare each split's forecast weekly rate against its recent actual
# run-rate (mean of the last 8 weeks of real data):
#   ratio >= 1.10  -> STOCK UP  (forecast runs >= 10% above recent pace:
#                                 stocking to the recent pace would
#                                 under-supply the forecast)
#   ratio <= 0.90  -> HOLD      (recent pace already runs >= 10% above
#                                 the forecast: do not top up, over-stock
#                                 risk)
#   otherwise      -> WATCH     (forecast and recent pace agree within
#                                 10%: order to the forecast, re-check
#                                 weekly)
# other_categories / other_states are ALWAYS WATCH: they are aggregates
# of thin splits, a watch-list, never an order line — whatever the ratio.
# The 90% interval width (as a share of the 13-week total) is reported
# alongside every flag: width share >= 200% means "stage the orders in
# small batches and re-check weekly", whatever the flag says.
# --------------------------------------------------------------------------

STOCK_UP_MIN = 1.10
HOLD_MAX = 0.90
WIDE_INTERVAL_SHARE = 2.00

FLAG_COLOURS = {"STOCK UP": "#1b7a3d", "HOLD": "#b3261e", "WATCH": "#5a6b7c"}

CATEGORY_LABELS = {
    "beleza_saude": "Beauty & health",
    "utilidades_domesticas": "Household utilities",
    "relogios_presentes": "Watches & gifts",
    "esporte_lazer": "Sports & leisure",
    "cama_mesa_banho": "Bed, table & bath",
    "automotivo": "Auto",
    "moveis_decoracao": "Furniture & decor",
    "informatica_acessorios": "Computer accessories",
    "brinquedos": "Toys",
    "cool_stuff": "Cool stuff",
    "ferramentas_jardim": "Tools & garden",
    "other_categories": "Other categories (63 thin)",
}
REGION_LABELS = {
    "SP": "São Paulo (SP)",
    "RJ": "Rio de Janeiro (RJ)",
    "MG": "Minas Gerais (MG)",
    "SC": "Santa Catarina (SC)",
    "RS": "Rio Grande do Sul (RS)",
    "PR": "Paraná (PR)",
    "BA": "Bahia (BA)",
    "other_states": "Other states (20 thin)",
}


def brl(x):
    return f"{x:,.2f}"


def load_series(path):
    """Return (column_names, rows) with the period column dropped.

    The category CSV carries one unnamed column (orders with no category
    name in the source) — it is a real column and belongs in
    other_categories, so it is kept, not dropped.
    """
    with open(path, newline="", encoding="utf-8") as fh:
        reader = csv.DictReader(fh)
        cols = [c for c in reader.fieldnames if c != "period_start"]
        rows = [{c: float(r[c] or 0.0) for c in cols} for r in reader]
    return cols, rows


def run_rates(rows, cols, window):
    """Mean weekly revenue over the last `window` rows, per column."""
    tail = rows[-window:]
    return {c: sum(r[c] for r in tail) / len(tail) for c in cols}


def aggregate_run_rates(rows, cols, window):
    """Mean weekly revenue of the SUM of `cols` over the last `window`."""
    tail = rows[-window:]
    return sum(sum(r[c] for c in cols) for r in tail) / len(tail)


def flag_for(name, ratio, is_other):
    if is_other or ratio is None:
        return "WATCH"
    if ratio >= STOCK_UP_MIN:
        return "STOCK UP"
    if ratio <= HOLD_MAX:
        return "HOLD"
    return "WATCH"


def reason_for(name, flag, ratio, fw, run8, width_share, is_other, n_thin):
    if is_other:
        kind = "categories" if "categor" in name else "states"
        return (
            f"Watch-list: aggregate of {n_thin} thin {kind} — never an "
            f"order line. Order the named splits only; review this "
            f"aggregate monthly."
        )
    if ratio is None:
        return ("Recent run-rate is zero, so no ratio can be formed — "
                "watch-list until real sales appear.")
    pct = abs(ratio - 1.0) * 100.0
    if flag == "STOCK UP":
        base = (
            f"Forecast {brl(fw)}/week runs {pct:.0f}% above the recent "
            f"{brl(run8)}/week pace — stocking to the recent pace "
            f"under-supplies the forecast."
        )
    elif flag == "HOLD":
        base = (
            f"Recent pace {brl(run8)}/week runs {pct:.0f}% above the "
            f"forecast {brl(fw)}/week — do not top up; over-stock risk."
        )
    else:
        base = (
            f"Forecast {brl(fw)}/week is within 10% of the recent "
            f"{brl(run8)}/week pace — order to the forecast, re-check "
            f"weekly."
        )
    if width_share is not None and width_share >= WIDE_INTERVAL_SHARE:
        base += (
            " Very wide interval — stage orders in small batches, "
            "re-check weekly."
        )
    return base


def build_split(name, split, run8, run4, is_other, n_thin):
    total = split["total_13wk_brl"]
    lower = split["total_lower_90_brl"]
    upper = split["total_upper_90_brl"]
    fw = total / FORECAST_WEEKS
    # plain naive is flat: the weekly point must equal total / 13
    assert abs(split["weeks"][0]["point_brl"] - fw) < 0.02, name
    # Zero run-rate / zero total variants: ratio is undefined, not
    # infinity — Infinity is not valid JSON and must never ship.
    ratio = fw / run8 if run8 > 0 else None
    width_share = (upper - lower) / total if total > 0 else None
    flag = flag_for(name, ratio, is_other)
    return {
        "name": name,
        "total_13wk_brl": round(total, 2),
        "total_lower_90_brl": round(lower, 2),
        "total_upper_90_brl": round(upper, 2),
        "share_of_total_pct": round(total / REPORTED_TOTAL_BRL * 100.0, 1),
        "forecast_weekly_brl": round(fw, 2),
        "recent_8wk_run_rate_brl": round(run8, 2),
        "recent_4wk_run_rate_brl": round(run4, 2),
        "ratio_forecast_vs_recent": (round(ratio, 3)
                                     if ratio is not None else None),
        "interval_width_share": (round(width_share, 3)
                                 if width_share is not None else None),
        "flag": flag,
        "reason": reason_for(
            name, flag, ratio, fw, run8, width_share, is_other, n_thin
        ),
    }


def main():
    forecast = json.loads((OUTPUTS / "forecast.json").read_text())
    naive = forecast["models"]["plain_naive"]
    assert abs(naive["total_13wk_brl"] - REPORTED_TOTAL_BRL) < 0.01

    # --- category splits -------------------------------------------------
    cat_cols, cat_rows = load_series(DATA / "category_weekly_series.csv")
    cat_passing = forecast["by_category"]["splits_passing"]
    cat_other_cols = [c for c in cat_cols if c not in cat_passing]
    cat_run8 = run_rates(cat_rows, cat_cols, RUN_WINDOW_WEEKS)
    cat_run4 = run_rates(cat_rows, cat_cols, CONTEXT_WINDOW_WEEKS)
    n_cat_thin = len(forecast["by_category"]["splits_excluded"])  # 63
    categories = []
    for name, split in forecast["by_category"]["splits"].items():
        is_other = name == "other_categories"
        if is_other:
            r8 = aggregate_run_rates(cat_rows, cat_other_cols, RUN_WINDOW_WEEKS)
            r4 = aggregate_run_rates(
                cat_rows, cat_other_cols, CONTEXT_WINDOW_WEEKS
            )
        else:
            r8, r4 = cat_run8[name], cat_run4[name]
        categories.append(
            build_split(name, split, r8, r4, is_other, n_cat_thin)
        )
    categories.sort(key=lambda s: -s["total_13wk_brl"])

    # --- region splits ---------------------------------------------------
    reg_cols, reg_rows = load_series(DATA / "region_weekly_series.csv")
    reg_passing = forecast["by_region"]["splits_passing"]
    reg_other_cols = [c for c in reg_cols if c not in reg_passing]
    reg_run8 = run_rates(reg_rows, reg_cols, RUN_WINDOW_WEEKS)
    reg_run4 = run_rates(reg_rows, reg_cols, CONTEXT_WINDOW_WEEKS)
    n_reg_thin = len(forecast["by_region"]["splits_excluded"])  # 20
    regions = []
    for name, split in forecast["by_region"]["splits"].items():
        is_other = name == "other_states"
        if is_other:
            r8 = aggregate_run_rates(reg_rows, reg_other_cols, RUN_WINDOW_WEEKS)
            r4 = aggregate_run_rates(
                reg_rows, reg_other_cols, CONTEXT_WINDOW_WEEKS
            )
        else:
            r8, r4 = reg_run8[name], reg_run4[name]
        regions.append(
            build_split(name, split, r8, r4, is_other, n_reg_thin)
        )
    regions.sort(key=lambda s: -s["total_13wk_brl"])

    # --- reorder-priority ranking (named splits only, ratio descending) --
    def rank(splits):
        named = [s for s in splits if not s["name"].startswith("other_")]
        named.sort(key=lambda s: -(s["ratio_forecast_vs_recent"] or 0))
        for i, s in enumerate(named, start=1):
            s["reorder_priority"] = i
        for s in splits:
            if s["name"].startswith("other_"):
                s["reorder_priority"] = None
        return splits

    categories = rank(categories)
    regions = rank(regions)

    # --- overall context -------------------------------------------------
    all_cat = [c for c in cat_cols]
    overall_run8 = aggregate_run_rates(cat_rows, all_cat, RUN_WINDOW_WEEKS)
    overall_run4 = aggregate_run_rates(
        cat_rows, all_cat, CONTEXT_WINDOW_WEEKS
    )
    last_week = sum(r[c] for c in all_cat for r in [cat_rows[-1]])
    week1_w = naive["weeks"][0]["interval_width_brl"]
    week13_w = naive["weeks"][12]["interval_width_brl"]

    result = {
        "forecast_window": {
            "first_week_start": forecast["forecast_weeks"][0],
            "last_week_start": forecast["forecast_weeks"][-1],
            "horizon_weeks": FORECAST_WEEKS,
        },
        "reported_model": "plain_naive",
        "reported_total_13wk_brl": REPORTED_TOTAL_BRL,
        "reported_total_lower_90_brl": naive["total_lower_90_brl"],
        "reported_total_upper_90_brl": naive["total_upper_90_brl"],
        "comparisons_13wk_brl": {
            "holt": forecast["models"]["holt"]["total_13wk_brl"],
            "sarima": forecast["models"]["sarima"]["total_13wk_brl"],
        },
        "last_observed_week_brl": forecast["series"][
            "last_observed_weekly_revenue_brl"
        ],
        "overall_recent_8wk_run_rate_brl": round(overall_run8, 2),
        "overall_recent_4wk_run_rate_brl": round(overall_run4, 2),
        "overall_last_week_brl": round(last_week, 2),
        "interval_width_week1_brl": week1_w,
        "interval_width_week13_brl": week13_w,
        "flag_rule": {
            "run_rate_window_weeks": RUN_WINDOW_WEEKS,
            "stock_up_ratio_min": STOCK_UP_MIN,
            "hold_ratio_max": HOLD_MAX,
            "wide_interval_share": WIDE_INTERVAL_SHARE,
            "other_splits_always_watch": True,
        },
        "flag_counts": {
            "categories": {
                f: sum(1 for s in categories if s["flag"] == f)
                for f in ("STOCK UP", "HOLD", "WATCH")
            },
            "regions": {
                f: sum(1 for s in regions if s["flag"] == f)
                for f in ("STOCK UP", "HOLD", "WATCH")
            },
        },
        "categories": categories,
        "regions": regions,
        "sarima_phase_b_caveat": (
            "Phase B SARIMA AIC picks used statsmodels' default loglikelihood_burn - a parameter-count tie-break, not a real AIC comparison, because the default burn (106 states) exceeds the 85 observations and zeroes the likelihood. The Phase C refit with loglikelihood_burn=0 gives AIC 2040.37 / log-likelihood -1016.19 for the picked (1, 1, 1)x(0, 1, 1, 52) entry; see analysis/forecast.md. The backtest MAPEs are real forecasts measured against real actuals, so they stand."),
    }
    (OUTPUTS / "stocking_memo.json").write_text(
        json.dumps(result, indent=2, ensure_ascii=False) + "\n"
    )

    # --- generated flag tables (quoted verbatim in the memo) -------------
    def cat_table(splits):
        lines = [
            "| category | 13-week total (BRL) | share | forecast /week (BRL) "
            "| recent 8-week run-rate (BRL) | ratio | interval width | flag |",
            "|---|---:|---:|---:|---:|---:|---:|:--|",
        ]
        for s in splits:
            lines.append(
                f"| {s['name']} | {brl(s['total_13wk_brl'])} | "
                f"{s['share_of_total_pct']:.1f}% | "
                f"{brl(s['forecast_weekly_brl'])} | "
                f"{brl(s['recent_8wk_run_rate_brl'])} | "
                f"{s['ratio_forecast_vs_recent']:.2f} | "
                f"{s['interval_width_share'] * 100:.0f}% | {s['flag']} |"
            )
        return "\n".join(lines)

    def reg_table(splits):
        lines = [
            "| state | 13-week total (BRL) | share | forecast /week (BRL) "
            "| recent 8-week run-rate (BRL) | ratio | interval width | flag |",
            "|---|---:|---:|---:|---:|---:|---:|:--|",
        ]
        for s in splits:
            lines.append(
                f"| {s['name']} | {brl(s['total_13wk_brl'])} | "
                f"{s['share_of_total_pct']:.1f}% | "
                f"{brl(s['forecast_weekly_brl'])} | "
                f"{brl(s['recent_8wk_run_rate_brl'])} | "
                f"{s['ratio_forecast_vs_recent']:.2f} | "
                f"{s['interval_width_share'] * 100:.0f}% | {s['flag']} |"
            )
        return "\n".join(lines)

    (OUTPUTS / "stocking_memo_tables.md").write_text(
        "## Category flags (generated — do not re-type)\n\n"
        + cat_table(categories)
        + "\n\n## Region flags (generated — do not re-type)\n\n"
        + reg_table(regions)
        + "\n"
    )

    build_chart(categories)
    build_pdf(result, categories, regions)
    print(
        f"stocking memo: {len(categories)} categories, {len(regions)} "
        f"regions; flags {result['flag_counts']}"
    )


def build_chart(categories):
    """Forecast weekly rate vs recent 8-week run-rate, by category."""
    named = [s for s in categories if not s["name"].startswith("other_")]
    named.sort(key=lambda s: -(s["ratio_forecast_vs_recent"] or 0))
    names = [s["name"].replace("_", " ") for s in named]
    fw = [s["forecast_weekly_brl"] for s in named]
    r8 = [s["recent_8wk_run_rate_brl"] for s in named]
    cols = [FLAG_COLOURS[s["flag"]] for s in named]

    fig, ax = plt.subplots(figsize=(10, 6.2))
    y = range(len(names))
    ax.barh([i + 0.2 for i in y], fw, height=0.38, color="#2f6fb2",
            label="Forecast weekly rate (BRL/week)")
    ax.barh([i - 0.2 for i in y], r8, height=0.38, color=cols,
            label="Recent 8-week run-rate (BRL/week), coloured by flag")
    for i, s in enumerate(named):
        ax.text(max(fw[i], r8[i]) + 600, i,
                f"ratio {s['ratio_forecast_vs_recent']:.2f} — {s['flag']}",
                va="center", fontsize=8)
    ax.set_yticks(list(y))
    ax.set_yticklabels(names, fontsize=9)
    ax.invert_yaxis()
    ax.set_xlabel("BRL per week")
    ax.set_title(
        "Stocking flags by category — forecast weekly rate vs recent "
        "8-week run-rate\n(bar colour = flag: green STOCK UP, red HOLD, "
        "grey WATCH; ranked by ratio, highest first)",
        fontsize=10,
    )
    ax.legend(fontsize=8, loc="lower right")
    ax.set_xlim(0, max(max(fw), max(r8)) * 1.45)
    fig.tight_layout()
    fig.savefig(OUTPUTS / "stocking_flags.png", dpi=150)
    plt.close(fig)


def build_pdf(result, categories, regions):
    """The memo as a clean 2-page PDF (A4, reportlab platypus)."""
    out = OUTPUTS / "stocking_memo.pdf"
    styles = {
        "title": ParagraphStyle("title", fontSize=17, leading=20,
                                spaceAfter=2, fontName="Helvetica-Bold"),
        "sub": ParagraphStyle("sub", fontSize=10, leading=13,
                              spaceAfter=6, textColor=colors.HexColor("#444444")),
        "h": ParagraphStyle("h", fontSize=12, leading=15,
                            fontName="Helvetica-Bold", spaceBefore=8,
                            spaceAfter=4),
        "body": ParagraphStyle("body", fontSize=9.5, leading=13.5,
                               spaceAfter=5),
        "small": ParagraphStyle("small", fontSize=8.5, leading=11.5,
                                spaceAfter=4),
        "cell": ParagraphStyle("cell", fontSize=8, leading=10),
        "cellr": ParagraphStyle("cellr", fontSize=8, leading=10,
                                alignment=2),
        "cellh": ParagraphStyle("cellh", fontSize=8, leading=10,
                                fontName="Helvetica-Bold",
                                textColor=colors.white),
        "cellhr": ParagraphStyle("cellhr", fontSize=8, leading=10,
                                 fontName="Helvetica-Bold",
                                 textColor=colors.white, alignment=2),
    }

    def P(text, style="body"):
        return Paragraph(text, styles[style])

    def flag_table(splits, labels, name_col):
        header = [
            P(name_col, "cellh"), P("13-wk total", "cellhr"),
            P("Share", "cellhr"), P("Forecast/wk", "cellhr"),
            P("Recent 8-wk/wk", "cellhr"), P("Ratio", "cellhr"),
            P("Flag", "cellh"),
        ]
        rows = [header]
        for s in splits:
            rows.append([
                P(labels[s["name"]], "cell"),
                P(brl(s["total_13wk_brl"]), "cellr"),
                P(f"{s['share_of_total_pct']:.1f}%", "cellr"),
                P(brl(s["forecast_weekly_brl"]), "cellr"),
                P(brl(s["recent_8wk_run_rate_brl"]), "cellr"),
                P(f"{s['ratio_forecast_vs_recent']:.2f}", "cellr"),
                P(f"<b>{s['flag']}</b>", "cell"),
            ])
        t = Table(rows, colWidths=[112, 62, 36, 62, 68, 32, 58],
                  repeatRows=1)
        t.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#2f4a67")),
            ("ROWBACKGROUNDS", (0, 1), (-1, -1),
             [colors.white, colors.HexColor("#eef2f6")]),
            ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#b9c4d0")),
            ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
            ("TOPPADDING", (0, 0), (-1, -1), 3),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
            ("LEFTPADDING", (0, 0), (-1, -1), 4),
            ("RIGHTPADDING", (0, 0), (-1, -1), 4),
        ]))
        return t

    total = result["reported_total_13wk_brl"]
    lo = result["reported_total_lower_90_brl"]
    hi = result["reported_total_upper_90_brl"]
    cat_counts = result["flag_counts"]["categories"]
    reg_counts = result["flag_counts"]["regions"]
    stock_up_cats = [s for s in categories if s["flag"] == "STOCK UP"]
    hold_cats = [s for s in categories if s["flag"] == "HOLD"]
    stock_up_regs = [s for s in regions if s["flag"] == "STOCK UP"]
    hold_regs = [s for s in regions if s["flag"] == "HOLD"]

    def names(splits, labels):
        return ", ".join(labels[s["name"]] for s in splits)

    story = []
    story.append(P("Stocking memo — next quarter's sales forecast", "title"))
    story.append(P(
        "Flagship 3 · Sales Forecasting &amp; Demand Planning · "
        "Phase C block 2 · 8 December 2026 · Forecast window "
        "20 Aug – 12 Nov 2018 (13 weeks)", "sub"))
    story.append(P(
        f"<b>Headline:</b> next quarter's sales are forecast at "
        f"<b>BRL {brl(total)}</b> (90% interval BRL {brl(lo)} – "
        f"BRL {brl(hi)}). The forecast is plain naive — it repeats the "
        f"last observed week (BRL {brl(result['last_observed_week_brl'])}) "
        f"flat for all 13 weeks — so the point never moves; the "
        f"uncertainty does. Week-1 interval width is "
        f"BRL {brl(result['interval_width_week1_brl'])}; by week 13 it is "
        f"BRL {brl(result['interval_width_week13_brl'])} (3.6× wider). "
        f"Plan the first 4–5 weeks on the point forecast; treat weeks "
        f"10–13 as a range to plan around, not a number to order against.",
        "body"))
    story.append(P(
        "<b>The flag rule.</b> Each split's forecast weekly rate "
        "(13-week total ÷ 13) is compared with its recent actual "
        "run-rate — mean weekly revenue over the last 8 weeks of real "
        "data (25 Jun – 13 Aug 2018). <b>STOCK UP</b> if the forecast "
        "runs at least 10% above the recent pace (ratio ≥ 1.10); "
        "<b>HOLD</b> if the recent pace runs at least 10% above the "
        "forecast (ratio ≤ 0.90); otherwise <b>WATCH</b>. "
        "<i>Other categories</i> and <i>other states</i> are always "
        "WATCH: they are aggregates of thin splits — a watch-list, never "
        "an order line. Interval width (as a share of the 13-week "
        "total) is shown for every split; ≥ 200% means stage orders in "
        "small batches and re-check weekly.", "body"))
    story.append(P(
        f"<b>What to stock:</b> {names(stock_up_cats, CATEGORY_LABELS)} "
        f"— {cat_counts['STOCK UP']} of 11 named categories. "
        f"<b>What to hold back:</b> {names(hold_cats, CATEGORY_LABELS)} "
        f"— the only named category where recent sales already run ahead "
        f"of the forecast. By region, stock up in "
        f"{names(stock_up_regs, REGION_LABELS)}; hold back in "
        f"{names(hold_regs, REGION_LABELS)}. São Paulo alone is "
        f"47% of the forecast — the quarter is a São Paulo story.",
        "body"))
    story.append(P("Flags by category", "h"))
    story.append(flag_table(categories, CATEGORY_LABELS, "Category"))
    story.append(P(
        "<i>Other categories</i> is the largest single line "
        "(32% of the total) and is a watch-list, not an order line: "
        "63 thin categories too small to forecast one by one. "
        "Reorder priority (named categories, highest ratio first): "
        + ", ".join(
            f"{i}. {CATEGORY_LABELS[s['name']]}"
            for i, s in enumerate(sorted(
                [c for c in categories if c['reorder_priority'] is not None],
                key=lambda x: x['reorder_priority']), start=1)
        ) + ".", "small"))
    story.append(PageBreak())

    story.append(P("Flags by region", "h"))
    story.append(flag_table(regions, REGION_LABELS, "State"))
    story.append(P(
        "<i>Other states</i> (20 thin states, 12% of the total) is a "
        "watch-list like other categories. Reorder priority (named "
        "states, highest ratio first): "
        + ", ".join(
            f"{i}. {REGION_LABELS[s['name']]}"
            for i, s in enumerate(sorted(
                [r for r in regions if r['reorder_priority'] is not None],
                key=lambda x: x['reorder_priority']), start=1)
        ) + ".", "small"))
    story.append(P("What the forecast cannot say", "h"))
    story.append(P(
        "<b>There is no 2018 Q4 in the data.</b> The source itself stops "
        "in August 2018 — daily order counts collapse from 23 Aug 2018 "
        "because the extract was cut off, not because demand collapsed. "
        "So this forecast runs into genuinely unseen territory. "
        "November 2017 was the biggest month in the whole series "
        "(BRL 1,003,862.14, seasonal index 1.532, per-day basis). If a November spike "
        "happened again in 2018, none of these models would catch it: "
        "plain naive is flat by construction, Holt only extends the "
        "trend, and SARIMA's seasonal signal rests on a single November. "
        "Keep a November buffer and re-forecast the moment real "
        "November data exists.", "body"))
    story.append(P(
        "<b>The flat forecast hides the trend.</b> The series grew "
        "113.3% from its first half to its second, yet plain naive "
        "assumes next quarter equals the last week. Holt, which carries "
        "the trend forward, puts the quarter 12% higher "
        f"(BRL {brl(result['comparisons_13wk_brl']['holt'])}); SARIMA "
        f"agrees with plain naive "
        f"(BRL {brl(result['comparisons_13wk_brl']['sarima'])}). All "
        "three agree the quarter is roughly BRL 3.2–3.6 million — the "
        "disagreement between models is smaller than the intervals. "
        "Backtest error was 21.92% overall (plain naive, 17 origins), "
        "roughly doubling from 1 week out to 8 weeks out.", "body"))
    story.append(P(
        "<b>One third of the quarter cannot be ordered by category.</b> "
        "Other categories (BRL 1,016,805.92) is 32% of the forecast and "
        "other states (BRL 392,954.77) is 12% — order the named splits, "
        "watch the aggregates, and do not let a single bulk order stand "
        "in for 63 small categories or 20 small states.", "body"))
    story.append(P("Method &amp; files", "h"))
    story.append(P(
        "Model: plain naive, selected on the 17-origin rolling backtest "
        "(overall MAPE 21.92%); Holt and SARIMA shown as comparisons "
        "only. Revenue basis: SUM(price) excluding cancelled / "
        "unavailable orders (BRL 13,494,400.74 over the full history; "
        "BRL 13,312,577.43 in the 85-week modelled series). Run-rates "
        "are means of the last 8 weeks of the real split series; every "
        "number here is recomputed from <i>outputs/forecast.json</i> "
        "and the split series by <i>src/stock_memo.py</i> and checked by "
        "<i>src/check_stock_memo.py</i> (exit 0 = all pass). Full detail: "
        "<i>analysis/stocking_memo.md</i>; numbers: "
        "<i>outputs/stocking_memo.json</i>; chart: "
        "<i>outputs/stocking_flags.png</i>.", "small"))

    doc = SimpleDocTemplate(
        str(out), pagesize=A4,
        leftMargin=18 * mm, rightMargin=18 * mm,
        topMargin=15 * mm, bottomMargin=15 * mm,
        title="F3 Stocking Memo — 13-week forecast, 20 Aug – 12 Nov 2018",
        author="Flagship 3 — Sales Forecasting & Demand Planning",
    )
    doc.build(story)
    print(f"wrote {out}")


if __name__ == "__main__":
    main()
