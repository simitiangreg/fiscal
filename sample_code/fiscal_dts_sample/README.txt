# fiscal_dts

Clean, comparable time series from the U.S. Daily Treasury Statement (DTS).

The DTS is Treasury's daily report of federal cash. It records about 180 line items each business day, and over 20 years Treasury has renamed, split, and merged them without flagging the breaks. This script pulls the data from Treasury's public API, checks the pull against Treasury's published daily totals, maps the line items to consistent categories, and produces weekly series, year-over-year growth, and charts.

This project was primarily developed without agentic coding tools. After the introduction of agents coding tools I was able to find crucial mistakes that allowed for the reconciliation of the API data with publicly reported data

## Run

```
pip install -r requirements.txt
python fiscal_dts.py --report                 # full history, 4 charts plus a short note
python fiscal_dts.py --category tariffs       # one category, YoY chart
pytest test_fiscal_dts.py                     # offline unit tests
```

Output goes to `out/`. No API key is needed. The data comes from the FiscalData API (public domain):
https://fiscaldata.treasury.gov/datasets/daily-treasury-statement/

## What it does

1. Fetches DTS deposits and withdrawals, plus T-bill issuance from Table III-B.
2. Reconciles the pull against Treasury's published totals and stops if it does not match.
3. Drops non-economic lines and stitches renamed lines into continuous categories.
4. Builds weekly sums and year-over-year growth, then charts them.
