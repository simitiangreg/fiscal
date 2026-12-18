"""
fred_pull.py — pull macro series from the FRED API into fred_data/
==================================================================
Config-driven. Reads fred_series.json, pulls each series FULL-HISTORY from the
FRED API (macro data is revised/benchmarked, so a full refresh each run keeps
revisions; the series are small — one request each), and writes:

  fred_data/<SERIES_ID>.csv   date,value            (one file per series)
  fred_data/_metadata.csv     id,group,title,units,frequency,seasonal_adjustment,
                              observation_start,observation_end,last_updated,note
  fred_data/fred_long.csv     series_id,group,date,value   (tidy/long, all series)

API KEY (free): get one at https://fred.stlouisfed.org/docs/api/api_key.html
Provide it either way:
  export FRED_API_KEY=xxxxxxxx           # environment variable, or
  echo xxxxxxxx > fred_api_key.txt        # file in the project root (keep private)

Run:  python3 fred_pull.py
      python3 fred_pull.py GDPC1 INDPRO   # optional: only these ids
"""
import json
import os
import sys
import time

import pandas as pd
import requests

HERE = os.path.dirname(os.path.abspath(__file__))
OUTDIR = os.path.join(HERE, "fred_data")
CFG = os.path.join(HERE, "fred_series.json")
BASE = "https://api.stlouisfed.org/fred"


def get_api_key():
    key = os.environ.get("FRED_API_KEY", "").strip()
    if not key:
        path = os.path.join(HERE, "fred_api_key.txt")
        if os.path.exists(path):
            key = open(path, encoding="utf-8").read().strip()
    if not key:
        sys.exit(
            "No FRED API key found.\n"
            "  Get a free key: https://fred.stlouisfed.org/docs/api/api_key.html\n"
            "  Then:  export FRED_API_KEY=xxxx   (or)   echo xxxx > fred_api_key.txt"
        )
    return key


def load_series():
    cfg = json.load(open(CFG, encoding="utf-8"))
    out = []
    for group, items in cfg["groups"].items():
        for it in items:
            out.append({"id": it["id"], "group": group,
                        "units": it.get("units", "lin"), "note": it.get("note", "")})
    return out


def fred_get(path, key, **params):
    params.update({"api_key": key, "file_type": "json"})
    r = requests.get(f"{BASE}/{path}", params=params, timeout=30)
    if r.status_code != 200:
        raise RuntimeError(f"{path} {params.get('series_id','')}: HTTP {r.status_code} {r.text[:200]}")
    return r.json()


def main():
    key = get_api_key()
    os.makedirs(OUTDIR, exist_ok=True)
    series = load_series()
    only = set(a.upper() for a in sys.argv[1:])
    if only:
        series = [s for s in series if s["id"].upper() in only]
        if not series:
            sys.exit(f"None of {sorted(only)} are in fred_series.json")

    meta_rows, long_frames, failures = [], [], []
    for i, s in enumerate(series, 1):
        sid, units = s["id"], s["units"]
        try:
            # metadata
            meta = fred_get("series", key, series_id=sid)["seriess"][0]
            # observations (full history, with optional transform)
            obs = fred_get("series/observations", key, series_id=sid, units=units)["observations"]
            df = pd.DataFrame(obs)[["date", "value"]]
            df = df[df["value"] != "."].copy()
            df["value"] = pd.to_numeric(df["value"], errors="coerce")
            df = df.dropna(subset=["value"])

            df.to_csv(os.path.join(OUTDIR, f"{sid}.csv"), index=False)
            long_frames.append(df.assign(series_id=sid, group=s["group"])[["series_id", "group", "date", "value"]])

            meta_rows.append({
                "id": sid, "group": s["group"], "title": meta["title"],
                "units": meta["units"] if units == "lin" else f"{meta['units']} [{units}]",
                "frequency": meta["frequency_short"], "seasonal_adjustment": meta["seasonal_adjustment_short"],
                "observation_start": df["date"].min(), "observation_end": df["date"].max(),
                "last_updated": meta["last_updated"], "n_obs": len(df), "note": s["note"],
            })
            print(f"  [{i:>2}/{len(series)}] {sid:<22} {len(df):>5} obs  {df['date'].min()}→{df['date'].max()}  {meta['frequency_short']}")
        except Exception as e:
            failures.append((sid, str(e)))
            print(f"  [{i:>2}/{len(series)}] {sid:<22} FAILED: {e}")
        time.sleep(0.1)  # FRED allows ~120 req/min; be polite

    # Write aggregates. On a SUBSET run (only=...), merge into the existing files
    # instead of overwriting them, so refreshing one series can't drop the rest.
    processed_ids = {m["id"] for m in meta_rows}
    meta_path = os.path.join(OUTDIR, "_metadata.csv")
    long_path = os.path.join(OUTDIR, "fred_long.csv")

    if meta_rows:
        new_meta = pd.DataFrame(meta_rows)
        if only and os.path.exists(meta_path):
            old = pd.read_csv(meta_path)
            new_meta = pd.concat([old[~old["id"].isin(processed_ids)], new_meta], ignore_index=True)
        new_meta.to_csv(meta_path, index=False)
    if long_frames:
        new_long = pd.concat(long_frames, ignore_index=True)
        if only and os.path.exists(long_path):
            old = pd.read_csv(long_path)
            new_long = pd.concat([old[~old["series_id"].isin(processed_ids)], new_long], ignore_index=True)
        new_long.to_csv(long_path, index=False)

    print(f"\nDone. {len(meta_rows)} series → {OUTDIR}/")
    print(f"  per-series CSVs + _metadata.csv + fred_long.csv")
    if failures:
        print(f"  {len(failures)} failed: " + ", ".join(f"{i}" for i, _ in failures))


if __name__ == "__main__":
    main()
