# Fiscal — project guide

Written 2026-12-16, from the files in this folder and every past Claude session on it.
Read this first. It replaces `ISSUES.md` (Jul 2026) and the open-problems PDF (Oct 2026) as
the place to start; both are kept in `archive/`.

---

## 1. What this project is

A clean, comparable picture of U.S. federal cash flows from the **Daily Treasury Statement
(DTS)**: what came in (taxes, tariffs), what went out (Social Security, health, defense,
interest...), and the difference (the *fiscal impulse*), daily since 2005-10-03.

Three questions motivated it:

1. **COVID**: outlays in real time, weekly rather than quarterly.
2. **Tariffs**: what happened to customs receipts after the April 2025 announcements.
3. **Interest**: how much the government really pays, including the part hidden in
   T-bill rollover.

The hard part was never fetching the data. It was that Treasury renames, splits, merges
and re-scopes its line items constantly (~150 live lines, 400+ names over 20 years),
so no series is continuous unless someone stitches it and proves the stitch.

Side work grew in the same folder: a **credit/monetary** layer from FRED (Dec 2026),
an **r\*** chart (Oct 2026), and a standalone **coding sample** for a job application
(Dec 2026).

---

## 2. Timeline

| When | What happened | Session |
|---|---|---|
| late 2024 – Jan 2026 | Original build: `DTS_workingversion.ipynb`, per-year pulls (`year_data/`), `category_data/`, the HTML explorers, MTS/DTS PDFs and glossary | before these transcripts |
| Mar 22 2026 | "Which files matter?"; fixed explorer *sum* mode stacking from zero; first interest questions (DTS vs FRED $1.2T) | Priorities |
| Jul 24–26 | Re-ran pipeline; wrote `category_pull.py`; built `validate_dts.py` and the seam harness `validate_seams.py` → `Checks/`; wrote `ISSUES.md` | Priorities |
| Jul 27 | Asked for conceptual splits (stabilizers, defense, health, tariffs); learned Table III-B / T-bills | Fiscal policy category plots |
| Oct 4–5 | Methodology workbook + flow chart; **open-problems register PDF** (62 items); refresh; pulled the missing pre-2012 tax line | Fiscal policy category plots |
| Oct 11–12 | The big cleanup: TT&L double count fixed, four map fixes, single-source map, name normalisation, harness fixes, **analysis table**, **new dashboard**, old explorers retired, bill-interest estimate | Fiscal policy category plots |
| Oct 20 | r\* revisions chart (`r_star/`) | r_star_revisions project |
| Oct 26 | Table III-B, MSPD, T-bill rollover explained | Fiscal policy category plots |
| Nov 30 | Data refreshed (through 2026-11-25); three YoY charts | Fiscal project status update |
| Dec 8 | Treasury `interest_expense` dataset wired in; FRED data layer; H.8 credit fixes; fiscal + credit impulse | Fiscal project status update, its fork |
| Dec 10–17 | Coding sample for the Budget Lab application (`sample_code/`), chart sets, captions | Sample Code, PDF Stitch |
| Dec 11 | Fiscal & credit conditions briefing | Fiscal impulse disaggregation |
| Dec 16–17 | This guide; folder reorganised; data refreshed to 2026-12-16 | Fiscal sub chat visibility |

---

## 3. Anatomy

Reorganised 2026-12-16. Every move is listed in `MOVES_2026-12-16.txt`. All folder
locations live in one file, `pipeline/paths.py`; scripts run from any working directory.

```
Fiscal/
  PROJECT_GUIDE.md        this file
  index.html              redirects to dashboard/
  pipeline/               the DTS pipeline: scripts + their two config files + paths.py
  data/raw/category_data/ the raw store, one CSV per year (~420k rows)
  data/derived/           every table built from it
  dashboard/              fiscal_dashboard.html + analysis_data.js
  checks/                 seam-test charts, seam_summary.csv, seam_verdicts.csv (hand-kept)
  charts/                 chart scripts; PNGs in charts/output/
  credit_monetary/        FRED layer (self-contained; reads data/derived/analysis_monthly.csv)
  r_star/                 separate r* project
  sample_code/            Budget Lab coding sample + application files
  reference/              Treasury PDFs, change announcements, glossary, old workbooks
  archive/                everything superseded, kept for the record
```

### 3.1 The core pipeline (DTS → dashboard)

```
 Treasury FiscalData API
   └─ dts/deposits_withdrawals_operating_cash  (Table II, daily)
          │
   [1 INGEST]  pipeline/category_pull.py ....... incremental; normalises names; warns on new lines
               pipeline/dts_add_ftd_data.py .... adds the pre-2023 lump tax line (both spellings)
          │
          ▼
   data/raw/category_data/<year>_categories.csv   ← THE RAW STORE
          │
   [2 MAP]     pipeline/category_map.json ...... hand-edited: old name → canonical name (+ note)
               pipeline/category_map.py ........ the only loader; also owns the exclusions
          │
   [3 BUILD]   pipeline/build_analysis_table.py  ~25 categories defined in analysis_categories.json;
          │       also pulls interest_expense, MSPD, avg_interest_rates (cached in data/derived/)
          ├─► data/derived/analysis_weekly.csv, analysis_monthly.csv, analysis_breaks.csv
          └─► dashboard/analysis_data.js ──► dashboard/fiscal_dashboard.html
               pipeline/dts_daily_impulse.py ... data/derived/dts_daily_2005_2026*.csv
               pipeline/dts_data_prep*.py ...... data/derived/dts_data*.js (only validate_dts reads these)
          │
   [4 VALIDATE] pipeline/validate_dts.py ....... our sums vs Treasury's published daily total
                pipeline/validate_seams.py ..... proves every stitch in the map → checks/
                                                 (browse: http://localhost:8765/checks/)
```

**Refresh** (from the `Fiscal` folder):

```bash
python3 pipeline/refresh.py              # pull new days, rebuild, validate
python3 pipeline/refresh.py --offline    # rebuild + validate only, no pull
python3 -m http.server 8765              # then open http://localhost:8765/
```

`refresh.py` runs eight steps in order: pull, add lump tax line, build the two JS files,
`validate_dts.py`, `validate_seams.py`, `build_analysis_table.py`, `dts_daily_impulse.py`.
It stops at the first failure and says what to do. The validators run *before* the analysis
table, so a failed check leaves the dashboard on the last good build. Output is also saved to
`checks/last_refresh.log`. It stops when:

- `validate_dts.py` finds a day that doesn't match Treasury's published total, or the grouping
  changed a total;
- `validate_seams.py` finds a flagged seam with no verdict in `checks/seam_verdicts.csv`.

Line names Treasury has never used before are listed at the end of the summary, so you can
map them.

**Conventions to remember**

- Everything is the *fiscal* view: a tax counts when paid, spending when it leaves Treasury.
- `impulse = withdrawals − deposits` (positive = Treasury putting cash into the economy).
- Table III-B (debt issues/redemptions) is excluded: it's financing, not spending. T-bill
  interest hides inside it, so that interest is added back separately (see §4.4).
- A series that changes meaning carries a dated **break** in `analysis_categories.json`,
  and the dashboard draws it.

### 3.2 Chart scripts (`charts/`)

| Script | Writes |
|---|---|
| `build_yoy_growth_charts.py` | `charts/output/yoy_growth_<date>/` (COVID, tariffs, interest; calls the API) |
| `make_category_explosion_chart.py` | `charts/output/category_explosion/` |
| `make_fiscal_charts.py` | `charts/output/fiscal_charts/` (impulse, sankey, revenue, spending) |
| `make_charts.py` | `sample_code/charts/` — **warning: it first deletes everything in that folder, including `story/`** |
| `make_availability_chart.py` | `sample_code/charts/full_sample_2005_2026/00_category_availability.png` |

### 3.3 Credit & monetary layer (`credit_monetary/`, Dec 8–11)

`fred_pull.py` pulls every series listed in `fred_series.json` into `fred_data/` (full refresh
each run; key in `fred_api_key.txt`). `build_macro_panel.py` aligns them monthly →
`macro_panel_monthly.csv`. Five chart builders write to `credit_monetary/Images/<name>_<date>/`:
credit fixes (FAS 166/167, PPP), bank deposit creation, private bank credit, fiscal + credit
impulse, fiscal + monetary vs inflation. Two of them read `data/derived/analysis_monthly.csv`
for the fiscal side.

### 3.4 Separate projects

| Folder | What | Depends on the DTS pipeline? |
|---|---|---|
| `r_star/` | HLW real-time r\* vintages chart, HLW replication code, Cho-Williams data | No |
| `sample_code/` | Standalone `fiscal_dts.py` (+ tests), the zip sent with the application, chart sets, application PDFs | `fiscal_dts.py` is self-contained; `charts/` comes from `charts/make_charts.py` |

### 3.5 `reference/` (inputs, not code)

| File | What |
|---|---|
| `DTS/DailyTreasuryStatement_Announcements.xlsx` | Treasury's line-change notices (2019-11 on); `validate_seams.py` reads it |
| `DTS/*.pdf`, `MTS/*.pdf` | Sample statements |
| `glossary_2026-01-25.xlsx` | DTS/MTS glossary (604-row MTS sheet) |
| `dts_methodology_and_analysis.xlsx` | Oct 4 methodology workbook (predates the Oct 11 fixes; Defense tab is wrong) |
| `fiscal_indicators.xlsx` | Mar 2026 workbook, not read by any script |

### 3.6 `archive/` (nothing reads these)

`ISSUES.md` and `DTS_open_problems_2026-10-04.pdf` (the two earlier problem registers),
`DTS_workingversion.ipynb` (original notebook), `dts_daily_pull.py` (broken, superseded),
`year_data/`, `official_totals.csv`, `old_versions/` (pre-fix copies of scripts, data and
retired explorers), `socgen/`, `screenshots_2026-01/`, `images_2026-02_03/` (trade/network
charts unrelated to the DTS).

---

## 4. Every problem solved

Grouped by theme, each with the date and how it was settled. The register IDs (A1, E2...)
refer to the Oct 4 PDF.

### 4.1 Getting the data in and keeping it in

| Problem | Fix | Date |
|---|---|---|
| Explorer showed `DTS_DATA is not defined` | Browsers block local JS on `file://`; serve with `python3 -m http.server` | Jul 24 |
| No incremental updater | `category_pull.py`: fetches only days after the last stored date; safe to re-run | Jul 24 |
| **$2T/yr of 2005–2012 tax receipts missing**: the lump tax line was spelled `FTD's Received (Table IV)` before Oct 2012 and the script only asked for the later spelling (E1) | `dts_add_ftd_data.py` pulls both spellings | Oct 5 |
| Treasury re-spells lines (`Misc`/`misc`, en-dashes); each spelling became a fake break (B9) | Names normalised at ingestion (case, spaces, dashes); four variants rewritten in the CSVs; 3 false flags disappeared | Oct 12 |
| A new Treasury line containing "Table III/V" would be dropped silently (E8) | Warn about new names *before* filtering | Oct 12 |
| `dts_daily_pull.py` didn't work (asked for "Deposit", API says "Deposits") and took 20 min (E3) | Replaced by `dts_daily_impulse.py`, built from `category_data/` in seconds | Oct 12 |
| Data stale (A5/E5) | Refreshed Oct 12 (to Oct 8), Nov 30 (to Nov 25), Dec 17 (to Dec 16) | Oct 12 – Dec 17 |
| Refresh was eight manual commands; validators printed FAIL but exited 0 (A5) | `pipeline/refresh.py` runs the chain and stops on failure; validators now exit 1 on failure | Dec 17 |
| The pull warned about `null` and the Table IIIB lines as "new" on every run | Names on the exclusion list count as known; unknown Table III/V variants still warn | Dec 17 |
| Time-series charts had matplotlib's 5% empty padding on both sides | `pipeline/chartstyle.py`: imported by every chart script, fits date axes to the data on save (not `sample_code/`) | Dec 17 |

### 4.2 Proving the numbers are right

| Problem | Fix | Date |
|---|---|---|
| No check against ground truth | `validate_dts.py`: our category sums + debt lines = Treasury's published daily total. 1,068 days pass, max drift $9M (rounding) | Jul 24 |
| Might the grouping change totals? | Same script: raw vs grouped totals identical on every day | Jul 24 |
| Is the summed "null" total line double counted? | Checked: excluded | Jul 24 |
| Chained renames (A→B→C) didn't cascade | Map resolved to its end point before use (now in `category_map.py`) | Jul 24 |
| Every stitch in the map was an unproven claim | `validate_seams.py`: for each rename date, is the combined series continuous? One chart per group in `Checks/`, labelled one-to-one / many-to-one etc., with Treasury's notice text | Jul 26 |
| Harness raised false alarms: its year-earlier seasonal control could flag on its own, or used a window containing another break (B6) | Flag only if raw **and** adjusted ratios fail; skip contaminated controls | Oct 12 |
| Verdicts would be re-argued every run (A2) | `Checks/seam_verdicts.csv`: hand verdicts persist. Result: **60 seams → 49 PASS, 4 documented scope breaks, 7 too sparse to test, 0 open flags** | Oct 12 |
| The 18 flagged seams (C1–C19) | Each diagnosed: 2 map errors, 2 scope breaks, the rest economics (COVID unemployment, CFAP farm payments, air-travel collapse) or harness artefacts | Oct 4 |

### 4.3 Making series mean one thing over time

| Problem | Fix | Date |
|---|---|---|
| **Double counting before 2012 (TT&L)**: tax paid at a commercial bank was counted once as received, then again when swept to the Fed; Treasury's own cash round-trips looked like receipts. Old data showed a fake $1.4T *surplus* in 2006–07 (E1) | Drop all four depositary transfer lines (fiscal view). Receipts/outlays now deficit-shaped and match the budget record (2009 −$1.6T, 2020 −$3.1T) | Oct 12 |
| Medicare series died in March 2020 when Treasury split it into trust-fund lines (A1) | One continuous Medicare series; sub-lines still visible raw | Oct 12 |
| Agriculture loan repayments stitched to the wrong successor (B3/C3) | → `USDA - Rural Services`; seam went from SUSPECT ×0.33 to PASS ×1.10 | Oct 12 |
| Tax line missing a successor at the Feb 2023 tax-table overhaul (B5/C13/C16) | `Taxes - Total Receipts` supergroup, the only definition stable across 2012 and 2023 | Oct 12 |
| Residual bucket renamed itself (`Other Withdrawals` → `Unclassified`) (A7) | Mapped into one series with the 2023-10-02 step documented as a scope break | Oct 12 |
| **Defense looked like +$198B growth 2023→24; ~$175B was Treasury moving military pay and retirement out of the residual** (B1/D1) | Analysis table splits `defense_vendor` (continuous), `defense_pay_retirement` (from 2023-10), and `defense_total` with breaks marked | Oct 12 |
| HHS grants lump split into 7 lines (2020), HUD/FHA carve-out (2022) (C1, C12) | Recorded as documented scope breaks | Oct 12 |
| Two daily CSVs had opposite signs for "impulse" (E4) | One convention, regenerated from `category_data/` | Oct 12 |
| Health stitch existed only in a session (D2) | Lives in `analysis_categories.json` | Oct 12 |

### 4.4 Interest: why the DTS shows ~$640B when headlines say ~$1.2T

| Problem | Fix | Date |
|---|---|---|
| DTS cash interest far below FRED/BEA | Traced: DTS only shows *coupons*. T-bill interest is buried in redemptions (Table III-B); interest credited to trust funds never leaves Treasury; TIPS inflation accrual isn't cash | Mar 22 – Oct 12 |
| Bill interest invisible | First estimated (bills outstanding × bill rate, from MSPD + avg rates; same method reproduces coupons within 2%) | Oct 12 |
| Estimate had no ground truth (D3) | Wired Treasury's `interest_expense` dataset: actual bill discount validates the estimate to ~1% (CY2025 $263B vs $266B) | Dec 8 |
| Gross vs net interest gap (A4, interest part) | Reconciled: cash coupons ~$637B + bill discount + intragovernmental ~$0.27T ≈ $1.27T gross (CY2025) | Dec 8 |
| Mis-statements corrected along the way | Trust-fund interest is *not* in net interest or NIPA; TIPS accrual (~$65B/yr) is real and measurable | Oct 12 |
| Net impulse omits bill interest | Documented: understated ~$250–300B/yr since rates rose; `interest_total_est` column available | Oct 26 |

### 4.5 Front end and code structure

| Problem | Fix | Date |
|---|---|---|
| Explorer rolling *sum* ramped up from zero at the start of the series | Return blank until the window is full | Mar 22 |
| Four drifting copies of the category map (Python, JSON export, two in HTML), JS re-created the chain bug (E2) | `category_map.json` is the single hand-edited source; `category_map.py` the only loader; exclusions moved there too | Oct 12 |
| Explorer grew by accretion (6 tabs, 112 noisy series), year bounds hard-coded to 2026 (E6, E7) | Replaced by `fiscal_dashboard.html` on ~25 analysis categories, 3 views; old explorers + Bokeh app retired to `old_versions/` | Oct 12 |
| No clean table to chart from | `build_analysis_table.py` → weekly/monthly CSVs with a `partial` flag and a breaks file | Oct 12 |
| Root folder had ~45 loose items mixing pipeline, outputs, references and leftovers; paths hard-coded in ~20 scripts | Reorganised into pipeline / data / dashboard / checks / charts / reference / archive; one `paths.py`; rebuild verified byte-identical, both validators pass, dashboard loads | Dec 16 |

### 4.6 Credit & monetary (Dec 8)

| Problem | Fix |
|---|---|
| No macro data | FRED layer (GDP, IP, inflation, credit, spreads), aligned monthly panel |
| Which credit series? BIS is broad (market + bank) and quarterly; H.8 is bank-only weekly | Chosen: bank loans (TOTLL) for deposit creation, since only bank lending creates a loan–deposit pair |
| March 2010 jump in bank credit (FAS 166/167 brought securitised loans onto balance sheets) | Level rebuilt by chaining the Fed's break-adjusted growth series |
| PPP loans are fiscal, not private credit | Subtracted (approximate path from SBA milestones) |
| Fed/Treasury securities purchases contaminate deposit measures | Private-only view: retained loans + private securities vs securitised and sold |

---

## 5. Still open

| Item | State |
|---|---|
| A3 Oct 2022 merges (CFTC, TARP, stimulus payments into refunds...) | **Not mapped.** Absorbing series have an unlabelled jump at 2022-10-03 |
| A4 MTS ↔ DTS reconciliation (beyond interest) | Not started |
| A5 Automation (second half) | `pipeline/refresh.py` exists; nothing runs it on a schedule yet. Data through **2026-12-16** |
| E1 (second half) Ground truth before 2022 | `validate_dts.py` still only checks 2022-04-18 onward; Table I balance check not built |
| A6 304 "Uncollected Funds" junk names | Collapsed in every build, still present raw |
| B2 2020-08-14 glitch day | Five map entries still attach one day of history; not marked |
| C18 USDA Rural Services 2025-10 | Can now be re-tested (a clean year-earlier control exists) |
| D4–D6 Analysis caveats | "Individual" tax includes FICA; tariff-refund link is circumstantial; mandatory/discretionary split is a toy |
| D7 | `reference/dts_methodology_and_analysis.xlsx` predates the October fixes and is out of date |
| A8/D9 Partial years | Only the last period is flagged; 2005 is Oct–Dec only |
| Charts | `charts/make_charts.py` wipes `sample_code/charts/` (incl. `story/`) before writing |
