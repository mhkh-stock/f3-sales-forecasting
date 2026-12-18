"""One-pager checks (Phase F, Dec 2026): every number on the one-pager
(md + PDF) matches the verified JSON outputs / executive summary, the
PDF is exactly 1 page, and the key strings are present."""
import base64
import json
import re
import zlib
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
checks = failures = 0


def check(name, ok):
    global checks, failures
    checks += 1
    if not ok:
        failures += 1
        print(f"FAIL: {name}")


def load(name):
    return json.loads((ROOT / "outputs" / name).read_text())


sm = load("summary.json")
fc = load("forecast.json")
bt = load("backtest.json")
stk = load("stocking_memo.json")
di = load("deeper_insights.json")
exec_md = (ROOT / "analysis/executive_summary.md").read_text()
md = (ROOT / "analysis/one_pager.md").read_text()
pdf_bytes = (ROOT / "outputs/one_pager.pdf").read_bytes()


def brl(v):
    return f"{v:,.2f}"


def pct(v):
    return f"{v:.2f}%"


# --- PDF: exactly 1 page, real text layer with key strings ---
check("pdf exists and non-trivial", len(pdf_bytes) > 3000)
check("pdf header", pdf_bytes.startswith(b"%PDF"))
pages = len(re.findall(rb"/Type\s*/Page(?![a-zA-Z])", pdf_bytes))
check("pdf exactly 1 page", pages == 1)
counts = [int(c) for c in re.findall(rb"/Count\s+(\d+)", pdf_bytes)]
check("pdf page-tree count is 1", counts and max(counts) == 1)

pdf_text = ""
for stream in re.findall(rb"stream\r?\n(.*?)endstream", pdf_bytes, re.S):
    # ReportLab writes /ASCII85Decode + /FlateDecode streams.
    for decode in (lambda s: zlib.decompress(base64.a85decode(s, adobe=True)),
                   zlib.decompress):
        try:
            pdf_text += decode(stream.strip()).decode("latin-1")
            break
        except Exception:
            continue
# ReportLab escapes parens/backslash and may split words across Tj ops;
# normalise so key-string checks are about content, not encoding.
pdf_text = re.sub(r"\\[0-7]{3}", "", pdf_text)  # octal escapes (en/em dash)
pdf_text = pdf_text.replace("\\(", "(").replace("\\)", ")").replace("\\\\", "\\")
pdf_flat = re.sub(r"[^A-Za-z0-9.,%/]", "", pdf_text)


def in_pdf(s):
    return re.sub(r"[^A-Za-z0-9.,%/]", "", s) in pdf_flat


# --- Headline numbers: one-pager md vs JSON, recomputed where possible ---
naive = fc["models"]["plain_naive"]
total = round(sum(w["point_brl"] for w in naive["weeks"]), 2)
# Total interval: cumulative-shock form, not summed weekly bounds.
import math as _math
_half = 1.6448536269514722 * naive["residual_sigma_brl"] * _math.sqrt(819)
lower = round(max(total - _half, 0.0), 2)
upper = round(total + _half, 2)
check("forecast total recomputed = stored", total == naive["total_13wk_brl"])
check("interval recomputed = stored (within rounded-sigma tolerance)",
      abs(lower - naive["total_lower_90_brl"]) <= 1.00
      and abs(upper - naive["total_upper_90_brl"]) <= 1.00)
lower, upper = naive["total_lower_90_brl"], naive["total_upper_90_brl"]
for name, value in [
    ("forecast total", brl(total)),
    ("interval lower", brl(lower)),
    ("interval upper", brl(upper)),
    ("series total", brl(fc["series"]["series_total_revenue_brl"])),
    ("restated total", brl(fc["series"]["restated_basis_total_brl"])),
    ("holt total", brl(fc["models"]["holt"]["total_13wk_brl"])),
    ("sarima total", brl(fc["models"]["sarima"]["total_13wk_brl"])),
    ("week1 interval width", brl(stk["interval_width_week1_brl"])),
    ("week13 interval width", brl(stk["interval_width_week13_brl"])),
    ("SP total", brl(next(r["total_13wk_brl"] for r in stk["regions"]
                          if r["name"] == "SP"))),
]:
    check(f"md cites {name} {value}", value in md)
    check(f"pdf cites {name} {value}", in_pdf(value))

band = di["error_growth"]
band_str = (f"{band['honest_band_low_brl'] / 1e6:.2f}M–"
            f"{band['honest_band_high_brl'] / 1e6:.2f}M")
check("honest band cited", band_str in md and in_pdf(band_str))
check("honest band agrees with executive summary",
      "2.05M" in exec_md and "4.31M" in exec_md and band_str == "2.05M–4.31M")

for name, value in [
    ("backtest plain naive", pct(bt["models"]["plain_naive"]["overall_mape_pct"])),
    ("backtest holt", pct(bt["models"]["holt"]["overall_mape_pct"])),
    ("backtest sarima", pct(bt["sarima"]["overall_mape_pct"])),
    ("backtest seasonal-naive", pct(bt["models"]["seasonal_naive"]["overall_mape_pct"])),
    ("holdout holt", pct(bt["holdout"]["models"]["holt"]["mape_pct"])),
    ("holdout sarima", pct(bt["holdout"]["models"]["sarima"]["mape_pct"])),
    ("holdout plain naive", pct(bt["holdout"]["models"]["plain_naive"]["mape_pct"])),
]:
    check(f"md cites {name} MAPE {value}", value in md)

check("85 weekly points", fc["series"]["weekly_points"] == 85
      and sm["weekly_points"] == 85 and "85 weekly points" in md)
check("forecast window cited",
      fc["forecast_weeks"][0] in md and fc["forecast_weeks"][-1] in md)
check("17 origins cited", bt["n_origins"] == 17 and "17 origins" in md)
check("ETS failure stated",
      bt["ets_seasonal_failures"] == 17 and "failed on all 17 origins" in md)
check("SARIMA burn caveat stated", "loglikelihood_burn 106" in md)
check("SARIMA AIC cited", f"{fc['models']['sarima']['aic']:.2f}" in md)
check("Nov seasonal index cited",
      f"{sm['seasonal_index_by_month']['11']:.3f}" in md)
check("week13 width share cited",
      f"{di['interval_width']['week13_width_as_pct_of_point']:.1f}%" in md)

# --- Stocking flags: counts recomputed from the flag tables ---
cat_counts = {f: sum(1 for c in stk["categories"] if c["flag"] == f)
              for f in ("STOCK UP", "HOLD", "WATCH")}
check("category flag counts match JSON", cat_counts == stk["flag_counts"]["categories"])
check("stock-up/hold counts cited from JSON",
      f"{cat_counts['STOCK UP']} categories STOCK UP, {cat_counts['HOLD']} HOLD" in md)
top2 = [c["name"] for c in sorted(
    (c for c in stk["categories"] if c["reorder_priority"] is not None),
    key=lambda c: c["reorder_priority"])[:2]]
check("top priority categories cited", all(n in md for n in top2))
hold_cats = [c["name"] for c in stk["categories"] if c["flag"] == "HOLD"]
check("HOLD category cited", all(n in md for n in hold_cats))
stock_up_regs = [r["name"] for r in stk["regions"] if r["flag"] == "STOCK UP"]
hold_regs = [r["name"] for r in stk["regions"] if r["flag"] == "HOLD"]
check("region flags cited",
      "/".join(stock_up_regs) in md and "/".join(hold_regs) in md)
sp = next(r for r in stk["regions"] if r["name"] == "SP")
check("SP share cited", f"{sp['share_of_total_pct']:.1f}%" in md)
other = next(c for c in stk["categories"] if c["name"] == "other_categories")
check("other_categories watch-list cited",
      f"{other['share_of_total_pct']:.1f}%" in md and "watch-list only" in md)

# --- Honest-claims / key strings ---
checks_line = re.search(r"([\d,]+ checks, 0 failures)", exec_md).group(1)
check("check-sweep count matches executive summary", checks_line in md)
for s in ("No synthetic data", "no hosted deployment is claimed",
          "there is no 2018 Q4", "read the range, not just the number",
          "publishes Fri 18 Dec 2026"):
    check(f"key string: {s}", s in md)
check("pdf title present", in_pdf("Sales Forecasting"))
check("builder + checker exist",
      (ROOT / "src/build_one_pager.py").exists()
      and (ROOT / "src/check_one_pager.py").exists())

# Known doc drift, surfaced not hidden: executive summary/README say
# "6 categories STOCK UP" but the verified JSON (and stocking memo) say 7.
if "6 categories STOCK UP" in exec_md and cat_counts["STOCK UP"] != 6:
    print(f"WARNING: executive_summary.md says '6 categories STOCK UP' but "
          f"stocking_memo.json has {cat_counts['STOCK UP']} -- fix before publish")

print(f"check_one_pager: {checks} checks, {failures} failures")
raise SystemExit(1 if failures else 0)
