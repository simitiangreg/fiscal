# synthetic/ — synthetic real-time HLW estimates for the US

Goal: re-run the NY Fed HLW (2023) estimator on archived data vintages to build
real-time r* estimates back before 2015Q4 (and through the 2020Q3-2022Q3 gap).

## Status (2026-10-26)
- `run_hlw_us.R`: parameterised wrapper around the unchanged replication code in
  `../HLW_2023_Replication_Code/`. Args: input xlsx, sheet, end year, end quarter,
  output csv, use_kappa (1/0), run_se (1/0).
- Reproduction check: full sample 1961Q1-2025Q3 on the published input data gives
  lambda_g = 0.06712, lambda_z = 0.01682 and r*, g, z, gap paths matching the
  published 2025Q4 vintage to 1e-6 (`output/repro_2025Q3.csv`). ~2 min per run.
- Truncated-sample test with COVID kappas off (end 2019Q4, current data):
  `output/test_end2019Q4_currentdata.csv`. Note this is NOT a real-time vintage
  (it uses today's GDP data); it only checks the mechanism.

## Next
1. Pull Philadelphia Fed real-time real GDP vintages (ROUTPUT, quarterly, 1965Q4+).
2. Core CPI (CPILFESL, unrevised) and fed funds (FEDFUNDS) from FRED; build
   inflation = annualised q/q, expectations = trailing 4q mean.
3. Loop: for each vintage, write the input sheet, run with use_kappa=0 before
   2020Q3 and =1 after, keep the last-quarter one-sided r*, g, z.
4. CPI-based "current" run as the revision baseline.
