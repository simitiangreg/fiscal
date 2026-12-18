"""
build_macro_panel.py — aligned monthly panel from fred_data/
=============================================================
Resamples every FRED series in fred_data/ to a common month-end (ME) index and
writes one wide table. Mixed native frequencies are handled as-of:
  daily / weekly  -> last observation in the month
  monthly         -> the month's value
  quarterly       -> the quarter's value carried forward to each month (as-of)

Writes:
  macro_panel_monthly.csv   month_end, then <ID> (level) and <ID>_yoy (% vs 12m ago,
                            computed only where a YoY makes sense — not rates/spreads/%GDP)

Run:  python3 build_macro_panel.py
"""
import glob
import os

import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
FRED = os.path.join(HERE, "fred_data")

meta = pd.read_csv(os.path.join(FRED, "_metadata.csv")).set_index("id")

# series for which a year-over-year % change is NOT meaningful (already rates / ratios / diffusion)
NO_YOY_UNITS = ("percent", "ratio")
NO_YOY_IDS = {"NFCI"}  # index that is already a standardized level around 0


def load(sid):
    s = pd.read_csv(os.path.join(FRED, f"{sid}.csv"), parse_dates=["date"]).set_index("date")["value"]
    return s.sort_index()


frames = {}
yoy_frames = {}
for path in sorted(glob.glob(os.path.join(FRED, "*.csv"))):
    sid = os.path.splitext(os.path.basename(path))[0]
    if sid.startswith("_") or sid == "fred_long":
        continue
    s = load(sid)
    freq = meta.loc[sid, "frequency"] if sid in meta.index else "M"
    # collapse to month-end: last obs in month (works for level, rate, index, stock)
    m = s.resample("ME").last()
    # quarterly series: carry the quarter value forward across its months (as-of)
    if str(freq).startswith("Q"):
        m = m.reindex(pd.date_range(m.index.min(), m.index.max(), freq="ME")).ffill()
    frames[sid] = m

    units = str(meta.loc[sid, "units"]).lower() if sid in meta.index else ""
    if sid not in NO_YOY_IDS and not any(u in units for u in NO_YOY_UNITS):
        yoy_frames[sid + "_yoy"] = m.pct_change(12, fill_method=None) * 100.0

panel = pd.DataFrame(frames).sort_index()
yoy = pd.DataFrame(yoy_frames).sort_index()
out = panel.join(yoy).round(4)
out.index.name = "month_end"
# cap the tail at the last month with actual data — GDPPOT is a CBO projection to 2036
core = out.drop(columns=[c for c in out.columns if c.startswith("GDPPOT")])
last_real = core.dropna(how="all").index.max()
out = out.loc["1990":last_real]

path = os.path.join(HERE, "macro_panel_monthly.csv")
out.to_csv(path)
print(f"macro_panel_monthly.csv: {out.shape[0]} months {out.index[0].date()}→{out.index[-1].date()}, "
      f"{panel.shape[1]} level cols + {yoy.shape[1]} yoy cols -> {os.path.basename(path)}")
print("level columns:", ", ".join(panel.columns))
