# DTS pipeline — open issues

Audit of the Daily Treasury Statement pipeline, paused **2026-07-26**.
Each item is written to be actionable cold — no prior conversation needed.

---

## Closed

| # | Issue | Resolution |
|---|---|---|
| 1 | No validation against ground truth | `validate_dts.py` — reconciles our category sums against Treasury's own published daily total (the `null` line). **1,068 days pass**, max drift $9M, mean $2M (pure line-rounding: every DTS line rounds to $1M, ~100 lines/day). Identity used: `official = sum(category rows) + Public Debt Cash Issues/Redemp.` |
| 2 | Grouping might silently change totals | Same script, check 2. Raw vs grouped daily totals **identical across 5,225 days**. The mapping provably changes labels only. |
| 4 | Chained mappings didn't cascade | Fixed in `dts_data_prep_grouped.py` — map is resolved to its transitive closure before applying. **The bug was latent, not active**: pre-2012 Table II never carried the corporate/withheld/FUTA lines, so the chained keys matched zero rows. Output verified byte-identical (ex-timestamp). Value: those landmines can't detonate later, and "Taxes - All FTD" starting Oct 2012 is confirmed a true data boundary, not lost history. |
| 5 | Every stitch in `category_map.json` was an unverified claim | `validate_seams.py` → `Checks/`. 62 seams tested, **37 verified PASS**. Charts show cardinality, every line that ended/began with amounts, same-day siblings, and Treasury's own announcement text. See `Checks/README.md`. |

---

## Open — recommended order

### 1. Medicare split policy  *(the originally-reported problem)*

**Still broken.** The chart drop-off in March 2020 that started this whole audit is
unfixed. `category_map.json` folds the pre-2020 lines into `Medicare (pre-2020
combined)` but the post-2020 successors are **not mapped to anything**, so the
grouped series dies in March 2020.

Reconciliation was verified by hand — the levels match:

```
week of Mar 8 2020 (last, old):  Medicare and Other CMS Payments        = 7,538
week of Mar 15 2020 (first,new): HHS - Federal Hospital Insr Trust Fund = 3,275
                               + HHS - Federal Supple Med Insr Trust Fund = 3,724
                                                                   total = 6,999
```

`Medicare Advantage - Part C&D Payments` also ended the same day and was absorbed
into the Supplementary Medical Insurance trust fund line. Full pre/post pairing:

```
pre-2020 :  Medicare and Other CMS Payments + Medicare Advantage - Part C&D Payments
post-2020:  HHS - Federal Hospital Insr Trust Fund + HHS - Federal Supple Med Insr Trust Fund
```

**Decision required before implementing:** continuous Medicare series, maximum
category resolution, or maintain both as separate canonical views? The pipeline
currently supports only one grouping, so "both" means a second map.

Effort: ~15 min once the policy is chosen. Re-run `dts_data_prep_grouped.py`, then
`validate_seams.py` to confirm the new stitch holds.

### 2. Triage the 18 flagged seams

The harness found them; nobody has ruled on them. Verdicts need recording durably or
this gets re-litigated. Full numbers in `Checks/seam_summary.csv`.

Known from spot checks:

- `DOL - Unemployment Benefits` ×0.38 at 2020-09-21 — **almost certainly economics**,
  not a mapping error. The seam lands in the COVID unemployment decline.
- `HHS - misc` ×0.09 at 2020-03-09 — **real scope break.** Old line ran ~509 $M/d,
  new one starts ~43 $M/d. The March 2020 restructure carved NIH, CDC, HRSA, Indian
  Health Service and Payments to States out into their own lines (Treasury's notes
  confirm). The map stitches these, so **that grouped series changes meaning
  mid-chart**. Needs either a documented caveat or a split canonical name.
- Tax-family seams at 2023-02-14 — the seasonal control already reclassified these
  once (Individual Tax Refunds went raw ×9.82 → adjusted ×0.56). Worth a second look
  since the 90-day window straddles refund season either way.

### 3. Unmapped merges (many-to-one)

The seam census surfaced this: **zero MANY-TO-ONE seams exist in the data**, which
is not because merges didn't happen — it's because they were never added to the map.
The Oct 2022 rolls are missing:

```
Commodity Futures Trading Comm (CFTC)     -> Independent Agencies - misc
Farm Credit System Insurance Cor (FCSIC)  -> Independent Agencies - misc
TREAS - Troubled Asset Relief Pro (TARP)  -> Dept of Treasury (TREAS) - misc
Airline Worker Support Extension          -> Dept of Treasury (TREAS) - misc
Emergency Capital Investment Program      -> Dept of Treasury (TREAS) - misc
Transportation Services                   -> Dept of Treasury (TREAS) - misc
Unemployment Assist - FEMA Lost Wage Pmt  -> Dept of Labor (DOL) - misc
IRS - Advanced Child Tax Credit (EFT)     -> Taxes - Individual Tax Refunds (EFT)
IRS - Economic Impact Payments (EFT)      -> Taxes - Individual Tax Refunds (EFT)
```

Source: `DTS/DailyTreasuryStatement_Announcements.xlsx`, effective 2022-10-04.
Those absorber series currently carry unlabeled level jumps.

### 4. MTS ↔ DTS reconciliation

Originally the top priority. Now more tractable: the DTS side is proven internally
correct, so any gap is **definitional (cash vs accrual), not a data bug**.

Exact equality is impossible — DTS is operational cash and never restates; MTS is
the accounting record with reclassifications. Needs tolerance bands and a crosswalk.
`glossary_2026-01-25.xlsx` sheet `MTS_glossary` (604 rows) is the starting point.

Suggested order: monthly totals first, then 3–4 large stable categories (SSA,
Medicare, interest, withheld taxes).

Worked example of the definitional gap — interest:
- DTS cash coupon payments, calendar 2025: **~$637B**
- OMB/MTS interest outlays, FY2025 (FRED `FYOINT`): **$970B**
- BEA NIPA quarterly SAAR (FRED `A091RC1Q027SBEA`), Q4 2025: **$1,227B**

The BEA figure is a *seasonally adjusted annual rate* — a quarterly number ×4, not
12 months of cash. The remaining gap is accrual treatment and (probably)
intragovernmental interest credited to trust funds. **Not yet sourced** — an earlier
attempt to quantify the trust-fund component failed to find authoritative
documentation. Do not repeat those numbers without a citation; BEA NIPA Handbook
ch. 13 is the place to look.

### 5. Automation

Everything above recurs because refreshes are manual — that is how the data got
4.5 months stale. A single `refresh.py` chaining pull → prep → validate would
prevent the next drift.

---

## Lower priority

| # | Issue |
|---|---|
| 11 | Hundreds of junk `Change in Balance of Uncollected Funds (closing balance $X)` categories in the raw view — the balance got parsed into the category name. This is why raw has 411 deposit categories vs 82 grouped. Also an accounting adjustment, not a real flow; arguably belongs in `EXCLUDE_CATS`. |
| 9 | `Unclassified` is an unstable residual. 2020–2024 changes repeatedly carved named flows out of it, so named-category "growth" at each change date is partly reporting artifact. Still ~$1B/day today. |
| 12 | Partial years at both ends — data starts 2005-10-03, current year is YTD. Annual aggregates for those years mislead (2005 interest = $31B because it's one quarter). |
| 13 | The 2022-04-18 format change removed Transfers to/from Depositaries and restructured subtotals. `dts_explorer.py` already hardcodes `FORMAT_CHANGE_MS`; total-methodology comparability breaks mid-sample. |
| 10 | Announcements file only documents 2019-onward. All pre-2019 mappings were inferred from date adjacency — risky on dates with ~20 simultaneous changes (e.g. 2020-03-09). The seam harness now partly covers this. |
| 14 | `dts_daily_pull.py` is redundant and slow — it re-pulls day-by-day from 2005 (~20 min) to build a summary CSV whose content is derivable from `category_data/`. Feeds only the notebook impulse analysis. |

---

## Housekeeping

- `validate_dts.py` reports **2026-07-23 published but missing from CSVs** — Treasury
  released a new day during the audit. Fix: `python3 category_pull.py`.

---

## How to re-run the checks

```bash
python3 category_pull.py            # incremental; auto-detects last date
python3 dts_add_ftd_data.py         # pre-2023 FTD lump-sum series
python3 dts_data_prep.py            # -> dts_data.js
python3 dts_data_prep_grouped.py    # -> dts_data_grouped.js
python3 validate_dts.py             # numeric: totals + grouping invariant
python3 validate_seams.py           # -> Checks/ (charts + summary + README)
```

`category_pull.py` prints a warning if Treasury introduces a category name not seen
before — that is the early-warning system for undocumented changes.

Serving the explorer: browsers block `file://` pages from loading local JS, so run
`python3 -m http.server 8765` and open `http://localhost:8765/dts_explorer.html`.
