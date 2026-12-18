"""Phase F prep checks (14 Dec 2026): executive summary + architecture
+ publish checklist cite only verified JSON numbers; files exist."""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
checks = failures = 0

def check(name, ok):
    global checks, failures
    checks += 1
    if not ok:
        failures += 1
        print(f"FAIL: {name}")

fc = json.loads((ROOT / "outputs/forecast.json").read_text())
bt = json.loads((ROOT / "outputs/backtest.json").read_text())
sm = json.loads((ROOT / "outputs/summary.json").read_text())
exec_md = (ROOT / "analysis/executive_summary.md").read_text()
arch_md = (ROOT / "docs/architecture.md").read_text()
pub_md = (ROOT / "analysis/publish_checklist.md").read_text()

def brl(v): return f"{v:,.2f}"

check("series total cited", brl(fc["series"]["series_total_revenue_brl"]) in exec_md)
check("restated total cited", brl(fc["series"]["restated_basis_total_brl"]) in exec_md)
check("85 weekly points", fc["series"]["weekly_points"] == 85 and "85 weekly" in exec_md)
naive = fc["models"]["plain_naive"]
total = sum(w["point_brl"] for w in naive["weeks"])
# Total interval is the cumulative-shock form stored in forecast.json,
# NOT the sum of weekly bounds (fixed in my 18 Dec 2026 review).
lower = naive["total_lower_90_brl"]
upper = naive["total_upper_90_brl"]
check("forecast total cited", brl(round(total, 2)) in exec_md)
check("interval cited", brl(round(lower, 2)) in exec_md and brl(round(upper, 2)) in exec_md)
check("selected model plain_naive", fc["selected_model"] == "plain_naive" == bt["selected_model"])
check("backtest 21.92 cited", "21.92%" in exec_md and "21.92%" in arch_md)
check("holdout numbers cited", all(s in exec_md for s in ("18.19%", "16.95%", "20.56%", "50.50%")))
check("ETS failure stated", "failed on every origin" in exec_md)
check("SARIMA burn caveat stated", "loglikelihood_burn" in exec_md)
check("stock flags cited", "7 categories STOCK UP, 1 HOLD, 4 WATCH" in exec_md)
check("honest band cited", "2.05M" in exec_md and "4.31M" in exec_md)
check("no hosted deployment claimed", "no hosted deployment is claimed" in exec_md.lower())
check("architecture png exists", (ROOT / "outputs/architecture_diagram.png").stat().st_size > 10000)
check("publish checklist names repo", "f3-sales-forecasting" in pub_md)
check("publish checklist LICENSE sha", "c21c637a" in pub_md)
check("summary weekly points agree", sm["weekly_points"] == 85)
for rel in ("analysis/executive_summary.md", "analysis/publish_checklist.md",
            "docs/architecture.md", "src/build_architecture.py"):
    check(f"exists {rel}", (ROOT / rel).exists())

print(f"check_phase_f_prep: {checks} checks, {failures} failures")
raise SystemExit(1 if failures else 0)
