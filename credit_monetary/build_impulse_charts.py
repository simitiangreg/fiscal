"""
build_impulse_charts.py — fiscal impulse (decomposed) and credit impulse
=========================================================================
Fiscal impulse: the net cash the Treasury injects (outlays - receipts), as % of GDP,
  trailing-12-month (kills DTS seasonality), decomposed into category contributions.
  Source: analysis_monthly.csv (DTS) + nominal GDP (FRED).

Credit impulse (Biggs-Mayer-Pick): the CHANGE in the flow of new credit, as % of GDP.
  impulse_t = Δ4q( Δ4q credit stock ) / nominal GDP.  A rising impulse adds to demand
  growth even if the credit *stock* is still growing slowly.
  Broad measure: BIS total credit to US private non-financial sector (CRDQUSAPABIS, quarterly)
  — the right aggregate because most US credit is market-based, not bank loans.
  Bank-credit proxy (TOTBKCR, monthly) shown faintly: timely but ~1/3 of total credit.

Outputs -> Images/impulse_<today>/
Run:  python3 build_impulse_charts.py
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
FRED = os.path.join(HERE, "fred_data")
OUT = os.path.join(HERE, "Images", f"impulse_{dt.date.today().isoformat()}")
os.makedirs(OUT, exist_ok=True)
plt.rcParams.update({"font.size": 11, "axes.grid": True, "grid.color": "#ececec",
                     "grid.linewidth": 0.8, "figure.dpi": 130, "axes.edgecolor": "#888"})
INK = "#1b1b1b"


def fred(sid):
    return pd.read_csv(os.path.join(FRED, f"{sid}.csv"), parse_dates=["date"]).set_index("date")["value"].sort_index()


# ── Fiscal impulse decomposition ──────────────────────────────────────────────
m = pd.read_csv(os.path.join(DERIVED, "analysis_monthly.csv"), parse_dates=["period_end"]).set_index("period_end")
gdp_q = fred("GDP")                                   # nominal GDP, SAAR $B, quarterly
gdp_m = gdp_q.resample("ME").last().reindex(pd.date_range(gdp_q.index.min(), m.index.max(), freq="ME")).ffill()
gdp_m = gdp_m.reindex(m.index, method="ffill")

TTM = lambda s: s.rolling(12).sum()
pct = lambda s: (TTM(s) / gdp_m * 100.0)

m["income_support"] = m[["unemployment", "snap", "ssi", "veterans", "tax_refunds"]].sum(axis=1)
OUT_GROUPS = [("Social Security", "social_security", "#2166ac"),
              ("Health (Medicare+Medicaid)", "health", "#4393c3"),
              ("Defense", "defense_total", "#5aae61"),
              ("Net interest", "interest", "#d6604d"),
              ("Income support & benefits", "income_support", "#f4a582"),
              ("Federal salaries", "federal_salaries", "#9970ab")]
named_out = [k for _, k, _ in OUT_GROUPS]
m["other_outlays"] = m["outlays_total"] - m[named_out].sum(axis=1)
OUT_GROUPS.append(("Other outlays", "other_outlays", "#bdbdbd"))

m["other_receipts"] = m["receipts_total"] - m["tax_receipts"] - m["tariffs"]
REC_GROUPS = [("Taxes", "tax_receipts", "#1b7837"),
              ("Tariffs (customs)", "tariffs", "#c55a11"),
              ("Other receipts", "other_receipts", "#8c8c8c")]

x = m.index
fig, ax = plt.subplots(figsize=(11.5, 6.2))
base = pd.Series(0.0, index=x)
for label, key, c in OUT_GROUPS:
    v = pct(m[key])
    ax.fill_between(x, base, base + v, color=c, label=label, linewidth=0)
    base = base + v
base = pd.Series(0.0, index=x)
for label, key, c in REC_GROUPS:
    v = -pct(m[key])
    ax.fill_between(x, base, base + v, color=c, label=label, linewidth=0, alpha=0.9)
    base = base + v
net = pct(m["net_impulse"])
ax.plot(x, net, color=INK, lw=2.4, label="Net fiscal impulse (deficit)")
ax.axhline(0, color=INK, lw=0.9)
ax.axvline(pd.Timestamp("2023-10-02"), color="#555", lw=1.0, ls=":")
ax.annotate("Oct-2023: DoD pay/retirement moved\nout of 'Other' into Defense (split only)",
            xy=(pd.Timestamp("2023-10-02"), ax.get_ylim()[1]), xytext=(-150, -6),
            textcoords="offset points", fontsize=8, color="#555", va="top")
ax.set_xlim(pd.Timestamp("2007-01-01"), x.max())
ax.yaxis.set_major_formatter(plt.FuncFormatter(lambda v, _: f"{v:+.0f}%"))
ax.set_ylabel("% of GDP  (trailing 12 months)")
ax.set_title("Fiscal impulse, decomposed — U.S. Treasury cash flows as % of GDP\n"
             "outlays (above 0) minus receipts (below 0); black line = net injection (the deficit)",
             loc="left", fontsize=12.5, color=INK)
ax.xaxis.set_major_locator(mdates.YearLocator(2))
ax.xaxis.set_major_formatter(mdates.DateFormatter("%Y"))
for s in ("top", "right"):
    ax.spines[s].set_visible(False)
ax.legend(loc="upper left", ncol=2, frameon=False, fontsize=8.5)
fig.tight_layout()
fig.savefig(os.path.join(OUT, "fiscal_impulse_decomposition.png"), bbox_inches="tight")
plt.close(fig)

# ── Credit impulse ────────────────────────────────────────────────────────────
C = fred("CRDQUSAPABIS")                               # broad private non-fin credit, $B, quarterly
gq = gdp_q.copy()
cq = pd.concat({"C": C, "GDP": gq}, axis=1).dropna()
flow = cq["C"].diff(4)                                  # annual net new credit, $B
ci = (flow.diff(4) / cq["GDP"] * 100.0)                 # credit impulse, % of GDP

# Core bank-credit impulse: H.8 loans & leases, break- & PPP-adjusted (monthly).
# (1) break-adjust via the Fed's break-adjusted % change (FAS 166/167, M&A removed),
#     chained to a level anchored to the raw level pre-break;
# (2) subtract an approximate PPP-outstanding path (fiscal; the Fed does NOT remove it).
raw = fred("TOTLL").resample("ME").last()
g = fred("H8B1020NCBCMG").resample("ME").last()                        # Fed break-adj % chg, annual rate
idx = ((1 + g / 100.0) ** (1 / 12.0)).reindex(raw.index).fillna(1.0).cumprod()
B = idx / idx.loc["2007-01-31"] * raw.loc["2007-01-31"]                # break-adjusted level
PPP = {"2020-03-31": 0, "2020-04-30": 320, "2020-05-31": 480, "2020-06-30": 525, "2020-09-30": 505,
       "2020-12-31": 480, "2021-03-31": 470, "2021-06-30": 400, "2021-09-30": 280, "2021-12-31": 150,
       "2022-03-31": 60, "2022-06-30": 20, "2022-12-31": 0}  # $B on bank books, SBA milestones (approx)
ppp = pd.Series({pd.Timestamp(k): v for k, v in PPP.items()}).reindex(B.index).interpolate(limit_area="inside").fillna(0.0)
B = B - ppp                                                           # core organic bank lending
gdp_mb = gdp_q.resample("ME").last().ffill().reindex(B.index).ffill()  # dense monthly nominal GDP
flow_b = B.diff(12)
ci_b = (flow_b.diff(12) / gdp_mb * 100.0)

# real GDP growth (YoY) for context
g_yoy = fred("GDPC1").pct_change(4, fill_method=None) * 100.0

fig, ax = plt.subplots(figsize=(11.5, 6.2))
ax.fill_between(ci.index, 0, ci, where=ci >= 0, color="#2166ac", alpha=0.85, linewidth=0)
ax.fill_between(ci.index, 0, ci, where=ci < 0, color="#b2182b", alpha=0.85, linewidth=0)
ax.plot(ci.index, ci, color="#0b3d66", lw=1.6, label="Credit impulse — broad (BIS private non-fin credit)")
ax.plot(ci_b.index, ci_b, color="#e6820a", lw=1.8, ls="-", zorder=5, label="Core bank-credit impulse — H.8 loans, break- & PPP-adjusted")
ax.axhline(0, color=INK, lw=0.9)
ax2 = ax.twinx()
ax2.plot(g_yoy.index, g_yoy, color="#5aae61", lw=1.4, alpha=0.9, label="Real GDP growth, YoY (right)")
ax2.set_ylabel("Real GDP growth YoY (%)", color="#3d7a46")
ax2.tick_params(axis="y", colors="#3d7a46")
ax2.grid(False)
ax.set_xlim(pd.Timestamp("1998-01-01"), max(ci.index.max(), ci_b.index.max()))
ax.set_ylabel("Credit impulse (% of GDP)")
ax.yaxis.set_major_formatter(plt.FuncFormatter(lambda v, _: f"{v:+.0f}%"))
ax.set_title("Credit impulse — the change in the flow of new credit, as % of GDP\n"
             "Biggs-Mayer-Pick; broad private credit leads/coincides with demand growth",
             loc="left", fontsize=12.5, color=INK)
ax.xaxis.set_major_locator(mdates.YearLocator(3))
ax.xaxis.set_major_formatter(mdates.DateFormatter("%Y"))
for s in ("top",):
    ax.spines[s].set_visible(False)
l1, lab1 = ax.get_legend_handles_labels()
l2, lab2 = ax2.get_legend_handles_labels()
ax.legend(l1 + l2, lab1 + lab2, loc="lower left", frameon=False, fontsize=8.5)
fig.tight_layout()
fig.savefig(os.path.join(OUT, "credit_impulse.png"), bbox_inches="tight")
plt.close(fig)

# ── console ───────────────────────────────────────────────────────────────────
print(f"charts -> {OUT}")
print(f"  fiscal: net impulse latest {net.dropna().iloc[-1]:+.1f}% of GDP ({net.dropna().index[-1].date()}); "
      f"TTM outlays {pct(m['outlays_total']).dropna().iloc[-1]:.1f}%, receipts {pct(m['receipts_total']).dropna().iloc[-1]:.1f}%")
print(f"  credit impulse (broad) latest {ci.dropna().iloc[-1]:+.1f}% of GDP ({ci.dropna().index[-1].date()}); "
      f"prior {ci.dropna().iloc[-2]:+.1f}%")
print(f"  core bank-credit impulse (H.8, break- & PPP-adj) latest {ci_b.dropna().iloc[-1]:+.1f}% ({ci_b.dropna().index[-1].date()})")
