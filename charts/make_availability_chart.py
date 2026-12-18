"""Category availability: one row per raw DTS line, one column per month, filled when reported."""
import glob, os
import numpy as np, pandas as pd
import matplotlib; matplotlib.use("Agg")
import matplotlib.pyplot as plt, matplotlib.dates as mdates
import os as _os, sys as _sys
_sys.path.insert(0, _os.path.join(_os.path.dirname(_os.path.abspath(__file__)), "..", "pipeline"))
import paths as P
import chartstyle  # noqa: F401  (time-series charts run edge to edge)
from category_map import CHANGE_IN_BALANCE_PREFIX

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(P.SAMPLE_CHARTS, "full_sample_2005_2026", "00_category_availability.png")

df = pd.concat(pd.read_csv(f, usecols=["record_date", "transaction_catg", "transaction_type"])
               for f in glob.glob(os.path.join(P.RAW, "*_categories.csv")))
df["record_date"] = pd.to_datetime(df["record_date"])
df = df[df["transaction_catg"].notna()]
cib = df["transaction_catg"].str.startswith(CHANGE_IN_BALANCE_PREFIX)
df.loc[cib, "transaction_catg"] = CHANGE_IN_BALANCE_PREFIX      # fold parsing variants
df["m"] = df["record_date"].dt.to_period("M").dt.to_timestamp()

pres = df.groupby(["transaction_type", "transaction_catg", "m"]).size().reset_index()
first = pres.groupby(["transaction_type", "transaction_catg"])["m"].min().rename("first")
last = pres.groupby(["transaction_type", "transaction_catg"])["m"].max().rename("last")
rows = pd.concat([first, last], axis=1).reset_index()
rows["side"] = (rows["transaction_type"] == "Withdrawals").astype(int)
rows = rows.sort_values(["side", "first", "last"]).reset_index(drop=True)
months = pd.date_range(df["m"].min(), df["m"].max(), freq="MS")

grid = np.full((len(rows), len(months)), np.nan)
key = {(t, c): i for i, (t, c) in enumerate(zip(rows["transaction_type"], rows["transaction_catg"]))}
col = {m: j for j, m in enumerate(months)}
for t, c, m, _ in pres.itertuples(index=False):
    grid[key[(t, c)], col[m]] = 0 if t == "Deposits" else 1

count = (~np.isnan(grid)).sum(axis=0)
fig, (a0, a1) = plt.subplots(2, 1, figsize=(15, 14), sharex=True, height_ratios=[1, 5])
a0.step(months, count, where="post", color="#1f4e79", lw=2)
a0.set_ylabel("lines reported"); a0.set_ylim(bottom=0)
for sp in ("top", "right"):
    a0.spines[sp].set_visible(False)
a0.grid(axis="y", color="#e6e6e6")
a0.set_title("Daily Treasury Statement line items in use each month", fontweight="bold", fontsize=15)

cmap = matplotlib.colors.ListedColormap(["#2e7d32", "#c0392b"])
x0, x1 = mdates.date2num(months[0]), mdates.date2num(months[-1] + pd.offsets.MonthEnd(1))
a1.imshow(grid, aspect="auto", interpolation="nearest", cmap=cmap, vmin=0, vmax=1,
          extent=[x0, x1, len(rows), 0])
split = int((rows["side"] == 0).sum())
a1.axhline(split, color="black", lw=0.8)
a1.set_yticks([split / 2, split + (len(rows) - split) / 2])
a1.set_yticklabels([f"Deposits\n{split} lines", f"Withdrawals\n{len(rows) - split} lines"], fontsize=12)
a1.xaxis_date(); a1.xaxis.set_major_locator(mdates.YearLocator(2))
a1.xaxis.set_major_formatter(mdates.DateFormatter("%Y"))
for k, d in enumerate(["2012-10-01", "2022-04-18", "2023-02-14", "2023-10-02"]):
    for a in (a0, a1):
        a.axvline(pd.Timestamp(d), color="black", lw=0.8, ls=":")
    a0.annotate(pd.Timestamp(d).strftime("%b %Y"), (pd.Timestamp(d), a0.get_ylim()[1]),
                xytext=(3, -12 - 14 * (k % 3)), textcoords="offset points", fontsize=9,
                ha="right" if k in (1, 2) else "left")
fig.tight_layout()
fig.savefig(OUT, dpi=150, bbox_inches="tight")
print(OUT, len(rows), "lines")
