"""
build_credit_fixes.py — two illustrative charts, one per H.8 adjustment
=======================================================================
1. FAS 166/167 (Mar 2010): raw YoY growth vs Fed break-adjusted YoY growth.
   Break-adjusted level reconstructed by chaining the Fed's break-adjusted
   % -change series (H8B1020NCBCMG), which strips the consolidation while
   keeping organic growth.
2. PPP (2020-22): raw C&I loans vs C&I minus an approximate PPP-outstanding path
   (SBA milestones). PPP is real lending the Fed break-adjustment does NOT remove,
   so it must be subtracted separately as a fiscal item.

Outputs -> Images/credit_fixes_<today>/
"""
import datetime as dt
import os

import numpy as np
import pandas as pd
import requests
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import sys as _sys, os as _os
_sys.path.insert(0, _os.path.join(_os.path.dirname(_os.path.abspath(__file__)), "..", "pipeline"))
import chartstyle  # noqa: F401  (time-series charts run edge to edge)
import matplotlib.dates as mdates

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "Images", f"credit_fixes_{dt.date.today().isoformat()}")
os.makedirs(OUT, exist_ok=True)
KEY = open(os.path.join(HERE, "fred_api_key.txt")).read().strip()
plt.rcParams.update({"font.size": 11, "axes.grid": True, "grid.color": "#ececec",
                     "grid.linewidth": 0.8, "figure.dpi": 130, "axes.edgecolor": "#888"})
INK, RAW, FIX = "#1b1b1b", "#c0392b", "#1f4e79"


def api(sid):
    o = requests.get("https://api.stlouisfed.org/fred/series/observations",
                     params={"series_id": sid, "api_key": KEY, "file_type": "json"}, timeout=30).json()["observations"]
    d = pd.DataFrame(o); d = d[d["value"] != "."]
    d["value"] = pd.to_numeric(d["value"]); d["date"] = pd.to_datetime(d["date"])
    return d.set_index("date")["value"].sort_index()


def disk(sid):
    return pd.read_csv(os.path.join(HERE, "fred_data", f"{sid}.csv"), parse_dates=["date"]).set_index("date")["value"].sort_index()


def style(ax, pct=True):
    for s in ("top", "right"):
        ax.spines[s].set_visible(False)
    ax.axhline(0, color=INK, lw=0.8)
    if pct:
        ax.yaxis.set_major_formatter(plt.FuncFormatter(lambda v, _: f"{v:+.0f}%"))


# ── Chart 1: FAS 166/167 — raw vs break-adjusted growth ───────────────────────
raw = disk("TOTLL").resample("ME").last()
raw_yoy = raw.pct_change(12) * 100
fed = api("H8B1020NCBCMG").resample("ME").last()           # Fed break-adj % chg, annual rate
factor = (1 + fed / 100.0) ** (1 / 12.0)                    # -> monthly growth factor
idx = factor.reindex(raw.index).fillna(1.0).cumprod()
anchor = "2007-01-31"
adj = idx / idx.loc[anchor] * raw.loc[anchor]              # break-adjusted level, anchored to raw pre-break
adj_yoy = adj.pct_change(12) * 100

fig, ax = plt.subplots(figsize=(10, 5.2))
sl = slice("2008-01", "2013-06")
ax.axvspan(pd.Timestamp("2010-03-31"), pd.Timestamp("2011-03-31"), color="#f2d7d5", alpha=0.6)
ax.plot(raw_yoy[sl].index, raw_yoy[sl], color=RAW, lw=2.4, label="Raw (contains the consolidation)")
ax.plot(adj_yoy[sl].index, adj_yoy[sl], color=FIX, lw=2.4, label="Fed break-adjusted (organic growth kept)")
ax.annotate("FAS 166/167 consolidation (Mar 2010):\n+$415B of securitized loans back on-book\n→ spurious +~7pp for a full year",
            xy=(pd.Timestamp("2010-07-31"), raw_yoy.loc["2010-07-31"]), xytext=(10, 60),
            textcoords="offset points", fontsize=8.5, color=RAW,
            arrowprops=dict(arrowstyle="->", color=RAW, lw=1))
ax.set_title("Fix 1 · FAS 166/167 — use the Fed's break-adjusted growth\n"
             "Loans & Leases, 12-month growth; shaded = the contaminated window", loc="left", fontsize=12)
ax.set_ylabel("YoY growth")
ax.legend(loc="upper left", frameon=False, fontsize=9)
ax.xaxis.set_major_locator(mdates.YearLocator()); ax.xaxis.set_major_formatter(mdates.DateFormatter("%Y"))
style(ax)
fig.tight_layout(); fig.savefig(os.path.join(OUT, "fix1_fas166_167.png"), bbox_inches="tight"); plt.close(fig)

# ── Chart 2: PPP — raw C&I vs PPP-subtracted ──────────────────────────────────
ci = disk("BUSLOANS").resample("ME").last()
# approximate PPP balances on bank books, $B (SBA program milestones; stylized)
pts = {"2020-03-31": 0, "2020-04-30": 320, "2020-05-31": 480, "2020-06-30": 525,
       "2020-09-30": 505, "2020-12-31": 480, "2021-03-31": 470, "2021-06-30": 400,
       "2021-09-30": 280, "2021-12-31": 150, "2022-03-31": 60, "2022-06-30": 20, "2022-12-31": 0}
ppp = pd.Series({pd.Timestamp(k): v for k, v in pts.items()}).reindex(ci.index).interpolate(limit_area="inside").fillna(0.0)
ci_adj = ci - ppp

fig, ax = plt.subplots(figsize=(10, 5.2))
sl = slice("2018-01", "2024-06")
ax.plot(ci[sl].index, ci[sl], color=RAW, lw=2.4, label="Raw C&I loans (BUSLOANS)")
ax.plot(ci_adj[sl].index, ci_adj[sl], color=FIX, lw=2.4, label="C&I minus PPP (fiscal) path")
ax.fill_between(ppp[sl].index, ci_adj[sl], ci[sl], color="#f6b26b", alpha=0.45, label="PPP (≈$525B peak, forgiven by 2022)")
ax.set_title("Fix 2 · PPP — subtract it from C&I\n"
             "PPP loans were forgivable fiscal transfers booked as C&I; a bump-and-drain, not credit", loc="left", fontsize=12)
ax.set_ylabel("$ billions")
ax.legend(loc="upper left", frameon=False, fontsize=9)
ax.xaxis.set_major_locator(mdates.YearLocator()); ax.xaxis.set_major_formatter(mdates.DateFormatter("%Y"))
style(ax, pct=False)
fig.tight_layout(); fig.savefig(os.path.join(OUT, "fix2_ppp.png"), bbox_inches="tight"); plt.close(fig)

print(f"charts -> {OUT}")
print(f"  fix1: raw YoY peak in window {raw_yoy['2010-03':'2011-02'].max():.1f}% vs break-adj {adj_yoy['2010-03':'2011-02'].mean():.1f}% avg")
print(f"  fix2: C&I raw peak {ci['2020'].max():,.0f}B -> PPP-adj {ci_adj['2020'].max():,.0f}B; PPP peak {ppp.max():,.0f}B")
