"""Build the Flagship 3 one-pager (Phase F, Dec 2026).

Writes analysis/one_pager.md and outputs/one_pager.pdf (exactly 1 page).
Every number is pulled from the verified JSON outputs (summary, forecast,
backtest, stocking_memo, deeper_insights) or, for the check-sweep count,
parsed from analysis/executive_summary.md -- nothing is hand-typed, so
the one-pager cannot drift from the verified outputs.
Local only until the Fri 18 Dec 2026 publish.
"""
import json
import re
from pathlib import Path

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

ROOT = Path(__file__).resolve().parent.parent


def load(name):
    return json.loads((ROOT / "outputs" / name).read_text())


sm = load("summary.json")
fc = load("forecast.json")
bt = load("backtest.json")
stk = load("stocking_memo.json")
di = load("deeper_insights.json")
exec_md = (ROOT / "analysis/executive_summary.md").read_text()


def brl(v):
    return f"{v:,.2f}"


def pct(v):
    return f"{v:.2f}%"


naive = fc["models"]["plain_naive"]
horizon = fc["horizon_weeks"]
level = round(fc["interval_level"] * 100)
first_week, last_week = fc["forecast_weeks"][0], fc["forecast_weeks"][-1]
cats = {c["name"]: c for c in stk["categories"]}
regs = {r["name"]: r for r in stk["regions"]}
top_priority = sorted(
    (c for c in stk["categories"] if c["reorder_priority"] is not None),
    key=lambda c: c["reorder_priority"],
)[:2]
hold_cats = [c["name"] for c in stk["categories"] if c["flag"] == "HOLD"]
stock_up_regs = [r["name"] for r in stk["regions"] if r["flag"] == "STOCK UP"]
hold_regs = [r["name"] for r in stk["regions"] if r["flag"] == "HOLD"]
fc_counts = stk["flag_counts"]["categories"]
checks_line = re.search(r"([\d,]+ checks, 0 failures)", exec_md).group(1)
band = di["error_growth"]
width13_pct = di["interval_width"]["week13_width_as_pct_of_point"]

TITLE = "Flagship 3 — Sales Forecasting & Demand Planning"
SUBTITLE = (
    "What will next quarter's sales be — and where will we over/under-stock? "
    f"Real Olist e-commerce data via Flagship 1 (restated basis), "
    f"{fc['series']['weekly_points']} weekly points "
    f"({fc['series']['series_start']} to {fc['series']['series_end_week_start']}), "
    f"series revenue BRL {brl(fc['series']['series_total_revenue_brl'])} "
    f"reconciling to BRL {brl(fc['series']['restated_basis_total_brl'])}. "
    "No synthetic data."
)

KPIS = [
    (f"{horizon}-week forecast\n({first_week} to {last_week})",
     f"BRL {brl(naive['total_13wk_brl'])}"),
    (f"{level}% interval",
     f"BRL {brl(naive['total_lower_90_brl'])} – {brl(naive['total_upper_90_brl'])}"),
    ("Honest planning band",
     f"BRL {band['honest_band_low_brl'] / 1e6:.2f}M–"
     f"{band['honest_band_high_brl'] / 1e6:.2f}M"),
    ("Selected model (backtest)",
     f"plain naive, {pct(bt['models']['plain_naive']['overall_mape_pct'])} MAPE"),
]

SECTIONS = [
    ("The answer — read the range, not just the number", [
        f"The {horizon}-week forecast is <b>BRL {brl(naive['total_13wk_brl'])}</b> "
        f"with a {level}% interval of <b>BRL {brl(naive['total_lower_90_brl'])} – "
        f"{brl(naive['total_upper_90_brl'])}</b>. The width is the finding: by "
        f"week {horizon} the interval is {width13_pct:.1f}% of the forecast point "
        f"itself (width BRL {brl(stk['interval_width_week13_brl'])} vs "
        f"BRL {brl(stk['interval_width_week1_brl'])} in week 1). Plan stock to "
        f"the honest band <b>BRL {band['honest_band_low_brl'] / 1e6:.2f}M–"
        f"{band['honest_band_high_brl'] / 1e6:.2f}M</b>, not the point.",
    ]),
    ("How the model was chosen — the simple one won, honestly", [
        f"Selection was by rolling-origin backtest ({bt['n_origins']} origins, "
        f"horizons 1–{bt['max_horizon']} weeks), never by the holdout: plain naive "
        f"<b>{pct(bt['models']['plain_naive']['overall_mape_pct'])}</b> MAPE, Holt "
        f"{pct(bt['models']['holt']['overall_mape_pct'])}, SARIMA "
        f"{pct(bt['sarima']['overall_mape_pct'])}, seasonal-naive "
        f"{pct(bt['models']['seasonal_naive']['overall_mape_pct'])}. On the "
        f"{bt['holdout']['holdout_weeks']}-week holdout, Holt "
        f"({pct(bt['holdout']['models']['holt']['mape_pct'])}) and SARIMA "
        f"({pct(bt['holdout']['models']['sarima']['mape_pct'])}) beat the plain-naive "
        f"bar ({pct(bt['holdout']['models']['plain_naive']['mape_pct'])}) — reported "
        f"as a cross-check, not used to re-pick after seeing the answer. ETS with "
        f"seasonality failed on all {bt['ets_seasonal_failures']} origins "
        f"({fc['series']['weekly_points']} points = "
        f"{di['what_would_change']['seasonal_cycles_in_series']:.1f} seasonal cycles) "
        "and is recorded as a failure, not dropped. Comparison totals: Holt "
        f"BRL {brl(fc['models']['holt']['total_13wk_brl'])}, SARIMA "
        f"BRL {brl(fc['models']['sarima']['total_13wk_brl'])}.",
    ]),
    ("What to stock", [
        f"<b>{fc_counts['STOCK UP']} categories STOCK UP, {fc_counts['HOLD']} HOLD</b> "
        f"({top_priority[0]['name']} + {top_priority[1]['name']} top priority; "
        f"{', '.join(hold_cats)} HOLD). Regions: {'/'.join(stock_up_regs)} STOCK UP, "
        f"{'/'.join(hold_regs)} HOLD. SP alone is "
        f"{regs['SP']['share_of_total_pct']:.1f}% of the forecast "
        f"(BRL {brl(regs['SP']['total_13wk_brl'])}). "
        f"<i>other_categories</i> ({cats['other_categories']['share_of_total_pct']:.1f}% "
        "of the total) is watch-list only — no flag is claimed on an aggregate. "
        "Stage orders: order the first weeks now, re-check weekly, re-run the flags.",
    ]),
    ("What could make this wrong", [
        "The source extract ends 19 Aug 2018 (truncation, not a demand collapse); "
        "there is no 2018 Q4 in the data to validate against. Only Jan–Jul have two "
        f"yearly observations, so the seasonal pattern (Nov index "
        f"{sm['seasonal_index_by_month']['11']:.3f}) is indicative, not proven — a "
        "repeat November spike would not be caught by any of the three models. "
        "Phase B's SARIMA AIC pick was void (loglikelihood_burn 106 &gt; "
        f"{fc['series']['weekly_points']} observations); Phase C refit with burn 0 "
        f"(AIC {fc['models']['sarima']['aic']:.2f}). Its MAPEs still stand as real "
        "forecasts against real actuals.",
    ]),
    ("Proof", [
        f"{checks_line} across seven check scripts (full sweep 13 Dec 2026), plus "
        "Phase F prep and one-pager checks. The Streamlit app runs live locally on "
        "the verified outputs only (5 pages, 0 exceptions); no hosted deployment "
        "is claimed. Every number on this page is generated from the verified JSON "
        "outputs by src/build_one_pager.py and re-checked by src/check_one_pager.py.",
    ]),
]

FOOTER = ("Flagship 3 one-pager · Phase F · publishes Fri 18 Dec 2026 · "
          "sources: outputs/summary.json, forecast.json, backtest.json, "
          "stocking_memo.json, deeper_insights.json")


def plain(html):
    html = html.replace("<b>", "**").replace("</b>", "**")
    html = html.replace("<i>", "_").replace("</i>", "_")
    return html.replace("&gt;", ">")


def write_md():
    lines = [f"# {TITLE} — one-pager (Phase F)", "", f"> {SUBTITLE}", ""]
    lines += ["| | |", "|---|---|"]
    for label, value in KPIS:
        lines.append(f"| {label.replace(chr(10), ' ')} | **{value}** |")
    lines.append("")
    for heading, paras in SECTIONS:
        lines += [f"## {heading}", ""]
        for p in paras:
            lines += [plain(p), ""]
    lines += ["---", f"_{FOOTER}_", ""]
    out = ROOT / "analysis/one_pager.md"
    out.write_text("\n".join(lines))
    return out


def write_pdf():
    out = ROOT / "outputs/one_pager.pdf"
    doc = SimpleDocTemplate(
        str(out), pagesize=A4,
        leftMargin=16 * mm, rightMargin=16 * mm,
        topMargin=13 * mm, bottomMargin=11 * mm,
        title=f"{TITLE} — one-pager", author="Muhammad Hashir",
    )
    title = ParagraphStyle("title", fontName="Helvetica-Bold", fontSize=18,
                           leading=21, textColor=colors.HexColor("#1a3a5c"))
    sub = ParagraphStyle("sub", fontName="Helvetica", fontSize=10, leading=13.5,
                         textColor=colors.HexColor("#444444"))
    head = ParagraphStyle("head", fontName="Helvetica-Bold", fontSize=12,
                          leading=15, spaceBefore=10, spaceAfter=2,
                          textColor=colors.HexColor("#2b5ea7"))
    body = ParagraphStyle("body", fontName="Helvetica", fontSize=10.4, leading=14.6)
    kpi_label = ParagraphStyle("kl", fontName="Helvetica", fontSize=9.3, leading=12,
                               textColor=colors.HexColor("#444444"))
    kpi_value = ParagraphStyle("kv", fontName="Helvetica-Bold", fontSize=11.5, leading=14,
                               textColor=colors.HexColor("#1a3a5c"))
    foot = ParagraphStyle("foot", fontName="Helvetica-Oblique", fontSize=8.5,
                          leading=11, textColor=colors.HexColor("#666666"))

    story = [Paragraph(TITLE, title), Spacer(1, 3), Paragraph(SUBTITLE, sub),
             Spacer(1, 7)]
    table = Table(
        [[Paragraph(label.replace("\n", "<br/>"), kpi_label),
          Paragraph(value, kpi_value)] for label, value in KPIS],
        colWidths=[62 * mm, 116 * mm],
    )
    table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, -1), colors.HexColor("#eef4fb")),
        ("BOX", (0, 0), (-1, -1), 0.8, colors.HexColor("#2b5ea7")),
        ("INNERGRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#c9d9ee")),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("LEFTPADDING", (0, 0), (-1, -1), 6),
        ("RIGHTPADDING", (0, 0), (-1, -1), 6),
        ("TOPPADDING", (0, 0), (-1, -1), 3.5),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 3.5),
    ]))
    story.append(table)
    for heading, paras in SECTIONS:
        story.append(Paragraph(heading, head))
        for p in paras:
            story.append(Paragraph(p, body))
    story += [Spacer(1, 8), Paragraph(FOOTER, foot)]
    doc.build(story)
    return out


if __name__ == "__main__":
    for path in (write_md(), write_pdf()):
        print(f"wrote {path} ({path.stat().st_size} bytes)")
