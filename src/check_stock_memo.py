#!/usr/bin/env python3
"""F3 Phase C (block 2) checks — the stocking memo, never trusted.

Independently recomputes the flags from outputs/forecast.json and the
split series CSVs with plain csv/json — no reuse of src/stock_memo.py —
and verifies:
  * category and region split totals sum to the reported 13-week total
    (BRL 3,180,782.67) within BRL 0.10;
  * no negative quantities anywhere in the memo JSON;
  * forecast weekly rate = 13-week total / 13 = the split's first
    weekly point (plain naive is flat);
  * run-rates recomputed from the CSVs (last 8 weeks; the `other_*`
    aggregates sum every non-passing column, including the unnamed
    no-category column);
  * ratios and flags recomputed from the stated rule (STOCK UP >= 1.10,
    HOLD <= 0.90, else WATCH; other_* always WATCH);
  * reasons quote the split's own forecast weekly rate and run-rate;
  * reorder-priority ranking follows ratio descending over the named
    splits only, 1..N contiguous, with no rank on the watch-lists;
  * flag counts and shares (SP 47.0%, other_categories 32.0%) as stated;
  * prediction intervals widen with horizon for the reported model,
    and the memo quotes the week-1 and week-13 widths;
  * analysis/stocking_memo.md quotes the same headline numbers and
    the same flag tables as the JSON (tables parsed, not eyeballed);
  * outputs/stocking_memo_tables.md matches the memo's tables;
  * the PDF is a real 2-page PDF and the chart is a real PNG.

A self-count assertion at the end makes the reported check count
reproducible: EXPECTED_CHECKS is the number of check() calls this
script makes, and the run fails if the count ever drifts.

Run:  python3 src/check_stock_memo.py   (exit code 0 = all pass)
"""
import csv
import json
import math
import re
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent.parent
DATA = HERE / "data"
ANALYSIS = HERE / "analysis"
OUTPUTS = HERE / "outputs"

RESULTS = []
TOL_BRL = 0.10
TOL_RATIO = 0.002
EXPECTED_CHECKS = 241  # asserted at the end; update if checks are added


def check(name, ok, detail=""):
    RESULTS.append((name, bool(ok), detail))
    print(f"{'PASS' if ok else 'FAIL'}  {name}" + (f"  — {detail}" if detail else ""))


def brl(x):
    return f"{x:,.2f}"


def parse_money(text):
    return float(text.replace(",", "").replace("%", "").strip())


def load_series(path):
    with open(path, newline="", encoding="utf-8") as fh:
        reader = csv.DictReader(fh)
        cols = [c for c in reader.fieldnames if c != "period_start"]
        rows = [{c: float(r[c] or 0.0) for c in cols} for r in reader]
    return cols, rows


def parse_memo_tables(text):
    """Return {category: [rows], region: [rows]} from markdown tables.

    A row is a dict of the table's columns, parsed from the markdown.
    The table is identified by its header row (| category | ... or
    | state | ...), so this works for both the memo and the generated
    tables file, whatever their section headings say.
    """
    tables = {"category": [], "region": []}
    current = None
    for line in text.splitlines():
        if not line.startswith("|"):
            continue
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        if "---" in cells[0]:
            continue
        if cells[0] == "category":
            current = "category"
            continue
        if cells[0] == "state":
            current = "region"
            continue
        if current is None:
            continue
        tables[current].append({
            "name": cells[0],
            "total": parse_money(cells[1]),
            "share": parse_money(cells[2]),
            "forecast_weekly": parse_money(cells[3]),
            "run8": parse_money(cells[4]),
            "ratio": float(cells[5]),
            "width_pct": parse_money(cells[6]),
            "flag": cells[7],
        })
    return tables


def main():
    forecast = json.loads((OUTPUTS / "forecast.json").read_text())
    memo_json = json.loads((OUTPUTS / "stocking_memo.json").read_text())
    memo_text = (ANALYSIS / "stocking_memo.md").read_text()
    tables_text = (OUTPUTS / "stocking_memo_tables.md").read_text()
    naive = forecast["models"]["plain_naive"]
    reported = naive["total_13wk_brl"]

    # --- headline totals -------------------------------------------------
    check("reported total is BRL 3,180,782.67",
          abs(reported - 3_180_782.67) < 0.01, brl(reported))
    check("memo JSON reported total matches forecast.json",
          abs(memo_json["reported_total_13wk_brl"] - reported) < 0.01)

    cat_sum = sum(s["total_13wk_brl"] for s in memo_json["categories"])
    reg_sum = sum(s["total_13wk_brl"] for s in memo_json["regions"])
    check("category split totals sum to reported total",
          abs(cat_sum - reported) < TOL_BRL, brl(cat_sum))
    check("region split totals sum to reported total",
          abs(reg_sum - reported) < TOL_BRL, brl(reg_sum))

    # --- independent run-rates from the CSVs -----------------------------
    cat_cols, cat_rows = load_series(DATA / "category_weekly_series.csv")
    reg_cols, reg_rows = load_series(DATA / "region_weekly_series.csv")
    cat_passing = set(forecast["by_category"]["splits_passing"])
    reg_passing = set(forecast["by_region"]["splits_passing"])
    cat_other = [c for c in cat_cols if c not in cat_passing]
    reg_other = [c for c in reg_cols if c not in reg_passing]
    check("other_categories aggregates 63 columns (62 named + 1 unnamed)",
          len(cat_other) == 63, f"{len(cat_other)} columns")
    check("other_states aggregates 20 columns",
          len(reg_other) == 20, f"{len(reg_other)} columns")

    def run_rate(rows, cols, window=8):
        tail = rows[-window:]
        return {c: sum(r[c] for r in tail) / len(tail) for c in cols}

    def agg_rate(rows, cols, window=8):
        tail = rows[-window:]
        return sum(sum(r[c] for c in cols) for r in tail) / len(tail)

    cat_r8 = run_rate(cat_rows, cat_cols)
    reg_r8 = run_rate(reg_rows, reg_cols)
    cat_r4 = run_rate(cat_rows, cat_cols, 4)
    reg_r4 = run_rate(reg_rows, reg_cols, 4)

    # overall context figures, recomputed from the category CSV
    all_cat = cat_cols
    overall_r8 = agg_rate(cat_rows, all_cat)
    overall_r4 = agg_rate(cat_rows, all_cat, 4)
    overall_last = sum(cat_rows[-1][c] for c in all_cat)
    check("overall 8-week run-rate recomputes",
          abs(memo_json["overall_recent_8wk_run_rate_brl"] - overall_r8) < TOL_BRL,
          brl(overall_r8))
    check("overall 4-week run-rate recomputes",
          abs(memo_json["overall_recent_4wk_run_rate_brl"] - overall_r4) < TOL_BRL,
          brl(overall_r4))
    check("overall last week recomputes",
          abs(memo_json["overall_last_week_brl"] - overall_last) < TOL_BRL,
          brl(overall_last))

    # --- per-split recompute ----------------------------------------------
    all_splits = [
        ("category", s) for s in memo_json["categories"]
    ] + [
        ("region", s) for s in memo_json["regions"]
    ]
    for kind, s in all_splits:
        name = s["name"]
        fc_split = forecast[f"by_{kind}"]["splits"][name]
        is_other = name.startswith("other_")
        if kind == "category":
            r8 = agg_rate(cat_rows, cat_other) if is_other else cat_r8[name]
            r4 = agg_rate(cat_rows, cat_other, 4) if is_other else cat_r4[name]
        else:
            r8 = agg_rate(reg_rows, reg_other) if is_other else reg_r8[name]
            r4 = agg_rate(reg_rows, reg_other, 4) if is_other else reg_r4[name]
        fw = fc_split["total_13wk_brl"] / 13.0
        ratio = fw / r8
        width_share = (
            fc_split["total_upper_90_brl"] - fc_split["total_lower_90_brl"]
        ) / fc_split["total_13wk_brl"]
        if is_other:
            flag = "WATCH"
        elif ratio >= 1.10:
            flag = "STOCK UP"
        elif ratio <= 0.90:
            flag = "HOLD"
        else:
            flag = "WATCH"

        check(f"{name}: total matches forecast.json",
              abs(s["total_13wk_brl"] - fc_split["total_13wk_brl"]) < TOL_BRL)
        check(f"{name}: forecast weekly = total/13 = first weekly point",
              abs(s["forecast_weekly_brl"] - fw) < 0.01
              and abs(fw - fc_split["weeks"][0]["point_brl"]) < 0.01,
              brl(fw))
        check(f"{name}: 8-week run-rate recomputes from CSV",
              abs(s["recent_8wk_run_rate_brl"] - r8) < TOL_BRL, brl(r8))
        check(f"{name}: 4-week run-rate recomputes from CSV",
              abs(s["recent_4wk_run_rate_brl"] - r4) < TOL_BRL, brl(r4))
        check(f"{name}: ratio recomputes",
              abs(s["ratio_forecast_vs_recent"] - ratio) < TOL_RATIO,
              f"{ratio:.3f}")
        check(f"{name}: interval width share recomputes",
              abs(s["interval_width_share"] - width_share) < 0.002,
              f"{width_share * 100:.0f}%")
        check(f"{name}: flag recomputes from the rule",
              s["flag"] == flag, f"{s['flag']} (ratio {ratio:.2f})")
        check(f"{name}: total inside its 90% interval",
              fc_split["total_lower_90_brl"] <= fc_split["total_13wk_brl"]
              <= fc_split["total_upper_90_brl"])
        check(f"{name}: reason quotes its own forecast rate and run-rate",
              brl(fw) in s["reason"] and brl(r8) in s["reason"]
              if not is_other else "aggregate" in s["reason"].lower())

    # --- no negative quantities -------------------------------------------
    def walk(obj, path=""):
        bad = []
        if isinstance(obj, dict):
            for k, v in obj.items():
                bad += walk(v, f"{path}.{k}")
        elif isinstance(obj, list):
            for i, v in enumerate(obj):
                bad += walk(v, f"{path}[{i}]")
        elif isinstance(obj, (int, float)) and not isinstance(obj, bool):
            if obj < 0:
                bad.append(path)
        return bad

    negatives = walk(memo_json)
    check("no negative quantities in stocking_memo.json",
          not negatives, ", ".join(negatives) or "none")

    # --- flag counts, shares, ranking -------------------------------------
    for kind in ("categories", "regions"):
        counts = {f: sum(1 for s in memo_json[kind] if s["flag"] == f)
                  for f in ("STOCK UP", "HOLD", "WATCH")}
        check(f"{kind}: flag counts match the splits",
              counts == memo_json["flag_counts"][kind], str(counts))
        named = [s for s in memo_json[kind]
                 if not s["name"].startswith("other_")]
        ranked = sorted(named, key=lambda s: s["reorder_priority"])
        ratios = [s["ratio_forecast_vs_recent"] for s in ranked]
        check(f"{kind}: ranking follows ratio descending",
              ratios == sorted(ratios, reverse=True))
        check(f"{kind}: priorities are 1..N contiguous",
              [s["reorder_priority"] for s in ranked]
              == list(range(1, len(named) + 1)))
        other = [s for s in memo_json[kind]
                 if s["name"].startswith("other_")][0]
        check(f"{kind}: watch-list has no reorder rank",
              other["reorder_priority"] is None)
    cat_shares = sum(s["share_of_total_pct"] for s in memo_json["categories"])
    reg_shares = sum(s["share_of_total_pct"] for s in memo_json["regions"])
    check("category shares sum to ~100%",
          abs(cat_shares - 100.0) < 0.5, f"{cat_shares:.1f}%")
    check("region shares sum to ~100%",
          abs(reg_shares - 100.0) < 0.5, f"{reg_shares:.1f}%")
    sp = next(s for s in memo_json["regions"] if s["name"] == "SP")
    oc = next(s for s in memo_json["categories"]
              if s["name"] == "other_categories")
    check("SP is 47.0% of the forecast",
          abs(sp["share_of_total_pct"] - 47.0) < 0.05)
    check("other_categories is 32.0% of the forecast",
          abs(oc["share_of_total_pct"] - 32.0) < 0.05)

    # --- interval widths widen with horizon --------------------------------
    widths = [w["interval_width_brl"] for w in naive["weeks"]]
    check("reported interval widths widen monotonically with horizon",
          all(b >= a for a, b in zip(widths, widths[1:])),
          f"week 1 {brl(widths[0])} -> week 13 {brl(widths[-1])}")
    check("week-13 width exceeds week-1 width",
          widths[-1] > widths[0])
    check("memo quotes the week-1 interval width",
          brl(widths[0]) in memo_text)
    check("memo quotes the week-13 interval width",
          brl(widths[-1]) in memo_text)

    # --- memo headline numbers --------------------------------------------
    for label, value in [
        ("reported total", brl(reported)),
        ("total lower bound", brl(naive["total_lower_90_brl"])),
        ("total upper bound", brl(naive["total_upper_90_brl"])),
        ("Holt comparison total",
         brl(forecast["models"]["holt"]["total_13wk_brl"])),
        ("SARIMA comparison total",
         brl(forecast["models"]["sarima"]["total_13wk_brl"])),
    ]:
        check(f"memo quotes the {label}", value in memo_text, value)
    check("memo states the category flag counts",
          "7 STOCK UP, 1 HOLD, 4 WATCH" in memo_text)
    check("memo states the region flag counts",
          "3 STOCK UP, 1 HOLD, 4 WATCH" in memo_text)

    # --- memo flag tables match the JSON (parsed, not eyeballed) -----------
    parsed = parse_memo_tables(memo_text)
    check("memo has 12 category table rows", len(parsed["category"]) == 12)
    check("memo has 8 region table rows", len(parsed["region"]) == 8)
    for kind in ("category", "region"):
        key = "categories" if kind == "category" else "regions"
        by_name = {s["name"]: s for s in memo_json[key]}
        for row in parsed[kind]:
            s = by_name[row["name"]]
            ok = (
                abs(row["total"] - s["total_13wk_brl"]) < TOL_BRL
                and abs(row["share"] - s["share_of_total_pct"]) < 0.05
                and abs(row["forecast_weekly"] - s["forecast_weekly_brl"]) < 0.01
                and abs(row["run8"] - s["recent_8wk_run_rate_brl"]) < TOL_BRL
                and abs(row["ratio"] - s["ratio_forecast_vs_recent"]) < 0.01
                and abs(row["width_pct"] / 100.0 - s["interval_width_share"]) < 0.01
                and row["flag"] == s["flag"]
            )
            check(f"memo {kind} table row matches JSON: {row['name']}", ok)

    # --- generated tables file matches the memo's tables -------------------
    parsed_gen = parse_memo_tables(tables_text)
    check("generated tables file has the same category rows as the memo",
          parsed_gen["category"] == parsed["category"])
    check("generated tables file has the same region rows as the memo",
          parsed_gen["region"] == parsed["region"])

    # --- PDF + chart -------------------------------------------------------
    pdf_path = OUTPUTS / "stocking_memo.pdf"
    pdf_bytes = pdf_path.read_bytes()
    check("stocking_memo.pdf exists and is a real PDF",
          pdf_bytes[:4] == b"%PDF" and len(pdf_bytes) > 1000,
          f"{len(pdf_bytes)} bytes")
    pages = None
    try:
        out = subprocess.run(
            ["pdfinfo", str(pdf_path)], capture_output=True, text=True,
            timeout=30,
        ).stdout
        m = re.search(r"^Pages:\s+(\d+)", out, re.M)
        pages = int(m.group(1)) if m else None
    except Exception:
        pages = None
    if pages is None:
        pages = len(re.findall(rb"/Type\s*/Page[^s]", pdf_bytes))
    check("stocking_memo.pdf is exactly 2 pages", pages == 2,
          f"{pages} pages")
    png_path = OUTPUTS / "stocking_flags.png"
    png_bytes = png_path.read_bytes()
    check("stocking_flags.png exists and is a real PNG",
          png_bytes[:8] == b"\x89PNG\r\n\x1a\n" and len(png_bytes) > 10000,
          f"{len(png_bytes)} bytes")
    try:
        txt = subprocess.run(
            ["pdftotext", str(pdf_path), "-"], capture_output=True,
            text=True, timeout=30,
        ).stdout
        check("PDF text contains the reported total", brl(reported) in txt)
    except Exception:
        check("PDF text contains the reported total (pdftotext unavailable)",
              False, "pdftotext failed")

    failures = [r for r in RESULTS if not r[1]]
    print(f"\n{len(RESULTS) - len(failures)}/{len(RESULTS)} checks passed")
    if failures:
        print("FAILURES:")
        for name, _, detail in failures:
            print(f"  - {name} {detail}")
    assert len(RESULTS) == EXPECTED_CHECKS, (
        f"check count drifted: {len(RESULTS)} != {EXPECTED_CHECKS} — "
        "update EXPECTED_CHECKS if checks were added/removed"
    )
    sys.exit(1 if failures else 0)


if __name__ == "__main__":
    main()
