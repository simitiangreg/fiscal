"""
build_fiscal_monetary.py — credit growth, and combined fiscal+monetary vs inflation
====================================================================================
Chart A: credit growth (broad private non-financial credit, YoY).
Chart B: total demand injection = fiscal + monetary, both as % of GDP (flows / YoY
         changes of the underlying stocks), vs core inflation on the RHS.
           fiscal  = TTM federal deficit / GDP   (TGA cash deficit, from the DTS)
           monetary= TTM new private credit / GDP (= YoY change in the credit stock)
           added   = fiscal + monetary = total new credit+fiscal into the economy / yr

Outputs -> Images/fiscal_monetary_<today>/
"""
import datetime as dt
import os

import pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import sys as _sys, os as _os
_sys.path.insert(0, _os.path.join(_os.path.dirname(_os.path.abspath(__file__)), "..", "pipeline"))
import chartstyle  # noqa: F401  (time-series charts run edge to edge)
import matplotlib.dates as mdates

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)                 # project root
DERIVED = os.path.join(ROOT, "data", "derived")   # holds analysis_monthly.csv
OUT = os.path.join(HERE, "Images", f"fiscal_monetary_{dt.date.today().isoformat()}")
os.makedirs(OUT, exist_ok=True)
plt.rcParams.update({"font.size": 11, "axes.grid": True, "grid.color": "#ececec",
                     "grid.linewidth": 0.8, "figure.dpi": 130, "axes.edgecolor": "#888"})
INK = "#1b1b1b"


def fred(s):
    return pd.read_csv(os.path.join(HERE, "fred_data", f"{s}.csv"), parse_dates=["date"]).set_index("date")["value"].sort_index()


# ── Chart A: credit growth (broad private non-financial credit, YoY) ───────────
C = fred("CRDQUSAPABIS")                      # quarterly, $B
cg = C.pct_change(4) * 100
fig, ax = plt.subplots(figsize=(10, 5.0))
ax.fill_between(cg.index, 0, cg, color="#2166ac", alpha=0.85, linewidth=0)
ax.plot(cg.index, cg, color="#0b3d66", lw=1.6)
ax.axhline(0, color=INK, lw=0.8)
ax.set_xlim(pd.Timestamp("1990-01-01"), cg.index.max())
ax.yaxis.set_major_formatter(plt.FuncFormatter(lambda v, _: f"{v:+.0f}%"))
ax.set_ylabel("YoY growth")
ax.set_title("Credit growth — U.S. private non-financial credit, year-over-year\n"
             "FRED: CRDQUSAPABIS (BIS, total credit to private non-financial sector, $B, quarterly)",
             loc="left", fontsize=12)
ax.xaxis.set_major_locator(mdates.YearLocator(3)); ax.xaxis.set_major_formatter(mdates.DateFormatter("%Y"))
for s in ("top", "right"):
    ax.spines[s].set_visible(False)
fig.tight_layout(); fig.savefig(os.path.join(OUT, "credit_growth.png"), bbox_inches="tight"); plt.close(fig)

# ── Chart B: fiscal + monetary added, vs inflation ────────────────────────────
m = pd.read_csv(os.path.join(DERIVED, "analysis_monthly.csv"), parse_dates=["period_end"]).set_index("period_end")
gdp_q = fred("GDP")
gdp_m = gdp_q.resample("ME").last().ffill().reindex(m.index, method="ffill")

fiscal = (m["net_impulse"].rolling(12).sum() / gdp_m * 100.0)          # TGA deficit, % GDP (monthly)

cq = pd.concat({"C": C, "G": gdp_q}, axis=1).dropna()
credit_q = (cq["C"].diff(4) / cq["G"] * 100.0)                        # new private credit, % GDP (quarterly)
credit = credit_q.resample("ME").last().ffill().reindex(m.index, method="ffill")  # densify quarterly->monthly

combined = fiscal + credit
infl = fred("PCEPILFE").pct_change(12) * 100.0                        # core PCE inflation, YoY
infl = infl.reindex(m.index, method="ffill")

sl = slice("2007-01", None)
fig, ax = plt.subplots(figsize=(11.5, 6.2))
ax.fill_between(fiscal[sl].index, 0, fiscal[sl], color="#c55a11", alpha=0.35, label="Fiscal — TGA deficit (% GDP)")
ax.fill_between(credit[sl].index, fiscal[sl], (fiscal + credit)[sl], color="#2166ac", alpha=0.35, label="Monetary — new private credit (% GDP)")
ax.plot(combined[sl].index, combined[sl], color=INK, lw=2.6, label="Fiscal + monetary = total injection (% GDP)")
ax.axhline(0, color=INK, lw=0.8)
ax2 = ax.twinx()
ax2.plot(infl[sl].index, infl[sl], color="#8e44ad", lw=2.2, label="Core PCE inflation, YoY (right)")
ax2.set_ylabel("Core PCE inflation YoY (%)", color="#6c3483"); ax2.tick_params(axis="y", colors="#6c3483"); ax2.grid(False)
ax.set_ylabel("% of GDP (flows / YoY changes)")
ax.yaxis.set_major_formatter(plt.FuncFormatter(lambda v, _: f"{v:+.0f}%"))
ax.set_title("Fiscal + monetary injection vs inflation\n"
             "TGA cash deficit + new private credit, both % of GDP; core PCE on the right", loc="left", fontsize=12.5)
ax.xaxis.set_major_locator(mdates.YearLocator(2)); ax.xaxis.set_major_formatter(mdates.DateFormatter("%Y"))
for s in ("top",):
    ax.spines[s].set_visible(False)
l1, a1 = ax.get_legend_handles_labels(); l2, a2 = ax2.get_legend_handles_labels()
ax.legend(l1 + l2, a1 + a2, loc="upper center", ncol=2, frameon=False, fontsize=8.8)
fig.tight_layout(); fig.savefig(os.path.join(OUT, "fiscal_monetary_vs_inflation.png"), bbox_inches="tight"); plt.close(fig)

print(f"charts -> {OUT}")
print(f"  credit growth (CRDQUSAPABIS) latest {cg.dropna().iloc[-1]:+.1f}% YoY ({cg.dropna().index[-1].date()})")
print(f"  fiscal {fiscal.dropna().iloc[-1]:+.1f}% + monetary {credit.dropna().iloc[-1]:+.1f}% = combined {combined.dropna().iloc[-1]:+.1f}% of GDP")
print(f"  core PCE inflation latest {infl.dropna().iloc[-1]:+.1f}% YoY")
