"""
make_category_explosion_chart.py — visualize the DTS category explosion and the manual
aggregation into legible series.

The Daily Treasury Statement reports federal cash under line-item names that Treasury
renames, splits, merges and (thanks to a parsing quirk) explodes into hundreds of
"closing balance $X" variants. This pipeline folds all of that back into a small set of
stable, economically meaningful series. The funnel below counts each layer from the real
category_data/ + the hand-curated category_map.json.

Output: charts/output/category_explosion/category_explosion.png
"""
import glob
import json
import os

import pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import Rectangle, Polygon

import os as _os, sys as _sys
_sys.path.insert(0, _os.path.join(_os.path.dirname(_os.path.abspath(__file__)), "..", "pipeline"))
import paths as P
import chartstyle  # noqa: F401  (time-series charts run edge to edge)
from category_map import CHANGE_IN_BALANCE_PREFIX, filter_excluded, load_map

HERE = os.path.dirname(os.path.abspath(__file__))
OUTDIR = os.path.join(P.CHART_OUT, "category_explosion")
os.makedirs(OUTDIR, exist_ok=True)

# ── Count each aggregation layer from the real data ───────────────────────────
df = pd.concat([pd.read_csv(f, usecols=["record_date", "transaction_catg", "transaction_type", "transaction_today_amt"])
                for f in sorted(glob.glob(os.path.join(P.RAW, "*_categories.csv")))],
               ignore_index=True)
df = filter_excluded(df)                       # drop Treasury totals, subtotals, debt rollover, transfers
raw_names = df["transaction_catg"].unique()
n_raw = len(raw_names)
n_junk = sum(str(n).startswith(CHANGE_IN_BALANCE_PREFIX) for n in raw_names)

_, cmap = load_map()
canon = pd.Series(raw_names).map(lambda n: cmap.get(n, n))
canon = canon.where(~canon.str.startswith(CHANGE_IN_BALANCE_PREFIX), CHANGE_IN_BALANCE_PREFIX)
n_canon = canon.nunique()
n_analysis = len(json.load(open(P.config("analysis_categories.json")))["categories"])

layers = [
    (n_raw, "#c0392b", "Raw Treasury line items", f"as reported — incl. {n_junk} “closing balance $X”\nparsing variants that are really one line"),
    (n_canon, "#e08a1e", "Canonical series", "after category_map.json folds renames,\nsplits and merges onto stable names"),
    (n_analysis, "#2e7d32", "Analysis categories", "curated economic series for the\nweekly/monthly fiscal tables"),
]

# ── Draw a funnel ─────────────────────────────────────────────────────────────
plt.rcParams.update({"font.size": 11, "figure.dpi": 140})
fig, ax = plt.subplots(figsize=(10, 5.6))
maxw = layers[0][0]
h = 0.56
ys = [2, 1, 0]
centers = []
for (count, color, _, _), y in zip(layers, ys):
    w = count
    ax.add_patch(Rectangle((-w / 2, y - h / 2), w, h, facecolor=color, edgecolor="white", lw=1.5, zorder=3))
    if w >= 90:   # label fits inside
        ax.text(0, y, f"{count:,}", ha="center", va="center", color="white",
                fontsize=18, fontweight="bold", zorder=4)
    else:         # narrow bar: label just left of it, in the bar colour
        ax.text(-w / 2 - 10, y, f"{count:,}", ha="right", va="center", color=color,
                fontsize=16, fontweight="bold", zorder=4)
    centers.append((w, y))

# connecting trapezoids between layers
for (w1, y1), (w2, y2) in zip(centers, centers[1:]):
    poly = Polygon([(-w1 / 2, y1 - h / 2), (w1 / 2, y1 - h / 2),
                    (w2 / 2, y2 + h / 2), (-w2 / 2, y2 + h / 2)],
                   closed=True, facecolor="#cfcfcf", alpha=0.35, edgecolor="none", zorder=1)
    ax.add_patch(poly)

# right-side labels
for (count, color, title, sub), y in zip(layers, ys):
    ax.text(maxw / 2 + 18, y + 0.07, title, ha="left", va="center", fontsize=12.5, fontweight="bold", color=color)
    ax.text(maxw / 2 + 18, y - 0.17, sub, ha="left", va="center", fontsize=9, color="#444")

# reduction call-outs between layers
for (c1, *_), (c2, *_), ymid in [(layers[0], layers[1], 1.5), (layers[1], layers[2], 0.5)]:
    ax.text(-maxw / 2 - 12, ymid, f"↓ ×{c1 / c2:.1f}", ha="right", va="center",
            fontsize=11, color="#555", fontweight="bold")

ax.set_xlim(-maxw / 2 - 90, maxw / 2 + 300)
ax.set_ylim(-0.7, 2.7)
ax.axis("off")
ax.set_title("From Treasury's raw line items to legible fiscal series",
             fontsize=14, fontweight="bold", loc="center", y=1.02)
ax.text(0.5, -0.02, "U.S. Daily Treasury Statement, 2005–2026 · counts from category_data/ + category_map.json",
        transform=ax.transAxes, ha="center", fontsize=9, color="#777")
fig.tight_layout()
path = os.path.join(OUTDIR, "category_explosion.png")
fig.savefig(path, bbox_inches="tight")
plt.close(fig)
print(f"raw={n_raw} (junk={n_junk})  canonical={n_canon}  analysis={n_analysis}")
print(f"chart -> {path}")
