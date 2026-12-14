"""Draw the charts of the report (R2, NBD-62).

The numbers are copied from docs/results.md (R1 test table and H2 cold-start
table). Run from the repository root:

    python docs/report/make_charts.py

It writes docs/report/figures/*.svg and *.png (PNG for templates that take no SVG).
"""

from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

OUT = Path(__file__).parent / "figures"
OUT.mkdir(exist_ok=True)

INK = "#1f2433"
MUTED = "#6b7080"
ACCENT = "#5b54d6"
BASE = "#b9bccb"
GRID = "#e4e6ee"

plt.rcParams.update({
    "font.family": "DejaVu Sans",
    "font.size": 10,
    "axes.edgecolor": GRID,
    "axes.labelcolor": INK,
    "xtick.color": MUTED,
    "ytick.color": INK,
    "svg.fonttype": "none",
})

# R1: NDCG@10 on the test set (docs/results.md)
models = [
    ("Popularity", 0.0050, "base"),
    ("Global average", 0.0050, "base"),
    ("Smoothed item avg.", 0.0050, "base"),
    ("M1 demographic", 0.0049, "model"),
    ("M4 collaborative", 0.0085, "model"),
    ("M5 matrix fact.", 0.0120, "model"),
    ("M3 content-based", 0.0127, "model"),
    ("H1 hybrid", 0.0148, "hybrid"),
]
fig, ax = plt.subplots(figsize=(7.2, 3.4))
names = [m[0] for m in models]
vals = [m[1] for m in models]
colors = [ACCENT if m[2] == "hybrid" else ("#8f8ae6" if m[2] == "model" else BASE) for m in models]
bars = ax.barh(names, vals, color=colors, height=0.62)
for bar, v in zip(bars, vals):
    ax.text(v + 0.0002, bar.get_y() + bar.get_height() / 2, f"{v:.4f}",
            va="center", fontsize=9, color=INK)
ax.set_xlabel("NDCG@10 on the test set (higher is better)")
ax.set_xlim(0, 0.0175)
ax.xaxis.grid(True, color=GRID)
ax.set_axisbelow(True)
for side in ("top", "right", "left"):
    ax.spines[side].set_visible(False)
ax.tick_params(axis="y", length=0)
fig.tight_layout()
fig.savefig(OUT / "r1-ndcg10.svg")
fig.savefig(OUT / "r1-ndcg10.png", dpi=200)
plt.close(fig)

# H2: cold start, NDCG@10 by the number of known ratings (docs/results.md)
known = [0, 1, 3]
without_m1 = [0.0043, 0.0067, 0.0102]
with_m1 = [0.0041, 0.0068, 0.0100]
full_history = 0.0165  # hybrid on validation, full history
fig, ax = plt.subplots(figsize=(7.2, 3.0))
ax.plot(known, without_m1, marker="o", color=ACCENT, label="Hybrid, new-user path")
ax.plot(known, with_m1, marker="s", color="#e08a3c", linestyle="--", label="Same, with the M1 list (weight 0.25)")
ax.axhline(full_history, color=MUTED, linestyle=":", linewidth=1)
ax.text(3.0, full_history + 0.0004, "Hybrid with full history (validation): 0.0165",
        ha="right", fontsize=8.5, color=MUTED)
for x, y in zip(known, without_m1):
    ax.text(x, y - 0.0014, f"{y:.4f}", ha="center", fontsize=8.5, color=ACCENT)
ax.set_xticks(known)
ax.set_xticklabels(["0 ratings", "1 rating", "3 ratings"])
ax.set_ylabel("NDCG@10")
ax.set_ylim(0, 0.019)
ax.set_xlim(-0.3, 3.3)
ax.yaxis.grid(True, color=GRID)
ax.set_axisbelow(True)
for side in ("top", "right"):
    ax.spines[side].set_visible(False)
ax.legend(frameon=False, fontsize=8.5, loc="upper left")
fig.tight_layout()
fig.savefig(OUT / "h2-cold-start.svg")
fig.savefig(OUT / "h2-cold-start.png", dpi=200)
plt.close(fig)

print("wrote", sorted(p.name for p in OUT.iterdir()))
