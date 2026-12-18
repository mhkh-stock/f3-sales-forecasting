-- F3 — Sales Forecasting & Demand Planning: series tables
-- SQLite. Load with:  sqlite3 data/f3.db < data/schema.sql
-- then import the CSVs (e.g. .import --csv data/weekly_series.csv weekly_series).
-- The .db file itself is LOCAL ONLY (see .gitignore) — rebuildable from
-- src/build_weekly_series.py, which reads the F1 model database.
--
-- Basis (same as F1 Phase E): SUM(price) over fact_order_items EXCLUDING
-- order_status IN ('canceled','unavailable') = BRL 13,494,400.74.
-- Series: weekly, Monday-start, 2017-01-02 to 2018-08-13 (85 weeks);
-- monthly, Jan 2017 to Aug 2018 (20 rows; Aug 2018 is 1-19 Aug only,
-- complete = 0). 2016 pilot fragment and the 20 Aug-3 Sep 2018 truncated
-- tail live in the *_stub tables, never in the model.

CREATE TABLE IF NOT EXISTS weekly_series (
    period_start        TEXT PRIMARY KEY,  -- Monday, YYYY-MM-DD
    period_label        TEXT NOT NULL,     -- ISO week, e.g. 2017-W01
    revenue_brl         REAL NOT NULL,
    orders              INTEGER NOT NULL,  -- distinct order_id
    items               INTEGER NOT NULL,  -- fact rows
    avg_order_value_brl REAL NOT NULL,
    freight_brl         REAL NOT NULL,     -- delivery cost, kept separate
    complete            INTEGER NOT NULL DEFAULT 1  -- 1 = full week
);

CREATE TABLE IF NOT EXISTS monthly_series (
    period_start        TEXT PRIMARY KEY,  -- 1st of month, YYYY-MM-DD
    period_label        TEXT NOT NULL,     -- YYYY-MM
    revenue_brl         REAL NOT NULL,
    orders              INTEGER NOT NULL,
    items               INTEGER NOT NULL,
    avg_order_value_brl REAL NOT NULL,
    freight_brl         REAL NOT NULL,
    complete            INTEGER NOT NULL DEFAULT 1  -- 0 = partial month (2018-08)
);

CREATE TABLE IF NOT EXISTS weekly_series_2016_stub (
    period_start        TEXT PRIMARY KEY,
    period_label        TEXT NOT NULL,
    revenue_brl         REAL NOT NULL,
    orders              INTEGER NOT NULL,
    items               INTEGER NOT NULL,
    avg_order_value_brl REAL NOT NULL,
    freight_brl         REAL NOT NULL,
    complete            INTEGER NOT NULL DEFAULT 1
);

CREATE TABLE IF NOT EXISTS monthly_series_2016_stub (
    period_start        TEXT PRIMARY KEY,
    period_label        TEXT NOT NULL,
    revenue_brl         REAL NOT NULL,
    orders              INTEGER NOT NULL,
    items               INTEGER NOT NULL,
    avg_order_value_brl REAL NOT NULL,
    freight_brl         REAL NOT NULL,
    complete            INTEGER NOT NULL DEFAULT 1
);

CREATE TABLE IF NOT EXISTS weekly_series_tail_stub (
    period_start        TEXT PRIMARY KEY,
    period_label        TEXT NOT NULL,
    revenue_brl         REAL NOT NULL,
    orders              INTEGER NOT NULL,
    items               INTEGER NOT NULL,
    avg_order_value_brl REAL NOT NULL,
    freight_brl         REAL NOT NULL,
    complete            INTEGER NOT NULL DEFAULT 0  -- truncated extract tail
);

CREATE TABLE IF NOT EXISTS monthly_series_tail_stub (
    period_start        TEXT PRIMARY KEY,
    period_label        TEXT NOT NULL,
    revenue_brl         REAL NOT NULL,
    orders              INTEGER NOT NULL,
    items               INTEGER NOT NULL,
    avg_order_value_brl REAL NOT NULL,
    freight_brl         REAL NOT NULL,
    complete            INTEGER NOT NULL DEFAULT 0
);
