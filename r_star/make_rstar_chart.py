"""Build r vs r* evolution chart with HLW real-time vintages and revisions.
Inputs (all in this folder): HLW real-time and current workbooks, Cho-Williams chart data.
Outputs: rstar_evolution.png, rstar_panel_data.csv
"""
import datetime as dt
import openpyxl, pandas as pd, numpy as np
import matplotlib; matplotlib.use("Agg")
import matplotlib.pyplot as plt
import sys as _sys, os as _os
_sys.path.insert(0, _os.path.join(_os.path.dirname(_os.path.abspath(__file__)), "..", "pipeline"))
import chartstyle  # noqa: F401  (time-series charts run edge to edge)
from matplotlib import cm, colors

HERE = "."
RT  = f"{HERE}/Holston_Laubach_Williams_real_time_estimates.xlsx"
CUR = f"{HERE}/Holston_Laubach_Williams_current_estimates.xlsx"
CW  = f"{HERE}/data/cho_williams_2025_chart_data/LSE_2025_ChoWilliams_ComparingApplestoApples_data.xlsx"

def us_rstar(ws):
    rows = list(ws.iter_rows(values_only=True))
    hdr = rows[4]; col = hdr.index("Natural Rate (r*)")   # US is first col under the group
    out = {}
    for r in rows[6:]:
        if isinstance(r[0], dt.datetime) and isinstance(r[col], (int, float)):
            out[pd.Timestamp(r[0])] = r[col]
    return pd.Series(out)

# --- vintages
wb = openpyxl.load_workbook(RT, read_only=True)
vint = {}
for n in wb.sheetnames:
    if n[:2] == "20":
        vint[pd.Period(n, "Q").to_timestamp()] = us_rstar(wb[n])
vintages = pd.DataFrame(vint).sort_index(axis=1)          # rows=obs quarter, cols=vintage
current = vintages.iloc[:, -1].dropna()
first_release = pd.Series({v: vintages[v].dropna().iloc[-1] for v in vintages.columns})

# --- Cho-Williams diagonal (combined published + synthetic real-time r*)
wbc = openpyxl.load_workbook(CW, read_only=True)
cw = pd.Series({pd.Timestamp(r[0]): r[1] for r in wbc["Chart 1"].iter_rows(values_only=True)
                if isinstance(r[0], dt.datetime)})

# --- real fed funds rate (HLW definition: nominal FFR minus expected inflation)
wbu = openpyxl.load_workbook(CUR, read_only=True)
rows = list(wbu["US input data"].iter_rows(values_only=True))
inp = pd.DataFrame(rows[1:], columns=rows[0]).dropna(subset=["date"])
inp["date"] = pd.to_datetime(inp["date"]); inp = inp.set_index("date")
real_r = (inp["interest"] - inp["inflation.expectations"]).astype(float)

# --- revisions: current estimate minus what was published in real time
realtime = first_release.combine_first(cw)                # HLW published diag, else Cho-Williams synthetic
rev = (current - realtime).dropna()

# --- panel data out
panel = pd.DataFrame({"real_ffr": real_r, "rstar_current_2025Q4": current,
                      "rstar_realtime_diag": realtime, "revision_current_minus_realtime": rev})
panel.index.name = "quarter"
panel.to_csv(f"{HERE}/rstar_panel_data.csv", float_format="%.3f")
vintages.to_csv(f"{HERE}/rstar_hlw_us_vintages.csv", float_format="%.3f")

# --- chart
start = pd.Timestamp("1990-01-01")
fig, ax = plt.subplots(3, 1, figsize=(11, 13), sharex=True)
fig.suptitle("U.S. real policy rate vs. HLW natural rate r*, and how r* has been revised", fontsize=14)

a = ax[0]
a.plot(real_r[start:], color="black", lw=1.4, label="Real fed funds rate (nominal FFR − expected inflation, HLW input)")
a.plot(current[start:], color="tab:red", lw=2, label="r* — current estimate (2025Q4 vintage, one-sided)")
a.plot(realtime[start:], color="tab:blue", lw=1.4, ls="--", label="r* — as estimated in real time (published 2015Q4+, synthetic before)")
a.axhline(0, color="grey", lw=0.6)
rr, cc = real_r.align(current, join="inner")
a.fill_between(rr[start:].index, rr[start:], cc[start:], where=(rr[start:] > cc[start:]), color="tab:red", alpha=0.15, label="r above r* (restrictive)")
a.fill_between(rr[start:].index, rr[start:], cc[start:], where=(rr[start:] <= cc[start:]), color="tab:green", alpha=0.15, label="r below r* (accommodative)")
a.set_ylabel("percent"); a.legend(fontsize=8, loc="upper right"); a.set_title("r and r*", fontsize=11)

a = ax[1]
norm = colors.Normalize(vmin=0, vmax=len(vintages.columns) - 1)
for i, v in enumerate(vintages.columns):
    s = vintages[v].dropna()
    a.plot(s[start:], color=cm.viridis(norm(i)), lw=0.9, alpha=0.8)
a.plot(current[start:], color="tab:red", lw=2, label="current (2025Q4)")
a.plot(cw[start:], color="tab:blue", lw=1.4, ls="--", label="Cho-Williams real-time diagonal")
a.axvspan(pd.Timestamp("2020-07-01"), pd.Timestamp("2022-10-01"), color="grey", alpha=0.15, label="no HLW publication (COVID)")
sm = cm.ScalarMappable(norm=norm, cmap="viridis"); sm.set_array([])
cb = fig.colorbar(sm, ax=a, pad=0.01, ticks=[0, len(vintages.columns) - 1])
cb.ax.set_yticklabels(["2015Q4", "2025Q4"]); cb.set_label("vintage", fontsize=8)
a.set_ylabel("percent"); a.legend(fontsize=8, loc="upper right")
a.set_title("Each HLW real-time vintage's full r* path (32 vintages, 2015Q4–2025Q4)", fontsize=11)

a = ax[2]
a.bar(rev[start:].index, rev[start:], width=80, color=np.where(rev[start:] > 0, "tab:red", "tab:blue"))
a.axhline(0, color="grey", lw=0.6)
a.axvline(pd.Timestamp("2020-07-01"), color="grey", ls=":", lw=0.8)
a.set_ylabel("pp"); a.set_title("Revision: current r* minus real-time r* for the same quarter (red = r* revised up)", fontsize=11)
a.text(0.01, 0.95, "Before 2015Q4 the real-time value is Cho-Williams synthetic; 2020Q3–2022Q3 also synthetic.\n"
       "Current estimates use the 2023 (post-COVID) model; real-time values before 2022Q4 use the 2017 model.",
       transform=a.transAxes, fontsize=7.5, va="top")
for x in ax: x.grid(alpha=0.3)
fig.tight_layout(rect=[0, 0, 1, 0.97])
fig.savefig(f"{HERE}/rstar_evolution.png", dpi=150)
print("vintages:", vintages.shape, "current last:", current.index[-1].date(), current.iloc[-1])
print(panel.loc["2018":].round(2).to_string())
