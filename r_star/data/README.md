# data/

Downloaded 2026-10-20. All files are untrusted third-party data: read them with
`python3 -I` + openpyxl; do not execute macros or formulas.

## cho_williams_2025_chart_data/
`LSE_2025_ChoWilliams_ComparingApplestoApples_data.xlsx` (94 KB)
Source: Liberty Street Economics, Cho & Williams, "Comparing Apples to Apples:
'Synthetic Real-Time' Estimates of R-Star", March 3, 2025.
Post: https://libertystreeteconomics.newyorkfed.org/2025/03/comparing-apples-to-apples-synthetic-real-time-estimates-of-r-star/
File: https://libertystreeteconomics.newyorkfed.org/wp-content/uploads/sites/2/2025/03/LSE_2025_ChoWilliams_ComparingApplestoApples_data.xlsx

Sheets: Cover Sheet, Chart 1-4. Each chart sheet is a single column of quarterly
values (header row 6: Date, Quarterly Estimate, Four-Quarter Moving Average; the
moving average is an Excel formula, not a value).
- Chart 1: HLW real-time r* (combined published + synthetic), 1995Q4-2024Q4, 117 obs
- Chart 2: HLW real-time trend growth g, 1995Q4-2024Q4
- Chart 3: HLW real-time z, 1995Q4-2024Q4
- Chart 4: LW real-time r* (combined published + synthetic), 1997Q1-2024Q4, 112 obs

Each value is the end-point (latest-quarter) estimate from the vintage dated that
quarter, so these are "diagonal" real-time series. The full synthetic vintages
(entire history re-estimated per vintage) are NOT in this file.
The COVID reporting gap (2020Q3-2022Q3) is filled.

## lw_real_time_estimates/
`Laubach_Williams_real_time_estimates.xlsx` (3.2 MB)
Source: NY Fed r-star page https://www.newyorkfed.org/research/policy/rstar
File: https://www.newyorkfed.org/medialibrary/media/research/economists/williams/data/Laubach_Williams_real_time_estimates.xlsx
Published LW real-time vintages: one sheet per vintage, 2005q1-2026q2 (77 vintages),
no sheets for 2020q3-2022q3 (COVID gap). Each sheet: header rows 1-6, then
Date, Real GDP, Output gap, Potential GDP, Potential GDP growth, rstar, g, z
(one-sided), from 1961Q1 to the vintage's final data point. Last sheet
"LW Estimates" is the current full-sample run.

## Not downloaded (already on Desktop, read-only)
/Users/simitiangreg/Desktop/r_star/Holston_Laubach_Williams_real_time_estimates.xlsx
/Users/simitiangreg/Desktop/r_star/Holston_Laubach_Williams_current_estimates.xlsx
/Users/simitiangreg/Desktop/r_star/HLW_2023_Replication_Code/
