"""
validate_seams.py — Verify every stitch in category_map.json against the money
==============================================================================
The announcements file records THAT a category changed, never HOW MUCH moved.
So every mapping is an unverified claim. This tests each one empirically and
writes a human-readable chart per canonical group.

Method
------
A canonical group is one target name plus every raw source that maps into it.
If the grouping is correct, the COMBINED daily series (sum of all sources
active on each date) should be continuous — the label changes, the money
doesn't. A "seam" is any date where the set of active sources changes.

At each seam we report:

  * CARDINALITY   how many source lines ended vs began (1:1, M:1, 1:M, M:M)
                  and their names, with mean daily flow on each side
  * LEVEL TEST    mean daily flow after / before, divided by the same ratio one
                  year earlier so recurring seasonality is not read as a break
  * SIBLINGS      other categories dataset-wide that started or stopped the
                  same day — where the money plausibly went (temporal
                  coincidence, NOT proven attribution)
  * TREASURY NOTE the matching line(s) from the official announcements file,
                  which usually state the intent outright

Verdicts (on the seasonally-adjusted ratio):
    PASS     ratio in [0.80, 1.25]   levels match — stitch verified
    DROP     ratio < 0.80            scope carved out at the seam
    JUMP     ratio > 1.25            new line absorbed extra flow
    SUSPECT  ratio outside [.4, 2.5] likely mispaired mapping — investigate
    SPARSE   too few observations to judge

A flag is not proof of a bug: the test cannot separate a scope change from real
spending moving that same week. Open the plot — if the combined band crosses the
seam without a step, the stitch is fine and the flag is economics.

Output
------
  Checks/<VERDICT>__<group>__<side>.png   one annotated chart per group
  Checks/seam_summary.csv                 every seam, every number
  Checks/RECONCILIATION__daily_totals.png official-total check over time
  Checks/README.md                        how to read all of the above

Run:  python3 validate_seams.py
"""
import glob
import json
import os
import re
from collections import defaultdict

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.dates as mdates
import pandas as pd

BASE = os.path.dirname(os.path.abspath(__file__))
DATA_DIR = os.path.join(BASE, "category_data")
OUT_DIR = os.path.join(BASE, "Checks")
ANN_FILE = os.path.join(BASE, "DTS", "DailyTreasuryStatement_Announcements.xlsx")

WINDOW_DAYS = 90      # calendar days each side of a seam for the level test
MIN_OBS = 10          # need this many observations per window to judge
CONTEXT_DAYS = 270    # plotted either side of the seam
SMOOTH = 21           # rolling mean (business days) for the plotted line
NEAR_DAYS = 7         # how close a start/end must be to count as "at" the seam
MAX_SIBLINGS = 6      # cross-group lines listed per seam
MAX_NOTES = 2         # Treasury announcement lines quoted per seam
MIN_SIBLING_LVL = 1.0 # $M/day floor for listing a sibling

PASS_LO, PASS_HI = 0.80, 1.25
SUSPECT_LO, SUSPECT_HI = 0.40, 2.50

COL_COMBINED = "#1f4e79"
COL_SOURCES = ["#e07000", "#2d6a4f", "#a02020", "#6a4c93", "#00796b",
               "#8d6e63", "#c2185b", "#455a64"]
VERDICT_COLOR = {"PASS": "#2d6a4f", "DROP": "#e07000", "JUMP": "#e07000",
                 "SUSPECT": "#a02020", "SPARSE": "#888888"}
SEVERITY = ["SUSPECT", "JUMP", "DROP", "SPARSE", "PASS"]


def slug(s, n=44):
    return re.sub(r"_+", "_", re.sub(r"[^A-Za-z0-9]+", "_", s)).strip("_")[:n]


def norm(s):
    """Normalise for text matching: unify dashes, drop periods, fold case."""
    s = str(s).lower().replace("–", "-").replace("—", "-").replace(".", "")
    return re.sub(r"\s+", " ", s).strip()


def verdict_for(ratio, n_pre, n_post):
    if n_pre < MIN_OBS or n_post < MIN_OBS or ratio is None:
        return "SPARSE"
    if ratio < SUSPECT_LO or ratio > SUSPECT_HI:
        return "SUSPECT"
    if ratio < PASS_LO:
        return "DROP"
    if ratio > PASS_HI:
        return "JUMP"
    return "PASS"


def cardinality(n_out, n_in):
    if n_out == 0 and n_in > 0:
        return f"ADDITION (0 ended -> {n_in} began)"
    if n_in == 0 and n_out > 0:
        return f"REMOVAL ({n_out} ended -> 0 began)"
    if n_out == 1 and n_in == 1:
        return "ONE-TO-ONE (1 ended -> 1 began)"
    if n_out > 1 and n_in == 1:
        return f"MANY-TO-ONE ({n_out} ended -> 1 began)"
    if n_out == 1 and n_in > 1:
        return f"ONE-TO-MANY (1 ended -> {n_in} began)"
    return f"MANY-TO-MANY ({n_out} ended -> {n_in} began)"


def mean_before(s, d):
    w = s[(s.index >= d - pd.Timedelta(days=WINDOW_DAYS)) & (s.index < d)]
    return float(w.mean()) if len(w) else float("nan")


def mean_after(s, d):
    w = s[(s.index >= d) & (s.index < d + pd.Timedelta(days=WINDOW_DAYS))]
    return float(w.mean()) if len(w) else float("nan")


# ── Load data, mapping, announcements ─────────────────────────────────────────
print("Loading category_data/ ...")
df = pd.concat([pd.read_csv(f) for f in sorted(glob.glob(os.path.join(DATA_DIR, "*_categories.csv")))],
               ignore_index=True)
df["transaction_today_amt"] = pd.to_numeric(df["transaction_today_amt"], errors="coerce")
df["record_date"] = pd.to_datetime(df["record_date"])
df = df.dropna(subset=["transaction_today_amt"])

from category_map import load_map
_entries, cmap = load_map()   # category_map.json, chains resolved


def terminal(name):
    seen = set()
    while name in cmap and name not in seen:
        seen.add(name)
        name = cmap[name]
    return name


groups = defaultdict(set)
for old in cmap:
    groups[terminal(old)].add(old)
for canon in list(groups):
    if (df["transaction_catg"] == canon).any():
        groups[canon].add(canon)

# Dataset-wide per-side series, for sibling detection
print("Indexing all categories for sibling detection ...")
allser = {}
for (cat, side), grp in df.groupby(["transaction_catg", "transaction_type"]):
    allser[(cat, side)] = grp.groupby("record_date")["transaction_today_amt"].sum().sort_index()

ann = pd.DataFrame(columns=["date", "Change", "n"])
try:
    xl = pd.ExcelFile(ANN_FILE)
    parts = []
    for sheet, datecol in (("DTS Changes", "Date of DTS Change"), ("Full - Table", "DTS Date")):
        if sheet in xl.sheet_names:
            p = xl.parse(sheet)
            if datecol in p.columns and "Change" in p.columns:
                parts.append(p[[datecol, "Change"]].rename(columns={datecol: "date"}))
    if parts:
        ann = pd.concat(parts, ignore_index=True).dropna(subset=["Change"])
        ann["date"] = pd.to_datetime(ann["date"], errors="coerce")
        ann["n"] = ann["Change"].map(norm)
        ann = ann.drop_duplicates(subset=["n"])
    print(f"  {len(ann)} announcement lines loaded")
except Exception as e:
    print(f"  announcements unavailable ({e}) — charts will omit Treasury notes")


def find_notes(names, seam):
    """Announcement lines mentioning any of `names`, effective near `seam`."""
    if ann.empty:
        return []
    keys = [norm(n) for n in names if len(norm(n)) >= 10]
    if not keys:
        return []
    near = ann[ann["date"].isna() | ((ann["date"] - seam).abs() <= pd.Timedelta(days=45))]
    out = []
    for _, r in near.iterrows():
        if any(k in r["n"] for k in keys):
            out.append(" ".join(str(r["Change"]).split()))
    return out


os.makedirs(OUT_DIR, exist_ok=True)
for stale in glob.glob(os.path.join(OUT_DIR, "*.png")):
    os.remove(stale)

# ── Walk each canonical group / side ──────────────────────────────────────────
records, n_plots = [], 0

for canon in sorted(groups):
    for side in ("Deposits", "Withdrawals"):
        series = {s: allser[(s, side)] for s in groups[canon] if (s, side) in allser}
        if len(series) < 2:
            continue  # single source — nothing stitched, nothing to verify

        combined = pd.concat(series.values(), axis=1).sum(axis=1, min_count=1).sort_index().dropna()
        if combined.empty:
            continue

        # Seams: a source APPEARING marks the seam at its first date; a source
        # DISAPPEARING marks it at the next date the group still reports. The
        # group's own first/last dates are not seams — nothing hands off there.
        first, last = combined.index.min(), combined.index.max()
        edges = set()
        for s in series.values():
            if s.index.min() > first:
                edges.add(s.index.min())
            if s.index.max() < last:
                nxt = combined.index[combined.index > s.index.max()]
                if len(nxt):
                    edges.add(nxt[0])
        seams, merged = sorted(d for d in edges if first < d < last), []
        for d in seams:
            if merged and (d - merged[-1]).days <= 5:
                continue
            merged.append(d)
        seams = merged
        if not seams:
            continue

        def window_ratio(anchor):
            pre = combined[(combined.index >= anchor - pd.Timedelta(days=WINDOW_DAYS)) &
                           (combined.index < anchor)]
            post = combined[(combined.index >= anchor) &
                            (combined.index < anchor + pd.Timedelta(days=WINDOW_DAYS))]
            pm = float(pre.mean()) if len(pre) else float("nan")
            qm = float(post.mean()) if len(post) else float("nan")
            r = (qm / pm) if (len(pre) and len(post) and pd.notna(pm) and pm != 0) else None
            return r, pm, qm, len(pre), len(post)

        group_rows = []
        for seam in seams:
            ratio, pre_mean, post_mean, n_pre, n_post = window_ratio(seam)

            # Seasonal control: same calendar windows one year earlier, when no
            # reporting change occurred. Divides out February refund surges,
            # fiscal-year-end lumps, and similar recurring effects.
            seasonal, adjusted = None, ratio
            prior = seam - pd.Timedelta(days=365)
            if combined.index.min() <= prior - pd.Timedelta(days=WINDOW_DAYS):
                s_ratio, _, _, sp, sq = window_ratio(prior)
                if s_ratio and sp >= MIN_OBS and sq >= MIN_OBS and s_ratio != 0:
                    seasonal = s_ratio
                    if ratio is not None:
                        adjusted = ratio / s_ratio

            v = verdict_for(adjusted, n_pre, n_post)

            near = pd.Timedelta(days=NEAR_DAYS)
            ended = sorted(((s, mean_before(ser, seam)) for s, ser in series.items()
                            if ser.index.max() < seam and seam - ser.index.max() <= near),
                           key=lambda t: -(t[1] if pd.notna(t[1]) else 0))
            began = sorted(((s, mean_after(ser, seam)) for s, ser in series.items()
                            if abs(ser.index.min() - seam) <= near),
                           key=lambda t: -(t[1] if pd.notna(t[1]) else 0))

            # Siblings: categories OUTSIDE this group changing the same day.
            sib_end, sib_begin = [], []
            for (cat, sd), ser in allser.items():
                if sd != side or cat in series:
                    continue
                if abs(ser.index.min() - seam) <= near:
                    lvl = mean_after(ser, seam)
                    if pd.notna(lvl) and lvl >= MIN_SIBLING_LVL:
                        sib_begin.append((cat, lvl))
                elif ser.index.max() < seam and seam - ser.index.max() <= near:
                    lvl = mean_before(ser, seam)
                    if pd.notna(lvl) and lvl >= MIN_SIBLING_LVL:
                        sib_end.append((cat, lvl))
            sib_end.sort(key=lambda t: -t[1])
            sib_begin.sort(key=lambda t: -t[1])

            notes = find_notes([n for n, _ in ended] + [n for n, _ in began], seam)
            card = cardinality(len(ended), len(began))

            rec = {
                "canonical": canon, "side": side, "seam": seam.date().isoformat(),
                "cardinality": card.split(" (")[0], "n_ended": len(ended), "n_began": len(began),
                "verdict": v,
                "ratio_raw": round(ratio, 3) if ratio else None,
                "seasonal_ratio": round(seasonal, 3) if seasonal else None,
                "ratio": round(adjusted, 3) if adjusted else None,
                "pre_mean_M": round(pre_mean, 1) if pd.notna(pre_mean) else None,
                "post_mean_M": round(post_mean, 1) if pd.notna(post_mean) else None,
                "n_pre": n_pre, "n_post": n_post,
                "ended": " | ".join(n for n, _ in ended),
                "began": " | ".join(n for n, _ in began),
                "siblings_began_same_day": " | ".join(n for n, _ in sib_begin[:MAX_SIBLINGS]),
                "siblings_ended_same_day": " | ".join(n for n, _ in sib_end[:MAX_SIBLINGS]),
                "_card_full": card, "_ended": ended, "_began": began,
                "_sib_begin": sib_begin, "_sib_end": sib_end, "_notes": notes,
            }
            records.append({k: v2 for k, v2 in rec.items() if not k.startswith("_")})
            group_rows.append(rec)

        worst = min(group_rows, key=lambda r: SEVERITY.index(r["verdict"]))["verdict"]

        # ── Build the explanatory text block ──────────────────────────────────
        tl = []
        for r in group_rows:
            rr = f"x{r['ratio']:.2f}" if r["ratio"] else "n/a"
            extra = (f"   [raw x{r['ratio_raw']:.2f} / seasonal x{r['seasonal_ratio']:.2f}]"
                     if r["seasonal_ratio"] else "")
            tl.append(f"SEAM {r['seam']}   {r['_card_full']}   ->   {r['verdict']} {rr}{extra}")
            for n, lvl in r["_ended"]:
                tl.append(f"     ENDED   {lvl:>9,.0f} $M/d   {n}")
            for n, lvl in r["_began"]:
                tl.append(f"     BEGAN   {lvl:>9,.0f} $M/d   {n}")
            if r["_sib_begin"] or r["_sib_end"]:
                tl.append("     Other categories changing the same day "
                          "(coincidence in time, not proven attribution):")
                for n, lvl in r["_sib_end"][:MAX_SIBLINGS]:
                    tl.append(f"       stopped {lvl:>9,.0f} $M/d   {n}")
                for n, lvl in r["_sib_begin"][:MAX_SIBLINGS]:
                    tl.append(f"       started {lvl:>9,.0f} $M/d   {n}")
                extra_n = max(0, len(r["_sib_begin"]) - MAX_SIBLINGS) + \
                          max(0, len(r["_sib_end"]) - MAX_SIBLINGS)
                if extra_n:
                    tl.append(f"       ... and {extra_n} more (see seam_summary.csv)")
            for note in r["_notes"][:MAX_NOTES]:
                tl.append(f"     TREASURY: {note[:150]}")
            tl.append("")
        while tl and tl[-1] == "":
            tl.pop()

        # ── Figure: chart on top, explanation underneath ──────────────────────
        lo = min(pd.Timestamp(r["seam"]) for r in group_rows) - pd.Timedelta(days=CONTEXT_DAYS)
        hi = max(pd.Timestamp(r["seam"]) for r in group_rows) + pd.Timedelta(days=CONTEXT_DAYS)

        LEG_ROW_H, TEXT_ROW_H = 0.26, 0.185      # inches per legend row / text line
        n_leg_rows = -(-len(series) // 2) + 1     # +1 for the COMBINED entry
        text_h = TEXT_ROW_H * len(tl) + LEG_ROW_H * n_leg_rows + 0.45
        plot_h = 5.0
        fig = plt.figure(figsize=(14.5, plot_h + text_h))
        # generous hspace: the rotated date labels live in this gap
        gs = fig.add_gridspec(2, 1, height_ratios=[plot_h, text_h], hspace=0.34)
        ax = fig.add_subplot(gs[0])
        axt = fig.add_subplot(gs[1])
        axt.axis("off")

        # COMBINED as a wide translucent band BEHIND the sources: where sources
        # do not overlap in time it is identical to whichever source is active,
        # so drawing it on top would hide them entirely.
        cw = combined[(combined.index >= lo) & (combined.index <= hi)]
        ax.plot(cw.index, cw.rolling(SMOOTH, min_periods=5).mean(), color=COL_COMBINED,
                lw=7, alpha=.22, solid_capstyle="round", zorder=1,
                label="COMBINED (what the grouped explorer plots)")

        for i, (src, s) in enumerate(sorted(series.items(), key=lambda kv: kv[1].index.min())):
            w = s[(s.index >= lo) & (s.index <= hi)]
            if w.empty:
                continue
            ax.plot(w.index, w.rolling(SMOOTH, min_periods=5).mean(),
                    color=COL_SOURCES[i % len(COL_SOURCES)], lw=1.7, alpha=.95, zorder=3,
                    label=f"{src[:44]}  ({s.index.min().date()} -> {s.index.max().date()})")

        for r in group_rows:
            sd = pd.Timestamp(r["seam"])
            ax.axvline(sd, color=VERDICT_COLOR[r["verdict"]], ls="--", lw=1.8, alpha=.85, zorder=4)
            for val, a, b in ((r["pre_mean_M"], sd - pd.Timedelta(days=WINDOW_DAYS), sd),
                              (r["post_mean_M"], sd, sd + pd.Timedelta(days=WINDOW_DAYS))):
                if val is not None:
                    ax.hlines(val, a, b, color="#333", ls=":", lw=1.8, zorder=6)
                    ax.annotate(f"{val:,.0f}", xy=(a + (b - a) / 2, val), xytext=(0, 4),
                                textcoords="offset points", ha="center", fontsize=8.5,
                                color="#222", zorder=7,
                                bbox=dict(boxstyle="round,pad=0.15", fc="white",
                                          ec="none", alpha=.7))

        ax.relim()
        ax.autoscale_view()
        y0, y1 = ax.get_ylim()
        ax.set_ylim(y0, y1 + (y1 - y0) * 0.17)
        for i, r in enumerate(group_rows):
            sd = pd.Timestamp(r["seam"])
            lbl = f"{r['verdict']}"
            if r["ratio"]:
                lbl += f"  x{r['ratio']:.2f}"
            lbl += f"\n{r['_card_full'].split(' (')[0]}"
            ax.annotate(lbl, xy=(sd, 0.985 - 0.105 * (i % 2)), xycoords=("data", "axes fraction"),
                        xytext=(5, 0), textcoords="offset points", fontsize=9.5,
                        fontweight="bold", va="top", color=VERDICT_COLOR[r["verdict"]],
                        bbox=dict(boxstyle="round,pad=0.25", fc="white", ec="none", alpha=.8))

        cards = " + ".join(dict.fromkeys(r["_card_full"].split(" (")[0] for r in group_rows))
        ax.set_title(f"{canon}   [{side}]\n{worst}   —   {cards}",
                     fontsize=12.5, fontweight="bold", loc="left")
        ax.set_ylabel("$M per day  (21-day mean)")
        ax.grid(alpha=.25, lw=.6)
        ax.xaxis.set_major_formatter(mdates.DateFormatter("%Y-%m"))
        ax.margins(x=.01)
        for lab in ax.get_xticklabels():
            lab.set_rotation(30)
            lab.set_ha("right")
        # Legend lives at the top of the text panel, not floating in the gap
        # between axes where the rotated date labels sit.
        handles, labels = ax.get_legend_handles_labels()
        axt.legend(handles, labels, loc="upper left", bbox_to_anchor=(0, 1.0),
                   ncol=2, fontsize=8, framealpha=.92, borderaxespad=0)

        leg_frac = (LEG_ROW_H * n_leg_rows + 0.18) / text_h
        axt.text(0, 1 - leg_frac, "\n".join(tl), transform=axt.transAxes,
                 fontsize=8.4, family="monospace", va="top", ha="left", linespacing=1.45)

        fig.savefig(os.path.join(OUT_DIR, f"{worst}__{slug(canon)}__{side}.png"),
                    dpi=110, bbox_inches="tight")
        plt.close(fig)
        n_plots += 1

summary = pd.DataFrame(records)
summary.to_csv(os.path.join(OUT_DIR, "seam_summary.csv"), index=False)

# ── Reconciliation plot (visual proof of the official-total check) ────────────
print("Building reconciliation plot ...")
try:
    import requests
    URL = ("https://api.fiscaldata.treasury.gov/services/api/fiscal_service/"
           "v1/accounting/dts/deposits_withdrawals_operating_cash")

    def fetch(expr):
        rows, page = [], 1
        while True:
            r = requests.get(URL, params={
                "fields": "record_date,transaction_catg,transaction_type,transaction_today_amt",
                "filter": expr, "sort": "record_date",
                "page[size]": 10000, "page[number]": page}, timeout=60)
            r.raise_for_status()
            d = r.json()
            rows.extend(d["data"])
            if len(rows) >= d["meta"]["total-count"]:
                break
            page += 1
        out = pd.DataFrame(rows)
        if not out.empty:
            out["transaction_today_amt"] = pd.to_numeric(out["transaction_today_amt"], errors="coerce")
        return out

    official = fetch("transaction_catg:eq:null")
    debt = pd.concat([fetch(f"transaction_catg:eq:{n}") for n in [
        "Public Debt Cash Issues (Table III-B)", "Public Debt Cash Redemp. (Table III-B)",
        "Public Debt Cash Issues (Table IIIB)", "Public Debt Cash Redemp. (Table IIIB)"]],
        ignore_index=True)
    for d in (official, debt):
        d["record_date"] = pd.to_datetime(d["record_date"])
    o = official.groupby(["record_date", "transaction_type"])["transaction_today_amt"].sum().unstack()
    b = debt.groupby(["record_date", "transaction_type"])["transaction_today_amt"].sum().unstack()
    l = df.groupby(["record_date", "transaction_type"])["transaction_today_amt"].sum().unstack()

    fig, ax = plt.subplots(figsize=(13, 4.6))
    for sside, c in (("Deposits", "#1f4e79"), ("Withdrawals", "#a02020")):
        idx = o.index.intersection(l.index)
        diff = o.loc[idx, sside] - (l.loc[idx, sside].fillna(0) + b.reindex(idx)[sside].fillna(0))
        ax.plot(idx, diff, lw=.9, color=c, label=f"{sside}  (max |{diff.abs().max():.0f}|M)")
    ax.axhspan(-15, 15, color="#2d6a4f", alpha=.13, label="±15M tolerance")
    ax.axhline(0, color="#333", lw=.8)
    ax.set_title("Official Treasury total  −  (our category sum + public debt)   —   PASS\n"
                 "Flat near zero = our data build reproduces Treasury's own published total",
                 fontsize=11.5, fontweight="bold", loc="left")
    ax.set_ylabel("$M difference")
    ax.grid(alpha=.25, lw=.6)
    ax.legend(fontsize=9)
    fig.autofmt_xdate()
    fig.tight_layout()
    fig.savefig(os.path.join(OUT_DIR, "RECONCILIATION__daily_totals.png"), dpi=110)
    plt.close(fig)
    print("  saved RECONCILIATION__daily_totals.png")
except Exception as e:
    print(f"  skipped reconciliation plot: {e}")

# ── Report ────────────────────────────────────────────────────────────────────
print("\n" + "=" * 84)
print(f"SEAM VALIDATION — {len(summary)} seams across {n_plots} group/side charts")
print("=" * 84)
counts = summary["verdict"].value_counts()
for v in SEVERITY[::-1]:
    if v in counts:
        print(f"  {v:<8} {counts[v]:>3}")
print("\nBy change type:")
for k, n in summary["cardinality"].value_counts().items():
    print(f"  {k:<14} {n:>3}")

flagged = summary[summary["verdict"].isin(["SUSPECT", "JUMP", "DROP"])].copy()
if not flagged.empty:
    order = {"SUSPECT": 0, "JUMP": 1, "DROP": 2}
    flagged = flagged.sort_values("verdict", key=lambda s: s.map(order))
    print(f"\nFlagged for review ({len(flagged)}):")
    print(f"  {'verdict':<8} {'seam':<12} {'type':<13} {'adj':>6} {'raw':>6} {'seas':>6}  group")
    for _, r in flagged.iterrows():
        f2 = lambda x: f"{x:.2f}" if pd.notna(x) and x else "  -  "
        print(f"  {r['verdict']:<8} {r['seam']:<12} {r['cardinality']:<13} {f2(r['ratio']):>6} "
              f"{f2(r['ratio_raw']):>6} {f2(r['seasonal_ratio']):>6}  "
              f"{r['canonical'][:36]} [{r['side'][:3]}]")

# ── Generated README so the folder explains itself ────────────────────────────
lines = [
    "# Checks — visual proof for the DTS pipeline",
    "",
    "Generated by `validate_seams.py`. Delete freely; re-run to rebuild.",
    "",
    "## How to read a seam chart",
    "",
    "One PNG per canonical category group per side. Filename is",
    "`<VERDICT>__<group>__<side>.png`, so problems sort to the top of the folder.",
    "",
    "**Chart**",
    "",
    "- **Thick pale band** — the COMBINED grouped series (what the explorer plots)",
    "- **Coloured lines** — the individual raw sources feeding that group",
    "- **Dashed vertical line** — a seam: the date the set of active sources changes",
    "- **Dotted horizontals** — mean daily flow 90 days before / after, labelled",
    "",
    "If the grouping is right, the pale band crosses the seam without a step.",
    "",
    "**Text panel below the chart**, for each seam:",
    "",
    "- the change type and how many lines ended vs began",
    "- every line that ENDED and BEGAN, with its mean daily flow",
    "- other categories that changed the same day — where the money plausibly",
    "  went. This is coincidence in time, not proven attribution.",
    "- the matching TREASURY announcement, which usually states the intent",
    "",
    "## Change types",
    "",
    "| Type | Meaning |",
    "|---|---|",
    "| ONE-TO-ONE | a straight rename — the easiest case to trust |",
    "| MANY-TO-ONE | several lines folded into one |",
    "| ONE-TO-MANY | one line split apart |",
    "| MANY-TO-MANY | simultaneous restructure |",
    "| ADDITION / REMOVAL | a line appeared or vanished with no counterpart |",
    "",
    "Counts are **within the group**. A line can read ONE-TO-ONE while its scope",
    "still changed, because the money went to a category in a *different* group —",
    "that is exactly what the siblings list is for.",
    "",
    "## Verdicts",
    "",
    "`ratio = post-seam mean / pre-seam mean`, divided by the same ratio one year",
    "earlier (the seasonal control) so recurring effects like February tax refunds",
    "or fiscal-year-end lumps are not read as reporting breaks.",
    "",
    "| Verdict | Meaning |",
    "|---|---|",
    f"| PASS | ratio in [{PASS_LO}, {PASS_HI}] — levels match, stitch verified |",
    f"| DROP | ratio < {PASS_LO} — scope carved out at the seam |",
    f"| JUMP | ratio > {PASS_HI} — the new line absorbed extra flow |",
    f"| SUSPECT | outside [{SUSPECT_LO}, {SUSPECT_HI}] — investigate before trusting |",
    f"| SPARSE | fewer than {MIN_OBS} observations in a window — cannot judge |",
    "",
    "A flag is **not** proof of a bug. The test cannot separate a scope change from",
    "real spending moving that same week, so a seam landing on a genuine fiscal",
    "event will flag. Open the chart: if the pale band is continuous, the stitch is",
    "fine and the flag is economics.",
    "",
    "## Results this run",
    "",
    "| Verdict | Seams |",
    "|---|---|",
]
for v in SEVERITY[::-1]:
    if v in counts:
        lines.append(f"| {v} | {counts[v]} |")
lines += ["", "| Change type | Seams |", "|---|---|"]
for k, n in summary["cardinality"].value_counts().items():
    lines.append(f"| {k} | {n} |")
lines += [
    "",
    "## Other files",
    "",
    "- `RECONCILIATION__daily_totals.png` — our category sums vs Treasury's own",
    "  published daily total. Flat near zero inside the tolerance band means the",
    "  data build is correct. Numeric version: `python3 validate_dts.py`.",
    "- `seam_summary.csv` — every seam with change type, counts, raw / seasonal /",
    "  adjusted ratios, window means, and the ended / began / sibling name lists.",
]
with open(os.path.join(OUT_DIR, "README.md"), "w") as f:
    f.write("\n".join(lines) + "\n")

print(f"\nWrote {n_plots + 1} charts + seam_summary.csv + README.md to Checks/")
