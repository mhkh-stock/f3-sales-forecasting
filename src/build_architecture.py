"""Render outputs/architecture_diagram.png (Phase F prep, 14 Dec 2026)."""
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import FancyBboxPatch, FancyArrowPatch
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
BOXES = [
    (0.02, 0.62, "Flagship 1 Olist fact data\nrestated basis"),
    (0.02, 0.30, "build_weekly_series.py\n85 weekly + 20 monthly"),
    (0.27, 0.62, "diagnose.py\ntrend / seasonality / ADF"),
    (0.27, 0.30, "backtest.py\n17 origins, h=1-8"),
    (0.52, 0.30, "SELECT by backtest\nplain naive 21.92%"),
    (0.52, 0.62, "forecast.py\n13 wks + 90% intervals"),
    (0.77, 0.62, "stock_memo.py\nSTOCK UP / HOLD"),
    (0.77, 0.30, "Streamlit app\nverified JSON only"),
]
ARROWS = [(0, 1), (1, 2), (1, 3), (3, 4), (4, 5), (5, 6), (5, 7), (6, 7)]

fig, ax = plt.subplots(figsize=(12, 5.2))
ax.set_xlim(0, 1); ax.set_ylim(0, 1); ax.axis("off")
ax.set_title("Flagship 3 — Sales Forecasting architecture\n"
             "1,358 checks, 0 failures · app reads verified outputs only",
             fontsize=13, weight="bold")
centers = []
for x, y, label in BOXES:
    ax.add_patch(FancyBboxPatch((x, y), 0.20, 0.20,
                                boxstyle="round,pad=0.012",
                                fc="#eef4fb", ec="#2b5ea7", lw=1.4))
    ax.text(x + 0.10, y + 0.10, label, ha="center", va="center", fontsize=9)
    centers.append((x + 0.10, y + 0.10))
for a, b in ARROWS:
    ax.add_patch(FancyArrowPatch(centers[a], centers[b],
                                 arrowstyle="->", mutation_scale=14,
                                 color="#2b5ea7", shrinkA=42, shrinkB=42))
out = ROOT / "outputs" / "architecture_diagram.png"
fig.tight_layout(); fig.savefig(out, dpi=160); plt.close(fig)
print(f"wrote {out} ({out.stat().st_size} bytes)")
