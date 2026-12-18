#!/usr/bin/env python3
"""Build the F3 forecasting series from the REAL F1 Olist fact data.

Source: Flagship 1's Power BI model database
    ../f1-ecommerce-revenue-cohort-churn/powerbi/f1_powerbi.db
That database is the F1 star schema PLUS dim_order_status / order_status
on the fact table (112,650 rows, 0 without a status). It is the ONLY local
F1 database carrying order status, and the restated basis needs it.

Restated basis (same as F1 Phase E / sql/14):
    revenue = SUM(price) over fact_order_items
    EXCLUDING order_status IN ('canceled', 'unavailable')
    => 112,101 rows, BRL 13,494,400.74, 98,199 orders.
    All-status total (footnote basis) = BRL 13,591,643.70 (112,650 rows).

Series definition:
    * Main series: weeks starting Monday 2017-01-02 through Monday
      2018-08-13 (last full week ends 2018-08-19). Jan 2017-Aug 2018.
      Monthly series: calendar months Jan 2017-Aug 2018 (20 rows);
      Aug 2018 covers 1-19 Aug only and is flagged complete=FALSE —
      the weekly sum still reconciles exactly to the monthly sum.
    * WHY the series ends 19 Aug 2018 (proven from the raw source,
      not assumed): daily order counts in the raw Olist orders file
      collapse from 23 Aug 2018 (144 -> 99 -> 69 -> 73 -> 67 -> 44 ->
      14 -> 4 -> 1/day, trickling to 1/day through Oct 2018). That is
      the extract's tail truncation, not a demand collapse — a real
      marketplace does not drop 300 orders/day to 1/day and stay there.
      The week starting 2018-08-20 is therefore contaminated, and the
      1 order on 2018-09-03 is a stub. Both go to the tail-stub files,
      never into the model. Including the tapered tail would poison the
      holdout: the first build (87 weeks, through 2 Sep 2018) gave a
      seasonal-naive MAPE of 240%, driven by the fake collapse.
    * 2016 (Sep-Dec, 329 orders) is a pilot fragment: kept only as a
      labelled stub file, never in the model.
    * Weekly grain: ISO week starting Monday. Monthly grain: calendar month.
    * Metrics per period: revenue_brl, orders (distinct order_id),
      items, avg_order_value_brl, freight_brl (kept separate, as in F1).

Outputs (all under data/):
    weekly_series.csv, monthly_series.csv,
    weekly_series_2016_stub.csv, monthly_series_2016_stub.csv,
    data_manifest.json (row counts, totals, source, basis, hashes).

Run:  python3 src/build_weekly_series.py
"""
import csv
import hashlib
import json
import sqlite3
from datetime import date, timedelta
from pathlib import Path

HERE = Path(__file__).resolve().parent.parent
F1_DB = (
    HERE.parent
    / "f1-ecommerce-revenue-cohort-churn"
    / "powerbi"
    / "f1_powerbi.db"
)
DATA = HERE / "data"

EXCLUDED_STATUSES = ("canceled", "unavailable")
SERIES_START = date(2017, 1, 2)      # first Monday of 2017
SERIES_END_WEEK_START = date(2018, 8, 13)  # last COMPLETE week (ends 2018-08-19)
SERIES_END_MONTH = (2018, 7)         # last COMPLETE calendar month
TAIL_START = date(2018, 8, 20)       # first contaminated day (taper starts 23 Aug)
TAIL_END = date(2018, 9, 3)          # last date in the F1 fact table


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def load_fact():
    """Return list of (purchase_date, order_id, price, freight) on the restated basis."""
    con = sqlite3.connect(f"file:{F1_DB}?mode=ro", uri=True)
    cur = con.cursor()
    rows = cur.execute(
        "SELECT date_id, order_id, price, freight_value FROM fact_order_items "
        "WHERE order_status NOT IN (?, ?)",
        EXCLUDED_STATUSES,
    ).fetchall()
    con.close()
    return [
        (date.fromisoformat(d), oid, float(p), float(fr)) for d, oid, p, fr in rows
    ]


def week_start(d: date) -> date:
    return d - timedelta(days=d.weekday())


def aggregate(rows, start, end_week_start, end_month):
    """Aggregate rows into weekly buckets (Monday-start) and monthly buckets.

    Only rows inside the last complete week (start .. end_week_start+6d)
    enter either series. Monthly buckets are calendar months; the final
    month (Aug 2018) covers 1-19 Aug only and is flagged partial by the
    caller via the `complete` column, so weekly and monthly sums still
    reconcile exactly.
    """
    last_day = end_week_start + timedelta(days=6)
    weeks = {}
    months = {}
    for d, oid, price, freight in rows:
        if d < start or d > last_day:
            continue
        w = week_start(d)
        b = weeks.setdefault(w, {"revenue": 0.0, "orders": set(), "items": 0, "freight": 0.0})
        b["revenue"] += price
        b["orders"].add(oid)
        b["items"] += 1
        b["freight"] += freight
        m = (d.year, d.month)
        mb = months.setdefault(m, {"revenue": 0.0, "orders": set(), "items": 0, "freight": 0.0})
        mb["revenue"] += price
        mb["orders"].add(oid)
        mb["items"] += 1
        mb["freight"] += freight
    return weeks, months


def stub_aggregate(rows):
    """2016 pilot fragment (Sep-Dec 2016), kept separate, labelled stub."""
    weeks, months = {}, {}
    for d, oid, price, freight in rows:
        if d.year != 2016:
            continue
        w = week_start(d)
        b = weeks.setdefault(w, {"revenue": 0.0, "orders": set(), "items": 0, "freight": 0.0})
        b["revenue"] += price
        b["orders"].add(oid)
        b["items"] += 1
        b["freight"] += freight
        m = (d.year, d.month)
        mb = months.setdefault(m, {"revenue": 0.0, "orders": set(), "items": 0, "freight": 0.0})
        mb["revenue"] += price
        mb["orders"].add(oid)
        mb["items"] += 1
        mb["freight"] += freight
    return weeks, months


def write_series(path, buckets, key_fmt, label, complete_fn=None):
    fieldnames = [
        "period_start", "period_label", "revenue_brl", "orders",
        "items", "avg_order_value_brl", "freight_brl", "complete",
    ]
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=fieldnames)
        w.writeheader()
        for key in sorted(buckets):
            b = buckets[key]
            orders = len(b["orders"])
            w.writerow({
                "period_start": key_fmt(key),
                "period_label": label(key),
                "revenue_brl": f"{b['revenue']:.2f}",
                "orders": orders,
                "items": b["items"],
                "avg_order_value_brl": f"{b['revenue'] / orders:.2f}" if orders else "0.00",
                "freight_brl": f"{b['freight']:.2f}",
                "complete": "TRUE" if (complete_fn is None or complete_fn(key)) else "FALSE",
            })


def main():
    assert F1_DB.exists(), f"F1 source DB missing: {F1_DB}"
    rows = load_fact()
    total_revenue = sum(r[2] for r in rows)
    total_orders = len({r[1] for r in rows})
    print(f"restated fact rows: {len(rows):,}  orders: {total_orders:,}  "
          f"revenue: BRL {total_revenue:,.2f}")

    weeks, months = aggregate(rows, SERIES_START, SERIES_END_WEEK_START,
                              SERIES_END_MONTH)
    stub_weeks, stub_months = stub_aggregate(rows)

    # tail stub: the truncated extract tail (20 Aug - 3 Sep 2018), excluded
    tail_weeks, tail_months = {}, {}
    for d, oid, price, freight in rows:
        if not (TAIL_START <= d <= TAIL_END):
            continue
        w = week_start(d)
        b = tail_weeks.setdefault(w, {"revenue": 0.0, "orders": set(), "items": 0, "freight": 0.0})
        b["revenue"] += price
        b["orders"].add(oid)
        b["items"] += 1
        b["freight"] += freight
        m = (d.year, d.month)
        mb = tail_months.setdefault(m, {"revenue": 0.0, "orders": set(), "items": 0, "freight": 0.0})
        mb["revenue"] += price
        mb["orders"].add(oid)
        mb["items"] += 1
        mb["freight"] += freight

    # every week in range present?
    expected_weeks = []
    w = SERIES_START
    while w <= SERIES_END_WEEK_START:
        expected_weeks.append(w)
        w += timedelta(days=7)
    missing = [x for x in expected_weeks if x not in weeks]
    assert not missing, f"missing weeks in range: {missing}"
    print(f"weekly points: {len(weeks)} (expected {len(expected_weeks)})")
    print(f"monthly points: {len(months)}")

    write_series(
        DATA / "weekly_series.csv", weeks,
        lambda k: k.isoformat(),
        lambda k: f"{k.isocalendar()[0]}-W{k.isocalendar()[1]:02d}",
    )
    write_series(
        DATA / "monthly_series.csv", months,
        lambda k: f"{k[0]}-{k[1]:02d}-01",
        lambda k: f"{k[0]}-{k[1]:02d}",
        complete_fn=lambda k: k != (2018, 8),  # Aug 2018 = 1-19 Aug only
    )
    # Stub/tail rows are fragments (gaps = zero-order weeks omitted,
    # edges partial), so every stub row is flagged complete=FALSE —
    # the first version wrongly flagged them TRUE.
    write_series(
        DATA / "weekly_series_2016_stub.csv", stub_weeks,
        lambda k: k.isoformat(),
        lambda k: f"{k.isocalendar()[0]}-W{k.isocalendar()[1]:02d}",
        complete_fn=lambda k: False,
    )
    write_series(
        DATA / "monthly_series_2016_stub.csv", stub_months,
        lambda k: f"{k[0]}-{k[1]:02d}-01",
        lambda k: f"{k[0]}-{k[1]:02d}",
        complete_fn=lambda k: False,
    )
    write_series(
        DATA / "weekly_series_tail_stub.csv", tail_weeks,
        lambda k: k.isoformat(),
        lambda k: f"{k.isocalendar()[0]}-W{k.isocalendar()[1]:02d}",
        complete_fn=lambda k: False,
    )
    write_series(
        DATA / "monthly_series_tail_stub.csv", tail_months,
        lambda k: f"{k[0]}-{k[1]:02d}-01",
        lambda k: f"{k[0]}-{k[1]:02d}",
        complete_fn=lambda k: False,
    )

    tail_rows = [r for r in rows if TAIL_START <= r[0] <= TAIL_END]
    print(f"tail-stub rows excluded: {len(tail_rows)} "
          f"(revenue BRL {sum(r[2] for r in tail_rows):,.2f})")

    manifest = {
        # Relative label only — never ship a local absolute path.
        "source_db": "f1-ecommerce-revenue-cohort-churn/powerbi/f1_powerbi.db "
                     "(sibling Flagship 1 repo, not part of this repo)", 
        "source_db_sha256": sha256(F1_DB),
        "basis": "restated: SUM(price) excluding order_status canceled/unavailable",
        "all_status_revenue_brl": 13591643.70,
        "restated_total_revenue_brl": round(total_revenue, 2),
        "restated_total_orders": total_orders,
        "restated_fact_rows": len(rows),
        "series_range": f"{SERIES_START} to {SERIES_END_WEEK_START + timedelta(days=6)}",
        "series_range_months": "2017-01 to 2018-08 (Aug 2018 partial: 1-19 Aug, flagged complete=FALSE)",
        "series_end_reason": "last complete week; raw Olist order counts collapse "
                             "from 23 Aug 2018 (extract tail truncation, proven from "
                             "data/raw/olist_orders_dataset.csv daily counts)",
        "weekly_points": len(weeks),
        "monthly_points": len(months),
        "stub_2016_weekly_points": len(stub_weeks),
        "stub_2016_monthly_points": len(stub_months),
        "stub_2016_revenue_brl": round(sum(b["revenue"] for b in stub_weeks.values()), 2),
        "tail_stub_rows": len(tail_rows),
        "tail_stub_revenue_brl": round(sum(r[2] for r in tail_rows), 2),
        "files": {
            "weekly_series.csv": sha256(DATA / "weekly_series.csv"),
            "monthly_series.csv": sha256(DATA / "monthly_series.csv"),
        },
    }
    with open(DATA / "data_manifest.json", "w", encoding="utf-8") as f:
        json.dump(manifest, f, indent=2)
    print("wrote data/weekly_series.csv, data/monthly_series.csv, "
          "stub files, data_manifest.json")
    print(f"series revenue (weekly sum): "
          f"BRL {sum(b['revenue'] for b in weeks.values()):,.2f}")
    print(f"series revenue (monthly sum): "
          f"BRL {sum(b['revenue'] for b in months.values()):,.2f}")


if __name__ == "__main__":
    main()
