"""
build_yoy_growth_charts.py — three YoY-growth charts for the three motivating questions
========================================================================================
1. COVID real-time outlays   — total federal outlays (non-debt), YoY
2. Tariff effect (2025)       — customs duties deposits, YoY, around the Apr-2 "Liberation Day" tariffs
3. Interest + T-bill rollover — interest on Treasury securities (cash coupon) and gross
                                marketable T-bill issuance (rollover volume), YoY

Method (same for every series, per request):
  - start from the weekly table (analysis_weekly.csv, W-FRI, $B); trim trailing partial week
  - growth rate = YoY % of the trailing 4-week sum (52-week lag).
    The 4-week sum removes the coupon/settlement-timing noise that makes raw weekly
    tariff and interest numbers unreadable (duties settle ~monthly; coupons land mid/end month).
  - raw weekly YoY is drawn faintly behind it so the smoothing is visible, not hidden.

Outputs PNGs to charts/output/yoy_growth_<today>/.
Run:  python3 build_yoy_growth_charts.py
"""
import os
import datetime as dt

import pandas as pd
import requests
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.dates as mdates

import os as _os, sys as _sys
_sys.path.insert(0, _os.path.join(_os.path.dirname(_os.path.abspath(__file__)), "..", "pipeline"))
import paths as P
import chartstyle  # noqa: F401  (time-series charts run edge to edge)
HERE = os.path.dirname(os.path.abspath(__file__))
TODAY = dt.date.today().isoformat()
OUTDIR = os.path.join(P.CHART_OUT, f"yoy_growth_{TODAY}")
os.makedirs(OUTDIR, exist_ok=True)

INK = "#1b1b1b"
RAW = "#b8b8b8"
BLUE = "#1f4e79"
ORANGE = "#c55a11"
GREEN = "#2e7d32"
plt.rcParams.update({"font.size": 11, "axes.edgecolor": "#888", "axes.grid": True,
                     "grid.color": "#e6e6e6", "grid.linewidth": 0.8, "figure.dpi": 130})

# ── Weekly levels from the analysis table ─────────────────────────────────────
w = pd.read_csv(P.derived("analysis_weekly.csv"), parse_dates=["period_end"]).set_index("period_end")
if int(w["partial"].iloc[-1]) == 1:          # drop trailing partial week so the tail isn't a fake dip
    w = w.iloc[:-1]
DATA_THROUGH = w.index[-1].date()


def yoy_trailing(level: pd.Series, n: int = 4) -> pd.Series:
    return level.rolling(n).sum().pct_change(52) * 100.0


def yoy_trailing4(level: pd.Series) -> pd.Series:
    return yoy_trailing(level, 4)


def yoy_raw(level: pd.Series) -> pd.Series:
    return level.pct_change(52) * 100.0


def style(ax):
    ax.axhline(0, color=INK, lw=0.9)
    ax.yaxis.set_major_formatter(plt.FuncFormatter(lambda v, _: f"{v:+.0f}%"))
    ax.xaxis.set_major_locator(mdates.YearLocator())
    ax.xaxis.set_major_formatter(mdates.DateFormatter("%Y"))
    for s in ("top", "right"):
        ax.spines[s].set_visible(False)


def event(ax, date, text, color=INK):
    d = pd.Timestamp(date)
    ax.axvline(d, color=color, lw=1.1, ls="--", alpha=0.7)
    ax.annotate(text, xy=(d, 1), xycoords=("data", "axes fraction"),
                xytext=(5, -12), textcoords="offset points", fontsize=9,
                color=color, rotation=0, va="top", ha="left")


# ── Chart 1 — COVID real-time outlays ─────────────────────────────────────────
s = w.loc["2018-06":"2022-06", "outlays_total"]
full = w["outlays_total"]
g, gr = yoy_trailing4(full).loc[s.index], yoy_raw(full).loc[s.index]
fig, ax = plt.subplots(figsize=(10, 5.2))
ax.plot(gr.index, gr, color=RAW, lw=1.0, label="raw weekly YoY")
ax.plot(g.index, g, color=BLUE, lw=2.4, label="YoY of trailing 4-wk sum")
ax.axvline(pd.Timestamp("2020-03-27"), color="#a00", lw=1.1, ls="--", alpha=0.7)
event(ax, "2020-03-13", "COVID emergency (Mar 13)\n+ CARES Act (Mar 27)", color="#a00")
ax.set_title("1 · Total federal outlays (non-debt), year-over-year growth\n"
             "Daily Treasury Statement, weekly — the real-time COVID spending surge", loc="left", fontsize=12.5, color=INK)
ax.set_ylabel("YoY growth")
ax.legend(loc="upper left", frameon=False, fontsize=9)
peak = g.idxmax()
ax.annotate(f"peak {g.max():+.0f}%\n({peak.date()})", xy=(peak, g.max()),
            xytext=(10, -4), textcoords="offset points", fontsize=9, color=BLUE)
style(ax)
fig.tight_layout()
fig.savefig(os.path.join(OUTDIR, "1_covid_outlays_yoy.png"), bbox_inches="tight")
plt.close(fig)

# ── Chart 2 — Tariff effect ───────────────────────────────────────────────────
s = w.loc["2023-01":, "tariffs"]
full = w["tariffs"]
g, gr = yoy_trailing4(full).loc[s.index], yoy_raw(full).loc[s.index]
fig, ax = plt.subplots(figsize=(10, 5.2))
ax.plot(gr.index, gr, color=RAW, lw=1.0, label="raw weekly YoY")
ax.plot(g.index, g, color=ORANGE, lw=2.4, label="YoY of trailing 4-wk sum")
event(ax, "2025-04-02", '"Liberation Day"\ntariffs (Apr 2)', color="#7a3b00")
ax.set_title("2 · Customs duties (tariff receipts), year-over-year growth\n"
             "DTS deposits, weekly — the 2025 tariff step-up", loc="left", fontsize=12.5, color=INK)
ax.set_ylabel("YoY growth")
ax.legend(loc="upper left", frameon=False, fontsize=9)
last = g.dropna().iloc[-1]
ax.annotate(f"latest {last:+.0f}%", xy=(g.dropna().index[-1], last),
            xytext=(-4, 8), textcoords="offset points", fontsize=9, color=ORANGE, ha="right")
style(ax)
fig.tight_layout()
fig.savefig(os.path.join(OUTDIR, "2_tariffs_yoy.png"), bbox_inches="tight")
plt.close(fig)

# ── T-bill rollover: gross marketable bill issuance (Table III-B) ─────────────
URL = "https://api.fiscaldata.treasury.gov/services/api/fiscal_service/v1/accounting/dts/public_debt_transactions"
rows, page = [], 1
while True:
    r = requests.get(URL, params={"fields": "record_date,transaction_type,security_market,security_type,transaction_today_amt",
                                  "filter": "transaction_type:eq:Issues,security_market:eq:Marketable,security_type:eq:Bills",
                                  "sort": "record_date", "page[size]": 10000, "page[number]": page}, timeout=60)
    r.raise_for_status()
    d = r.json(); rows += d["data"]
    if len(rows) >= d["meta"]["total-count"] or not d["data"]:
        break
    page += 1
b = pd.DataFrame(rows)
b["record_date"] = pd.to_datetime(b["record_date"])
b["amt"] = pd.to_numeric(b["transaction_today_amt"], errors="coerce")
bill_wk = b.groupby("record_date")["amt"].sum().resample("W-FRI").sum() / 1000.0   # $B/wk
bill_wk = bill_wk.loc[:str(DATA_THROUGH)]

# ── Chart 3 — Interest outlays + T-bill rollover ──────────────────────────────
int_full = w["interest"]
win = slice("2022-01", None)
# interest coupons land on ~2 days/month, so a 13-week (quarterly) sum is needed to
# hold a stable number of coupon events before taking YoY; bills use the same window.
gi = yoy_trailing(int_full, 13).loc[win]
gb = yoy_trailing(bill_wk, 13).reindex(int_full.index).loc[win]
fig, ax = plt.subplots(figsize=(10, 5.2))
ax.plot(gi.index, gi, color=GREEN, lw=2.4, label="interest on Treasury securities (cash coupon)")
ax.plot(gb.index, gb, color=BLUE, lw=2.2, label="gross T-bill issuance (rollover volume)")
event(ax, "2022-03-16", "Fed hiking\nbegins", color="#444")
ax.set_title("3 · Interest outlays & T-bill rollover, year-over-year growth\n"
             "DTS, weekly (YoY of trailing 13-wk sum) — the higher-rates era", loc="left", fontsize=12.5, color=INK)
ax.set_ylabel("YoY growth")
ax.legend(loc="upper right", frameon=False, fontsize=9)
lo = float(pd.concat([gi, gb]).min()); hi = float(pd.concat([gi, gb]).max())
ax.set_ylim(min(-20, lo * 1.2), hi * 1.2 + 5)
style(ax)
fig.tight_layout()
fig.savefig(os.path.join(OUTDIR, "3_interest_tbill_rollover_yoy.png"), bbox_inches="tight")
plt.close(fig)

# ── Console summary ───────────────────────────────────────────────────────────
print(f"data through: {DATA_THROUGH}")
print(f"charts -> {OUTDIR}")
o = yoy_trailing4(w['outlays_total'])
print(f"  [1] outlays YoY  peak {o.max():+.0f}% ({o.idxmax().date()}),  latest {o.dropna().iloc[-1]:+.0f}%")
t = yoy_trailing4(w['tariffs'])
print(f"  [2] tariffs YoY  latest {t.dropna().iloc[-1]:+.0f}%,  peak {t.max():+.0f}% ({t.idxmax().date()})")
print(f"  [3] interest YoY latest {yoy_trailing(int_full, 13).dropna().iloc[-1]:+.0f}% (13-wk),  "
      f"t-bill issuance YoY latest {yoy_trailing(bill_wk, 13).dropna().iloc[-1]:+.0f}% (13-wk)")
print(f"      gross t-bill issuance last 4 wks: ${bill_wk.tail(4).sum():,.0f}B")
