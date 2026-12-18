"""Build one HLW input workbook per synthetic vintage (US, core CPI version).
Vintage T = sample end quarter T. GDP from Philadelphia Fed ROUTPUT vintage T+1
(mid-quarter snapshot = advance release of T). Core CPI and fed funds are unrevised,
so current FRED series are used. Writes vintages/input_YYYYQq.xlsx and vintages/manifest.csv.
"""
import re, numpy as np, pandas as pd, openpyxl, sys
from pathlib import Path
HERE = Path(__file__).resolve().parent
START = pd.Timestamp("1960-01-01")               # data.start = sample.start - 4q
FIRST_VINTAGE, LAST_VINTAGE = "1975Q1", None      # None = latest available

# --- GDP vintages
wb = openpyxl.load_workbook(HERE/"inputData/philly/ROUTPUTQvQd.xlsx", read_only=True)
rows = list(wb["ROUTPUT"].iter_rows(values_only=True))
hdr = rows[0]
dates = pd.PeriodIndex([r[0].replace(":", "") for r in rows[1:]], freq="Q")
gdp = {}
for j, name in enumerate(hdr[1:], start=1):
    yy, q = re.match(r"ROUTPUT(\d\d)Q(\d)", name).groups()
    yr = int(yy) + (1900 if int(yy) >= 47 else 2000)
    col = pd.Series([np.nan if v in (None, "#N/A") else float(v) for r in rows[1:] for v in [r[j]]], index=dates)
    gdp[pd.Period(f"{yr}Q{q}", freq="Q")] = col.dropna()

# --- unrevised series
def q(f):
    s = pd.read_csv(HERE/"inputData/fred"/f, parse_dates=["observation_date"], index_col=0).iloc[:, 0]
    return s.resample("QS").mean()
cpi = q("CPILFESL.csv")
inflation = 400*np.log(cpi/cpi.shift(1))
expectations = inflation.rolling(4).mean()
ff_m = pd.read_csv(HERE/"inputData/fred/FEDFUNDS.csv", parse_dates=["observation_date"], index_col=0).iloc[:, 0]
ff365 = ((1 + ff_m/36000)**365 - 1)*100           # 365-day annualised basis, as HLW
interest_formula = ff365.resample("QS").mean()

# published input column (unrevised; uses NY Fed discount rate pre-1965) -- prefer it where available
wbp = openpyxl.load_workbook(HERE/"inputData/Holston_Laubach_Williams_estimates.xlsx", read_only=True)
pr = list(wbp["US input data"].iter_rows(values_only=True))
pub = pd.DataFrame(pr[1:], columns=pr[0]).dropna(subset=["date"]).set_index("date").apply(pd.to_numeric, errors="coerce")
pub.index = pd.to_datetime(pub.index)
chk = (interest_formula - pub["interest"]).dropna()["1965":].abs().max()
print(f"fed funds 365-day formula vs published, max abs diff post-1965: {chk:.3f}")
assert chk < 0.1, "fed funds construction does not match published input"
interest = pub["interest"].combine_first(interest_formula)
covid = pub["covid.ind"].reindex(interest.index)      # index-type indicator, NaN after 2023Q1 (as published)

# --- write vintages
out = HERE/"vintages"; out.mkdir(exist_ok=True)
vints = sorted(v for v in gdp if v >= pd.Period(FIRST_VINTAGE, "Q") + 1)
if LAST_VINTAGE: vints = [v for v in vints if v <= pd.Period(LAST_VINTAGE, "Q") + 1]
manifest = []
for pv in vints:
    T = pv - 1                                       # sample end
    g = gdp[pv]
    if g.index[-1] != T: continue                    # vintage lacks the advance estimate of T
    idx = pd.date_range(START, T.to_timestamp(), freq="QS")
    df = pd.DataFrame({"date": idx.strftime("%Y-%m-%d"),
                       "gdp.log": np.log(g.to_timestamp().reindex(idx)).values,
                       "inflation": inflation.reindex(idx).values,
                       "inflation.expectations": expectations.reindex(idx).values,
                       "interest": interest.reindex(idx).values,
                       "covid.ind": covid.reindex(idx).values})
    assert df[["gdp.log", "inflation", "inflation.expectations", "interest"]].notna().all().all(), T
    if T < pd.Period("2020Q2", "Q"): df["covid.ind"] = 0.0
    label = str(T)
    with pd.ExcelWriter(out/f"input_{label}.xlsx") as xw:
        df.to_excel(xw, sheet_name="US input data", index=False)
    covid_model = int(T >= pd.Period("2020Q2", "Q"))
    manifest.append((label, T.year, T.quarter, str(pv), covid_model))
pd.DataFrame(manifest, columns=["vintage", "end_year", "end_q", "philly_vintage", "covid_model"]).to_csv(out/"manifest.csv", index=False)
print(len(manifest), "vintages:", manifest[0][0], "...", manifest[-1][0])
