# Flagship 3 — Publish checklist (Phase F, due Fri 18 Dec 2026)

Repo name (library convention): `f3-sales-forecasting`
Owner: `mhkh-stock` · Visibility: public · LICENSE: proprietary
"All Rights Reserved" (canonical 270-byte text) at repo root.

## Before publish
- [x] Phases A–E built + verified (1,234 checks, 0 failures, 13 Dec)
- [x] Executive summary draft (`analysis/executive_summary.md`, 14 Dec)
- [x] Architecture diagram (`docs/architecture.md` + PNG, 14 Dec)
- [x] One-pager PDF (Phase F, 15 Dec — `analysis/one_pager.md` +
  `outputs/one_pager.pdf`, 1 page, `src/check_one_pager.py`)
- [x] README flipped DRAFT → LIVE with date + repo link (publish day,
  18 Dec 2026)
- [x] Second-pass review 16 Dec 2026: full sweep 1,313 checks, 0 failures (9 scripts); LICENSE added at repo root (canonical 270 bytes); README counts/how-to-run brought current
- [x] Final review 17 Dec 2026: full sweep re-run — 1,313 checks,
  0 failures (9 scripts), no drift; README banner brought current;
  publish set listed (54 text + 15 binary files, manifests
  `../f3-paths.txt` / `../f3-binaries.txt`)
- [x] Full check sweep re-run on publish day, 0 failures (18 Dec 2026:
  1,313 checks, 9 scripts, github-build venv, scipy 1.11.4)
- [x] Confirm no `.db` in the publish set (rebuildable, `.gitignore`)
- [x] Confirm no stub/partial data claimed as modelled (2016 + tail
  stubs labelled, never modelled — README + checklist limits)

## Publish (proven flow — DONE Fri 18 Dec 2026)
1. [x] Browser task created empty public repo `f3-sales-forecasting`.
2. [x] GitHub App pushed all 54 text files (commit 8413ca93).
3. [x] Browser task uploaded 15 binaries into matching folders
   (commits 6a58f95 screenshots + 83ef871 charts/PDFs).
4. [x] LICENSE live, blob SHA `c21c637a` verified.
5. [x] Verified live: all 15 binaries blob-SHA identical to local.
6. [x] Profile README Flagship 3 row → ✅ Live + link (commit
   b4f63644); portfolio card Live + link (v1.3.0, commit c4d66b25).
7. [x] Second-pass review: TRACKER/SCHEDULE/queue match live state.

## Honest claims allowed at publish
- Real Olist data via Flagship 1, restated basis; no synthetic data.
- Plain naive selected on backtest (21.92%); Holt/SARIMA holdout wins
  reported as cross-check only.
- Streamlit app run live locally; NO hosted deployment claimed.
- Forecast interval width is a headline finding, not hidden.
- [x] 18 Dec 2026 review: variant-input re-test, total-interval
  correction, per-day seasonal index, robustness checks added;
  full sweep 1,358 checks, 0 failures (10 scripts)
