# F3 Streamlit app (Phase E, built 11 Dec 2026, run live 12 Dec 2026)

Published Fri 18 Dec 2026 as part of Flagship 3
(https://github.com/mhkh-stock/f3-sales-forecasting). Run locally from
this repo — no hosted deployment is claimed. This app
reads **only** the existing verified files; it recomputes and invents
nothing:

- `outputs/summary.json`, `outputs/forecast.json`,
  `outputs/stocking_memo.json`, `outputs/backtest.json` — every KPI,
  forecast week, interval, MAPE, split total and stocking flag.
- `data/weekly_series.csv` — the 85-week history line.
- `data/category_weekly_series.csv`, `data/region_weekly_series.csv` —
  historical line for one named split (the `other_*` aggregates are not a
  single CSV column, so the app draws no line for them and says why).

## Files

- `app/data_layer.py` — pure-Python (stdlib-only) data layer. All display
  values come from here, so they can be checked without Streamlit.
- `app/streamlit_app.py` — the Streamlit UI (Overview KPIs, history +
  13-week forecast with 90% intervals, category/region splits, stocking
  flags table, method & honest limits). Import-guarded: without Streamlit
  installed it prints the run instructions instead of crashing.
- `src/check_app.py` — checks that every displayed number equals its
  source JSON/CSV value (run it: exit 0 = all pass).

## Run

From the project root:

```bash
pip install -r requirements.txt   # includes streamlit>=1.30,<2 (Phase E)
streamlit run app/streamlit_app.py
```

Honest status at build time (11 Dec 2026): Streamlit was **not** installed
in the shared build venv and was not pip-installed into it, so the UI had
not been run live yet; the data layer and every displayed number were
verified by `src/check_app.py`, and both app files passed `py_compile`.

## Live run proven (12 Dec 2026)

First live run, in a dedicated venv (Python 3.12.3):
`pip install -r requirements.txt` resolved **streamlit 1.68.0** with the
pinned pandas 2.1.4 / numpy 1.26.4 / matplotlib 3.8.4 / statsmodels
0.15.0. Served headless at `http://127.0.0.1:8502/` — root HTTP 200,
`/_stcore/health` HTTP 200 (`ok`). All five pages (Overview, Forecast,
Category & region splits, Stocking flags, Method & honest limits)
rendered in headless Chrome 157 with **zero Streamlit exceptions**;
screenshots (1440×1600) are in `app/screenshots/`:
`01-overview.png`, `02-forecast.png`, `03-splits.png`,
`04-stocking-flags.png`, `05-method-limits.png`.
`src/check_app.py` re-run after the fixes below: **133 checks,
0 failures**.

Two defects found by the live run and fixed/flagged:

1. **pyarrow/NumPy clash (fixed 12 Dec 2026 — `pyarrow==18.1.0` pinned
   in `requirements.txt`):**
   a fresh `pip install -r requirements.txt` pulls pyarrow 26.0.1
   (via streamlit 1.68), which raises `ImportError: pyarrow requires
   NumPy 2.0 or newer, found 1.26.4` the moment `st.dataframe` /
   `st.line_chart` renders — 4 of 5 pages showed the exception box.
   The screenshots above were taken after installing **pyarrow 18.1.0**
   into the dedicated venv (compatible with the pinned numpy 1.26.4).
   `requirements.txt` now pins `pyarrow==18.1.0` (verified working
   with the pinned numpy 1.26.4).
2. **Truncated metric (fixed in `app/streamlit_app.py`):** the
   "90% interval (total)" metric overflowed its column
   (`BRL 1,223,551.14 – B…`). It now shows whole-BRL values
   (`1,223,551 – 5,138,014`, label carries the unit); exact values remain
   in the model-comparison table below it.

3. **Unpinned SciPy drifts the Holt numbers (fixed 12 Dec 2026 —
   `scipy==1.11.4` pinned in `requirements.txt`):** re-running
   `src/check_validation.py` in the fresh venv (SciPy 1.17.1, pulled
   transitively — SciPy is not in `requirements.txt`) gave
   **465/485, 20 failures**, all Holt/Holt-damped recomputes
   (e.g. forecast total BRL 3,563,197.95 vs stored 3,570,464.10):
   the optimizer lands slightly differently than in the build venv
   (SciPy 1.11.4), where the same script passes **485/485,
   0 mismatches** (re-verified 12 Dec 2026, which also restored
   `outputs/validation.json` after the fresh-venv run rewrote it).
   `requirements.txt` now pins `scipy==1.11.4`, so a fresh clone
   reproduces the stored numbers exactly.

Known cosmetic notes: Streamlit 1.68 logs a `use_container_width`
deprecation warning (kept for the `streamlit>=1.30` floor in
requirements; revisit when the floor is raised), and the local-run
toolbar (Stop/Deploy) is visible in the screenshots.

Note (18 Dec 2026): I corrected the 13-week total interval after
these screenshots were taken (now BRL 1,223,551.14 – 5,138,014.20).
The app reads the corrected JSON live, so running it shows the new
values; the screenshot PNGs still show the pre-correction interval
and are queued for regeneration.
