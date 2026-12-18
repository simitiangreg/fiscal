# Fiscal

Clean, comparable U.S. federal cash-flow series from the Daily Treasury Statement (2005 onward),
plus a small credit/monetary layer from FRED. Draft, work in progress.

Start with [PROJECT_GUIDE.md](PROJECT_GUIDE.md): what the project is, how the pieces fit,
every problem solved so far, and what is still open.

```bash
pip install pandas requests matplotlib plotly openpyxl
python3 pipeline/refresh.py          # pull new days from Treasury, rebuild, validate
python3 -m http.server 8765          # dashboard at http://localhost:8765/
```

The FRED scripts in `credit_monetary/` need a free API key in `credit_monetary/fred_api_key.txt`
(not committed) and rebuild `fred_data/` locally.
