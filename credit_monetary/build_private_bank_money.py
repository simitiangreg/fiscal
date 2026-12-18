"""
build_private_bank_money.py — PRIVATE bank<->nonbank credit & deposit creation
==============================================================================
The banking/credit system creates a private-sector financial ASSET whenever it
extends credit to the private non-bank sector. Two fates for that credit:

  RETAINED (kept on balance sheet) -> funded by creating a DEPOSIT
     + loans held            (TOTLL)   -> loan + deposit pair
     + private securities held(OTHSEC) -> deposit created buying from a nonbank
     => stacked bars; their height = private DEPOSIT creation

  DISTRIBUTED (originate-to-distribute) -> packaged into securitized products
     and sold to the private sector; the loan leaves the balance sheet and the
     deposit is extinguished, so it is NOT deposit creation -- but it IS a
     private credit asset the system created.
     + Z.1 Issuers of ABS pool (BOGZ1FL674090005Q) -> private-label ABS/MBS

  private ASSET creation = deposit creation + distributed securitization

Deliberately EXCLUDED (govt / Fed-QE / Treasury-issuance entangled, not private):
  - banks' Treasury & agency securities (USGSEC)
  - agency & GSE-backed mortgage pools (AGSEBMPTCMAHDFS)

All quantities are 4-quarter (YoY) $B flows. Output -> Images/private_bank_money_<today>/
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
OUT = os.path.join(HERE, "Images", f"private_bank_money_{dt.date.today().isoformat()}")
os.makedirs(OUT, exist_ok=True)
plt.rcParams.update({"font.size": 11, "axes.grid": True, "grid.color": "#ececec",
                     "grid.linewidth": 0.8, "figure.dpi": 130, "axes.edgecolor": "#888"})
INK = "#1b1b1b"


def fred(s):
    return pd.read_csv(os.path.join(HERE, "fred_data", f"{s}.csv"),
                       parse_dates=["date"]).set_index("date")["value"].sort_index()


# --- quarterly, common index ---
ll  = fred("TOTLL").resample("QE").last()                 # loans held, $B
oth = fred("OTHSEC").resample("QE").last()                # private securities held, $B
abx = (fred("BOGZ1FL674090005Q") / 1000.0).resample("QE").last()  # ABS-issuer pool, millions->$B
idx = ll.index.intersection(oth.index).intersection(abx.index)
ll, oth, abx = ll.reindex(idx), oth.reindex(idx), abx.reindex(idx)

loan_flow = ll.diff(4)                       # retained loans, 4q flow
sec_flow  = oth.diff(4)                       # retained private securities, 4q flow
deposit   = (ll + oth).diff(4)                # = loan_flow + sec_flow  -> private deposit creation
distrib   = abx.diff(4)                        # distributed via private-label securitization
asset     = deposit + distrib                  # private asset creation

sl = slice("2000-01", None)
L, S = loan_flow[sl], sec_flow[sl]
x = L.index
w = 78  # bar width in days (~ one quarter)

fig, ax = plt.subplots(figsize=(12.2, 6.6))

# stacked bars = retained on balance sheet (sum to deposit-creation line)
posS = S.clip(lower=0); negS = S.clip(upper=0)
ax.bar(x, L, width=w, color="#9ecae1", edgecolor="none", label="Loans retained (held on balance sheet)")
ax.bar(x, posS, width=w, bottom=L.clip(lower=0), color="#fdae6b", edgecolor="none",
       label="Private securities retained")
ax.bar(x, negS, width=w, bottom=0, color="#fdae6b", edgecolor="none")

ax.plot(x, deposit[sl], color=INK, lw=2.6, label="Private DEPOSIT creation (retained → deposits)")
ax.plot(x, asset[sl], color="#2e7d32", lw=2.6, marker="", label="Private ASSET creation (retained + securitized & sold)")
ax.fill_between(x, deposit[sl], asset[sl], where=(asset[sl] >= deposit[sl]),
                color="#2e7d32", alpha=0.10, linewidth=0)
ax.fill_between(x, deposit[sl], asset[sl], where=(asset[sl] < deposit[sl]),
                color="#c0392b", alpha=0.12, linewidth=0)
ax.axhline(0, color=INK, lw=0.9)

# event labels placed near the curves, in open space
ax.annotate("Originate-to-distribute boom:\nmost credit securitized & sold,\nnot retained as deposits",
            xy=(pd.Timestamp("2005-12-31"), 1080), fontsize=8.4, color="#1e5a24", va="center", ha="center")
ax.annotate("Securitization pool\nruns off (2008–13)",
            xy=(pd.Timestamp("2010-06-30"), -950), fontsize=8.4, color="#a93226", va="center", ha="center")
for d, t, va in [("2020-06-30", "COVID: PPP (fiscal)\n+ reserve flood", "bottom"),
                 ("2023-03-31", "QT / SVB", "bottom")]:
    ax.axvline(pd.Timestamp(d), color="#777", lw=0.9, ls=":")
    ax.annotate(t, xy=(pd.Timestamp(d), 0.02), xycoords=("data", "axes fraction"),
                xytext=(4, 0), textcoords="offset points", fontsize=7.8, color="#666", va=va)

ax.set_title("Private bank↔nonbank credit creation — deposits vs total assets\n"
             "4-quarter $B flows. Bars = credit kept on balance sheet (→deposits); green line adds credit securitized & sold to the private sector.\n"
             "Treasury, agency & GSE securities excluded (Fed/Treasury channel stripped).",
             loc="left", fontsize=11.5)
ax.set_ylabel("4-quarter change ($ billions)")
ax.xaxis.set_major_locator(mdates.YearLocator(2)); ax.xaxis.set_major_formatter(mdates.DateFormatter("%Y"))
for s in ("top", "right"):
    ax.spines[s].set_visible(False)
ax.legend(loc="lower left", frameon=True, facecolor="white", edgecolor="#ccc",
          framealpha=0.9, fontsize=8.6, ncol=1)
fig.tight_layout(); fig.savefig(os.path.join(OUT, "private_bank_credit_creation.png"), bbox_inches="tight"); plt.close(fig)

d = deposit.dropna().index[-1]
print(f"chart -> {OUT}")
print(f"  levels ({d.date()}): loans {ll.loc[d]:,.0f} + priv sec {oth.loc[d]:,.0f}  | ABS-issuer pool {abx.loc[d]:,.0f} (distributed)")
print(f"  4q flow: loans {loan_flow.loc[d]:+,.0f} + priv sec {sec_flow.loc[d]:+,.0f} = DEPOSIT {deposit.loc[d]:+,.0f}")
print(f"           + distributed {distrib.loc[d]:+,.0f} = ASSET creation {asset.loc[d]:+,.0f} $B")
print(f"  2006Q2 boom: deposit {deposit.loc['2006-06-30']:+,.0f} vs asset {asset.loc['2006-06-30']:+,.0f} (distributed {distrib.loc['2006-06-30']:+,.0f})")
