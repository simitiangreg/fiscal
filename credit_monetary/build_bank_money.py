"""
build_bank_money.py — bank deposit creation, decomposed (loans vs securities)
=============================================================================
Banks create deposits (money) by expanding their balance sheet. Two channels:
  + new loans         -> loan-deposit pair created (money +)
  + securities bought -> deposit created when bought from a nonbank (money +)
  - securities sold   -> deposit destroyed (money -)
Net deposit creation = change in total bank credit = loans + securities.

H.8: Bank Credit (TOTBKCR) = Loans & Leases (TOTLL) + Securities (TOTBKCR - TOTLL).
Shown as 12-month $B flows. Output -> Images/bank_money_<today>/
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
OUT = os.path.join(HERE, "Images", f"bank_money_{dt.date.today().isoformat()}")
os.makedirs(OUT, exist_ok=True)
plt.rcParams.update({"font.size": 11, "axes.grid": True, "grid.color": "#ececec",
                     "grid.linewidth": 0.8, "figure.dpi": 130, "axes.edgecolor": "#888"})
INK = "#1b1b1b"


def fred(s):
    return pd.read_csv(os.path.join(HERE, "fred_data", f"{s}.csv"), parse_dates=["date"]).set_index("date")["value"].sort_index()


bc = fred("TOTBKCR").resample("ME").last()
ll = fred("TOTLL").resample("ME").last()
sec = bc - ll
loan_flow = ll.diff(12)
sec_flow = sec.diff(12)
net = bc.diff(12)                      # = loan_flow + sec_flow

sl = slice("2004-01", None)
x = loan_flow[sl].index
fig, ax = plt.subplots(figsize=(11.5, 6.2))
ax.fill_between(x, 0, loan_flow[sl], color="#2166ac", alpha=0.85, linewidth=0, label="Loans — deposits created by lending")
ax.fill_between(x, loan_flow[sl], (loan_flow + sec_flow)[sl], where=(sec_flow[sl] >= 0),
                color="#80b1d3", alpha=0.9, linewidth=0, label="Securities bought — deposits created")
ax.fill_between(x, loan_flow[sl], (loan_flow + sec_flow)[sl], where=(sec_flow[sl] < 0),
                color="#c0392b", alpha=0.65, linewidth=0, label="Securities sold — deposits destroyed")
ax.plot(x, net[sl], color=INK, lw=2.6, label="Net bank deposit creation (Δ bank credit)")
ax.axhline(0, color=INK, lw=0.9)
for d, t in [("2010-04-30", "FAS 166/167\n(loans on-book)"), ("2020-06-30", "COVID: PPP +\nQE deposit flood"), ("2023-04-30", "QT / SVB:\nsecurities sold")]:
    ax.axvline(pd.Timestamp(d), color="#555", lw=1.0, ls=":")
    ax.annotate(t, xy=(pd.Timestamp(d), 1), xycoords=("data", "axes fraction"),
                xytext=(4, -10), textcoords="offset points", fontsize=8, color="#555", va="top")
ax.set_title("Bank deposit (money) creation, decomposed — loans vs securities\n"
             "H.8, 12-month $B flows; net = change in total bank credit", loc="left", fontsize=12.5)
ax.set_ylabel("12-month change ($ billions)")
ax.xaxis.set_major_locator(mdates.YearLocator(2)); ax.xaxis.set_major_formatter(mdates.DateFormatter("%Y"))
for s in ("top", "right"):
    ax.spines[s].set_visible(False)
ax.legend(loc="upper left", frameon=False, fontsize=8.8, ncol=2)
fig.tight_layout(); fig.savefig(os.path.join(OUT, "bank_deposit_creation.png"), bbox_inches="tight"); plt.close(fig)
print(f"chart -> {OUT}")
print(f"  latest ({net.dropna().index[-1].date()}): loans {loan_flow.dropna().iloc[-1]:+,.0f} + securities {sec_flow.dropna().iloc[-1]:+,.0f} = net {net.dropna().iloc[-1]:+,.0f} $B")
