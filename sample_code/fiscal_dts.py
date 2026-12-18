#!/usr/bin/env python3
"""
fiscal_dts.py: clean, comparable time series from the U.S. Daily Treasury Statement.

A self-contained script that turns Treasury's daily cash report into weekly series and
year-over-year growth, and checks its own ingestion against Treasury's published totals
before using any of it.

    fetch (public API)  ->  reconcile to published totals (gate)
      ->  drop non-economic lines, stitch renamed lines  ->  weekly sum + YoY  ->  chart

The DTS is an operational document, not a dataset. Treasury records ~180 line items of
federal cash each business day and has renamed, split and merged them over 20 years without
flagging the breaks, so a plain groupby produces series that change meaning mid-chart. The
category map and the reconciliation below handle that.

Run:
    pip install pandas requests matplotlib
    python fiscal_dts.py --start 2024-01-01 --end 2026-11-30 --category tariffs
    pytest test_fiscal_dts.py        # offline unit tests

Data: U.S. Treasury Daily Treasury Statement via the FiscalData API (public domain, no key).
https://fiscaldata.treasury.gov/datasets/daily-treasury-statement/
"""
from __future__ import annotations

import argparse
import time
from pathlib import Path

import matplotlib
matplotlib.use("Agg")  # headless backend; safe to import in tests
import matplotlib.dates as mdates
import matplotlib.pyplot as plt
from matplotlib.patches import Polygon, Rectangle
import pandas as pd
import requests

# ── Configuration ─────────────────────────────────────────────────────────────
# Analysis categories: each sums DTS lines matched by raw Treasury name OR by the canonical
# name after RENAMES below. "__TOTAL__" means every line on that side (post-exclusions).
CATEGORIES = [
    {"id": "receipts_total", "side": "Deposits",    "lines": ["__TOTAL__"]},
    {"id": "outlays_total",  "side": "Withdrawals", "lines": ["__TOTAL__"]},
    {"id": "tariffs",        "side": "Deposits",    "lines": ["DHS - Customs Duties, Taxes, and Fees"]},
    {"id": "interest",       "side": "Withdrawals", "lines": ["Interest on Treasury Securities"]},
    {"id": "unemployment",   "side": "Withdrawals", "lines": ["DOL - Unemployment Benefits",
                                                              "Unemployment Assist - FEMA Lost Wage Pmt"]},
    {"id": "medicare",       "side": "Withdrawals", "lines": ["Medicare"]},
    {"id": "social_security","side": "Withdrawals", "lines": ["SSA - Benefits Payments"]},
    {"id": "medicaid",       "side": "Withdrawals", "lines": ["HHS - Grants to States for Medicaid"]},
    {"id": "defense",        "side": "Withdrawals", "lines": ["Dept of Defense (DoD) - misc", "DoD - Health",
                                                              "DoD - Military Active Duty Pay",
                                                              "DoD - Military Retirement"]},
    {"id": "veterans",       "side": "Withdrawals", "lines": ["Dept of Veterans Affairs (VA)", "VA - Benefits"]},
    {"id": "snap",           "side": "Withdrawals", "lines": ["USDA - Supp Nutrition Assist Prog (SNAP)"]},
]

# The major spending programs, drawn as shares of total outlays in the "where spending goes"
# exhibit. Everything not named here falls into an "all other outlays" residual.
SPENDING_COMPOSITION = ["social_security", "medicare", "medicaid", "defense",
                        "veterans", "interest", "unemployment", "snap"]
SPEND_LABEL = {
    "social_security": "Social Security", "medicare": "Medicare", "medicaid": "Medicaid",
    "defense": "Defense", "veterans": "Veterans", "interest": "Interest on the debt",
    "unemployment": "Unemployment", "snap": "SNAP (food assistance)",
}

# Treasury's own published per-side total rows carry this category value.
TOTAL_ROW = "null"

# Not economic flows. Dropped for analysis but kept for reconciliation, since they are part
# of the published total: cash moved between Treasury's accounts, and gross debt rollover.
EXCLUDE = {
    "Transfers from Depositaries", "Transfers to Depositaries",
    "Public Debt Cash Issues (Table IIIB)", "Public Debt Cash Redemp. (Table IIIB)",
    "Public Debt Cash Issues (Table III-B)", "Public Debt Cash Redemp. (Table III-B)",
}

# Canonical renames {raw name -> stable name} that stitch a split/renamed line back to one
# series. Treasury renames lines without flagging it, so a single-name match reads zero
# before the current spelling exists, which shows up as a fake spike at the rename. Two cases:
#   * Medicare: the March-2020 restructure split one line into four trust-fund lines.
#   * Customs duties: three names over time (2019 "Customs and Certain Excise Taxes" ->
#     2020-05 "DHS - Customs and Certain Excise Taxes" -> 2025-11 "DHS - Customs Duties,
#     Taxes, and Fees"). Without stitching, the tariff series looks flat until Nov 2025.
# A parsing quirk in the older DTS format emitted the same line under hundreds of distinct
# names, one per day's closing balance ("...(closing balance $ 37)", "...$ 129", ...). They
# are one line, not hundreds, and are folded to a single canonical name before anything else.
CHANGE_IN_BALANCE_PREFIX = "Change in Balance of Uncollected Funds"

RENAMES = {
    "Medicare and Other CMS Payments": "Medicare",
    "Medicare Advantage - Part C&D Payments": "Medicare",
    "HHS - Federal Hospital Insr Trust Fund": "Medicare",
    "HHS - Federal Supple Med Insr Trust Fund": "Medicare",
    "Customs and Certain Excise Taxes": "DHS - Customs Duties, Taxes, and Fees",
    "DHS - Customs and Certain Excise Taxes": "DHS - Customs Duties, Taxes, and Fees",
}

ENDPOINT = ("https://api.fiscaldata.treasury.gov/services/api/fiscal_service/"
            "v1/accounting/dts/deposits_withdrawals_operating_cash")
WEEK = "W-FRI"              # DTS weeks conventionally end Friday
RECON_TOLERANCE = 20.0     # $M; absorbs line-level rounding, catches a dropped line/page

# The "published total == sum of all line items" identity holds cleanly only from
# 2023-10-01 (FY2024). On 2023-10-02 Treasury broke the "Other Withdrawals" lump into
# separate daily lines (DoD pay, retirement and health, USPS, and others). Earlier formats
# (2005, 2012, 2022-04-18, 2023-02-14) structured the table differently, so the simple
# reconciliation does not apply there.
# Verified empirically: 0 mismatching day-sides since this date, ~124/quarter before it.
# Reconciliation is therefore scoped to the current format; earlier series are shown for
# context only, not re-validated here.
RECON_START = "2023-10-01"


# ── Fetch (the only networked function) ───────────────────────────────────────
def fetch_dts(start: str, end: str, *, session: requests.Session | None = None) -> pd.DataFrame:
    """Fetch every DTS deposit/withdrawal line in [start, end]; return a tidy frame.

    Columns: record_date (datetime), transaction_catg (str), side (str), amount ($M float).
    Isolated from all logic below so the rest of the script is pure and testable offline.
    """
    http = session or requests.Session()
    rows: list[dict] = []
    page = 1
    while True:
        resp = http.get(ENDPOINT, timeout=60, params={
            "fields": "record_date,transaction_catg,transaction_type,transaction_today_amt",
            "filter": f"record_date:gte:{start},record_date:lte:{end}",
            "sort": "record_date", "page[size]": 10_000, "page[number]": page,
        })
        resp.raise_for_status()
        payload = resp.json()
        rows.extend(payload["data"])
        if len(rows) >= payload["meta"]["total-count"] or not payload["data"]:
            break
        page += 1
        time.sleep(0.2)
    if not rows:
        raise ValueError(f"API returned no rows for {start}..{end}")
    return tidy(pd.DataFrame(rows))


def tidy(raw: pd.DataFrame) -> pd.DataFrame:
    """Type and rename the raw API frame into the canonical shape (kept separate for tests)."""
    df = raw.rename(columns={"transaction_type": "side"}).copy()
    df["record_date"] = pd.to_datetime(df["record_date"])
    df["amount"] = pd.to_numeric(df["transaction_today_amt"], errors="coerce")
    return df[["record_date", "transaction_catg", "side", "amount"]]


PUBDEBT = ("https://api.fiscaldata.treasury.gov/services/api/fiscal_service/"
           "v1/accounting/dts/public_debt_transactions")


def fetch_bill_issuance(start: str, end: str, *, session: requests.Session | None = None) -> pd.Series:
    """Gross marketable Treasury-bill issuance (DTS Table III-B), as a weekly $B series.

    This is the "rollover" flow. Bills are zero-coupon, so their interest is the discount
    realized at redemption and never appears on the DTS interest line. Only this churn of
    reissuing maturing bills does. Returned on the same W-FRI grid as the weekly table so it
    lines up with the coupon-interest series.
    """
    http = session or requests.Session()
    rows: list[dict] = []
    page = 1
    while True:
        resp = http.get(PUBDEBT, timeout=60, params={
            "fields": "record_date,transaction_today_amt",
            "filter": (f"record_date:gte:{start},record_date:lte:{end},"
                       "transaction_type:eq:Issues,security_market:eq:Marketable,security_type:eq:Bills"),
            "sort": "record_date", "page[size]": 10_000, "page[number]": page,
        })
        resp.raise_for_status()
        payload = resp.json()
        rows.extend(payload["data"])
        if len(rows) >= payload["meta"]["total-count"] or not payload["data"]:
            break
        page += 1
        time.sleep(0.2)
    df = pd.DataFrame(rows)
    df["record_date"] = pd.to_datetime(df["record_date"])
    df["amt"] = pd.to_numeric(df["transaction_today_amt"], errors="coerce")
    return df.groupby("record_date")["amt"].sum().resample(WEEK).sum() / 1_000.0  # $B/week


# ── Validate: reconcile line items to Treasury's published totals ─────────────
def reconcile(df: pd.DataFrame, tolerance: float = RECON_TOLERANCE) -> pd.DataFrame:
    """Per-(date, side) report comparing summed line items to the published total row.

    Sums *all* non-total lines (transfers and debt included) because those are part of the
    published total: this validates that the pull is complete and faithful, not the later
    analytical exclusions. A few-$M residual is expected (every line rounds to $1M).
    """
    published = (df[df["transaction_catg"] == TOTAL_ROW]
                 .groupby(["record_date", "side"])["amount"].sum().rename("published_total"))
    line_sum = (df[df["transaction_catg"] != TOTAL_ROW]
                .groupby(["record_date", "side"])["amount"].sum().rename("line_item_sum"))
    report = pd.concat([published, line_sum], axis=1).reset_index()
    report["abs_diff"] = (report["published_total"] - report["line_item_sum"]).abs()
    report["ok"] = report["abs_diff"] <= tolerance
    return report.sort_values(["record_date", "side"]).reset_index(drop=True)


def summarise(report: pd.DataFrame) -> dict:
    """Condense a reconciliation report into headline pass/fail numbers."""
    return {"days_x_sides": len(report), "failures": int((~report["ok"]).sum()),
            "max_abs_diff": float(report["abs_diff"].max()),
            "mean_abs_diff": round(float(report["abs_diff"].mean()), 3),
            "passed": bool(report["ok"].all())}


# ── Clean + aggregate ─────────────────────────────────────────────────────────
def clean(df: pd.DataFrame) -> pd.DataFrame:
    """Drop total rows and non-economic lines, then add a stitched ``canonical`` column.

    ``canonical`` folds the two kinds of noise in Treasury's line names into one stable series:
    the ``closing balance $X`` parsing variants collapse to a single name, and the documented
    RENAMES stitch each renamed/split line back together.
    """
    out = df[(df["transaction_catg"] != TOTAL_ROW) & (~df["transaction_catg"].isin(EXCLUDE))].copy()

    def _canon(name: str) -> str:
        if str(name).startswith(CHANGE_IN_BALANCE_PREFIX):
            return CHANGE_IN_BALANCE_PREFIX
        return RENAMES.get(name, name)

    out["canonical"] = out["transaction_catg"].map(_canon)
    return out


def build_weekly(df: pd.DataFrame, categories: list[dict] = CATEGORIES) -> pd.DataFrame:
    """Aggregate the tidy frame into a weekly table ($B), one column per category.

    Adds ``days_in_period`` and a ``partial`` flag for weeks the data does not fully cover,
    so edge weeks are not mistaken for real dips.
    """
    cleaned = clean(df)
    days = pd.Index(sorted(cleaned["record_date"].unique()))
    first_day, last_day = days.min(), days.max()

    daily: dict[str, pd.Series] = {}
    for cat in categories:
        on_side = cleaned["side"] == cat["side"]
        if cat["lines"] == ["__TOTAL__"]:
            sel = cleaned[on_side]
        else:
            names = set(cat["lines"])
            sel = cleaned[on_side & (cleaned["transaction_catg"].isin(names)
                                     | cleaned["canonical"].isin(names))]
        daily[cat["id"]] = sel.groupby("record_date")["amount"].sum()

    frame = (pd.DataFrame(daily).reindex(days).fillna(0.0) / 1_000.0)  # $M -> $B
    weekly = frame.resample(WEEK).sum()
    present = pd.Series(1, index=days).resample(WEEK).sum()
    weekly.insert(0, "days_in_period", present.reindex(weekly.index).fillna(0).astype(int))
    weekly.insert(1, "partial", [_is_partial(w, first_day, last_day) for w in weekly.index])
    weekly.index.name = "week_ending"
    return weekly.round(3)


def _is_partial(week_end, first_day, last_day) -> int:
    """1 if this week extends before the first or after the last day of available data."""
    week_start = week_end - pd.Timedelta(days=6)
    before = len(pd.bdate_range(week_start, first_day - pd.Timedelta(days=1))) > 0
    after = len(pd.bdate_range(last_day + pd.Timedelta(days=1), week_end)) > 0
    return int(before or after)


def yoy_growth(level: pd.Series, *, window: int = 4, lag: int = 52) -> pd.Series:
    """YoY % growth of a trailing ``window``-week sum.

    A trailing sum holds a stable count of lumpy, calendar-driven cash events before the
    52-week comparison, which keeps timing noise out of the growth rate. Coupon interest
    lands on ~2 days a month, so it uses window=26.
    """
    trailing = level.rolling(window).sum()
    out = (trailing / trailing.shift(lag) - 1.0) * 100.0
    return out.where(out.abs() != float("inf"))  # guard a zero base (e.g. a line not yet in use)


# ── Charts ────────────────────────────────────────────────────────────────────
INK, MUTED, GRID = "#1b1b1b", "#8a8a8a", "#e8e8e8"


def _style():
    plt.rcParams.update({
        "font.size": 11, "font.family": "DejaVu Sans", "figure.dpi": 140,
        "axes.edgecolor": "#aaaaaa", "axes.linewidth": 0.8,
        "axes.titlesize": 13, "axes.titleweight": "bold",
    })


def _fmt_yoy_axis(ax):
    """Shared axis formatting for YoY charts: %-axis, year ticks, open spines, light grid."""
    ax.yaxis.set_major_formatter(plt.FuncFormatter(lambda v, _: f"{v:+.0f}%"))
    ax.xaxis.set_major_locator(mdates.YearLocator())
    ax.xaxis.set_major_formatter(mdates.DateFormatter("%Y"))
    for spine in ("top", "right"):
        ax.spines[spine].set_visible(False)
    ax.grid(color=GRID, lw=0.8)


def _yoy_chart(ax, series, color, *, events=(), peak_in=None, latest=True):
    """Draw one styled YoY line with a zero baseline, event markers and annotations."""
    g = series.dropna()
    ax.axhline(0, color=INK, lw=0.9)
    ax.plot(g.index, g, color=color, lw=2.4)
    ax.fill_between(g.index, 0, g, color=color, alpha=0.07)
    for date, label in events:
        d = pd.Timestamp(date)
        if g.index.min() <= d <= g.index.max():
            ax.axvline(d, color=MUTED, lw=1.1, ls="--")
            ax.annotate(label, xy=(d, 1), xycoords=("data", "axes fraction"),
                        xytext=(5, -10), textcoords="offset points",
                        fontsize=8.5, color=MUTED, va="top")
    if peak_in is not None:
        seg = g.loc[peak_in[0]:peak_in[1]]
        if len(seg):
            pk = seg.idxmax()
            ax.annotate(f"peak {seg.max():+.0f}%", xy=(pk, seg.max()),
                        xytext=(6, 2), textcoords="offset points", fontsize=9,
                        color=color, fontweight="bold")
    if latest:
        last = g.index[-1]
        ax.annotate(f"{g.iloc[-1]:+.0f}%", xy=(last, g.iloc[-1]),
                    xytext=(4, 0), textcoords="offset points", fontsize=9,
                    color=color, fontweight="bold", va="center")
    _fmt_yoy_axis(ax)


# ── Exhibit charts ─────────────────────────────────────────────────────────────
def _funnel_fig(layers):
    """Draw the category-collapse funnel: three stacked bars, widths = line counts."""
    fig, ax = plt.subplots(figsize=(9.2, 5.0))
    maxw, h, ys, centers = layers[0][0], 0.56, [2, 1, 0], []
    for (count, color, _t, _s), y in zip(layers, ys):
        ax.add_patch(Rectangle((-count / 2, y - h / 2), count, h,
                               facecolor=color, edgecolor="white", lw=1.5, zorder=3))
        if count >= 90:
            ax.text(0, y, f"{count:,}", ha="center", va="center", color="white",
                    fontsize=18, fontweight="bold", zorder=4)
        else:
            ax.text(-count / 2 - 8, y, f"{count:,}", ha="right", va="center", color=color,
                    fontsize=16, fontweight="bold", zorder=4)
        centers.append((count, y))
    for (w1, y1), (w2, y2) in zip(centers, centers[1:]):
        ax.add_patch(Polygon([(-w1 / 2, y1 - h / 2), (w1 / 2, y1 - h / 2),
                              (w2 / 2, y2 + h / 2), (-w2 / 2, y2 + h / 2)],
                             closed=True, facecolor="#cfcfcf", alpha=0.35, edgecolor="none", zorder=1))
    for (count, color, title, sub), y in zip(layers, ys):
        ax.text(maxw / 2 + 18, y + 0.07, title, ha="left", va="center",
                fontsize=12.5, fontweight="bold", color=color)
        ax.text(maxw / 2 + 18, y - 0.18, sub, ha="left", va="center", fontsize=9, color="#444")
    for (c1, *_), (c2, *_), ymid in [(layers[0], layers[1], 1.5), (layers[1], layers[2], 0.5)]:
        ax.text(-maxw / 2 - 10, ymid, f"÷{c1 / c2:.1f}", ha="right", va="center",
                fontsize=11, color="#555", fontweight="bold")
    ax.set_xlim(-maxw / 2 - 70, maxw / 2 + 300)
    ax.set_ylim(-0.7, 2.7)
    ax.axis("off")
    ax.set_title("From Treasury's raw line items to legible fiscal series", loc="center", y=1.02)
    return fig


def _composition_fig(shares: pd.Series):
    """Horizontal bar of each program's share of total outlays (sorted, with an 'other' residual)."""
    fig, ax = plt.subplots(figsize=(9.2, 4.8))
    s = shares.sort_values()
    colors = ["#9aa0a6" if lbl == "All other outlays" else "#1f4e79" for lbl in s.index]
    ax.barh(s.index, s.values, color=colors, edgecolor="white")
    for y, v in enumerate(s.values):
        ax.text(v + 0.4, y, f"{v:.0f}%", va="center", fontsize=9.5, color=INK, fontweight="bold")
    ax.set_xlim(0, max(s.values) * 1.15)
    ax.set_xlabel("share of total federal outlays, last 52 weeks")
    for spine in ("top", "right"):
        ax.spines[spine].set_visible(False)
    ax.grid(axis="x", color=GRID, lw=0.8)
    ax.set_axisbelow(True)
    ax.set_title("Composition of federal outlays, last 52 weeks")
    return fig


# ── Report: four charts, one computed caption each ────────────────────────────
def generate_report(raw: pd.DataFrame, weekly: pd.DataFrame, bills: pd.Series,
                    recon: dict, outdir: Path) -> Path:
    """Write analysis.md: four charts, each with one short caption computed from the data.

    ``raw`` is the pre-clean frame, used only to count the category collapse. ``weekly`` and
    ``bills`` drive the charts. Captions are generated so the figures stay in step on a refresh.
    """
    _style()
    through = weekly.index[-1]

    def save(fig, name):
        p = outdir / name
        fig.savefig(p, bbox_inches="tight"); plt.close(fig)
        return name

    # 1) Category collapse, counted from this run's own pull.
    raw_names = raw.loc[raw["transaction_catg"] != TOTAL_ROW, "transaction_catg"].astype(str)
    n_raw = raw_names.nunique()
    n_junk = raw_names[raw_names.str.startswith(CHANGE_IN_BALANCE_PREFIX)].nunique()
    n_canon = clean(raw)["canonical"].nunique()
    n_tracked = len([c for c in CATEGORIES if c["lines"] != ["__TOTAL__"]])
    layers = [
        (n_raw, "#c0392b", "Raw Treasury line items",
         f"as reported, incl. {n_junk} “closing balance $X”\nparsing variants that are really one line"),
        (n_canon, "#e08a1e", "Canonical series",
         "after folding the parsing junk and the\ndocumented renames onto stable names"),
        (max(n_tracked, 8), "#2e7d32", "Tracked economic series",
         "the headline categories in this note;\nthe rest roll into an 'all other' residual"),
    ]
    c1 = (f"Treasury reports the operating cash under {n_raw:,} distinct line-item names over the period, "
          f"{n_junk} of them one-off “closing balance $X” parsing variants of a single line. "
          f"Folding those and the documented renames leaves {n_canon} canonical series, tracked here as "
          f"{n_tracked} economic categories.")
    img1 = save(_funnel_fig(layers), "1_category_collapse.png")

    # 2) Tariffs.
    s = yoy_growth(weekly["tariffs"], window=4).loc["2023-01":]
    fig, ax = plt.subplots(figsize=(9, 4.6))
    _yoy_chart(ax, s, "#c55a11", events=[("2025-04-02", '"Liberation Day" tariffs')],
               peak_in=("2025-04", None))
    ax.set_title("Customs duties (tariff receipts), year-over-year growth")
    ax.set_ylabel("YoY growth")
    lvl = weekly["tariffs"]
    pre = lvl.loc["2024-01":"2024-12"].mean()          # avg weekly customs receipts, 2024
    now = lvl.iloc[-13:].mean()                        # avg weekly, most recent quarter
    tyoy = yoy_growth(weekly["tariffs"], window=4)
    tp, tpd = tyoy.loc["2025-04":].dropna().max(), tyoy.loc["2025-04":].dropna().idxmax()
    c2 = (f"Customs receipts rose after the April 2025 tariffs, peaking near {tp:+.0f}% year-over-year in "
          f"{tpd:%b %Y}. Weekly collections now average ${now:.1f}B against ${pre:.1f}B through 2024, about "
          f"{now/pre:.1f}x. The series is stitched across three renames of the customs line; without that "
          f"it reads flat until the current name appears in late 2025.")
    img2 = save(fig, "2_tariffs.png")

    # 3) Composition of outlays.
    last52 = weekly.iloc[-52:]
    outlays = float(last52["outlays_total"].sum())
    comp = {SPEND_LABEL[c]: float(last52[c].sum()) / outlays * 100.0 for c in SPENDING_COMPOSITION}
    comp["All other outlays"] = 100.0 - sum(comp.values())
    shares = pd.Series(comp)
    top = shares.drop("All other outlays").sort_values(ascending=False)
    c3 = (f"Over the last 52 weeks, Social Security was {top['Social Security']:.0f}% of federal outlays, "
          f"Medicare {top['Medicare']:.0f}%, and interest on the debt {top['Interest on the debt']:.0f}%. "
          f"The five largest programs came to {top.iloc[:5].sum():.0f}%, and the remaining "
          f"{shares['All other outlays']:.0f}% is spread across every other agency.")
    img3 = save(_composition_fig(shares), "3_where_spending_goes.png")

    # 4) Interest, coupon (notes/bonds) vs T-bill rollover.
    coupon = yoy_growth(weekly["interest"], window=26)   # half-year sum; coupons land ~2 days/month
    roll = yoy_growth(bills, window=26)
    fig, ax = plt.subplots(figsize=(9, 4.6))
    ax.axhline(0, color=INK, lw=0.9)
    cc, rr = coupon.loc["2022-01":].dropna(), roll.loc["2022-01":].dropna()
    ax.plot(cc.index, cc, color="#2e7d32", lw=2.4, label="coupon interest (notes & bonds)")
    ax.plot(rr.index, rr, color="#1f4e79", lw=2.2, label="T-bill rollover (gross issuance)")
    d = pd.Timestamp("2022-03-16")
    ax.axvline(d, color=MUTED, lw=1.1, ls="--")
    ax.annotate("Fed hiking begins", xy=(d, 1), xycoords=("data", "axes fraction"),
                xytext=(5, -10), textcoords="offset points", fontsize=8.5, color=MUTED, va="top")
    ax.set_title("Interest: coupon (notes & bonds) vs T-bill rollover, year-over-year growth")
    ax.set_ylabel("YoY growth")
    ax.legend(loc="upper right", frameon=False, fontsize=9)
    _fmt_yoy_axis(ax)
    ip = coupon.loc["2023-01":"2025-06"].max()
    coupon_latest = coupon.dropna().iloc[-1]
    roll_4wk = bills.iloc[-4:].sum() / 1000.0          # $T, gross bill issuance, last 4 weeks
    coupon_4wk = weekly["interest"].iloc[-4:].sum()    # $B, coupon interest, last 4 weeks
    c4 = (f"The DTS interest line is coupon interest on notes and bonds. Bills pay no coupon, so their cost "
          f"is not here. Coupon interest grew about {ip:+.0f}% year-over-year at its 2023 peak and is now "
          f"{coupon_latest:+.0f}%. Gross bill issuance ran ${roll_4wk:,.1f}T over the last four weeks "
          f"against ${coupon_4wk:,.0f}B of coupon interest. The cost of the bills is the discount realized "
          f"at redemption, which sits in the debt tables rather than on this line.")
    img4 = save(fig, "4_interest_split.png")

    md = f"""# U.S. federal cash from the Daily Treasury Statement

Weekly series, {weekly.index[0]:%b %Y} to {through:%b %Y}. Growth rates are year-over-year on a
trailing-sum basis. Generated by `fiscal_dts.py --report`.

Data check. Since the {RECON_START} DTS format revision, every day reconciles to Treasury's
published totals: {recon['days_x_sides']:,} day-sides, {recon['failures']} failures, max drift
${recon['max_abs_diff']:.0f}M (line-level $1M rounding). The report is written only if that passes.
Earlier years are shown for context and are not re-reconciled.

## 1. Category collapse
![Category collapse]({img1})

{c1}

## 2. Tariff receipts
![Tariffs]({img2})

{c2}

## 3. Composition of outlays
![Composition of outlays]({img3})

{c3}

## 4. Interest: coupon vs bill rollover
![Interest]({img4})

{c4}

Source: U.S. Treasury, Daily Treasury Statement (FiscalData API), public domain.
"""
    path = outdir / "analysis.md"
    path.write_text(md, encoding="utf-8")
    return path


# ── CLI ───────────────────────────────────────────────────────────────────────
def main() -> None:
    ap = argparse.ArgumentParser(description="DTS -> validated weekly fiscal series, charts + note.")
    ap.add_argument("--start", default="2019-01-01")
    ap.add_argument("--end", default="2026-11-30")
    ap.add_argument("--category", default="outlays_total",
                    help="one of: " + ", ".join(c["id"] for c in CATEGORIES))
    ap.add_argument("--window", type=int, default=4, help="trailing-sum weeks (use 13 for interest)")
    ap.add_argument("--report", action="store_true",
                    help="write the report (4 charts, one caption each); pulls full history")
    ap.add_argument("--outdir", default="out")
    args = ap.parse_args()
    outdir = Path(args.outdir); outdir.mkdir(parents=True, exist_ok=True)

    # The report pulls the full DTS history so the category-collapse funnel sees every
    # line-item name Treasury has ever used (the parsing-junk variants are a pre-2018 artifact).
    start = "2005-10-03" if args.report else args.start
    print(f"Fetching DTS {start} .. {args.end} ...")
    raw = fetch_dts(start, args.end)
    print(f"  {len(raw):,} line items")

    # Validate ingestion before trusting it, and refuse to emit analysis if it does not
    # reconcile. Scoped to the current DTS format (see RECON_START); earlier data is context.
    recon_df = raw[raw["record_date"] >= pd.Timestamp(RECON_START)]
    if recon_df.empty:
        s = {"days_x_sides": 0, "failures": 0, "max_abs_diff": float("nan"),
             "mean_abs_diff": float("nan"), "passed": True}
        print(f"Reconciliation: n/a (window is entirely before the {RECON_START} format revision)")
    else:
        s = summarise(reconcile(recon_df))
        print(f"Reconciliation (since {RECON_START}): {'PASS' if s['passed'] else 'FAIL'}  "
              f"({s['days_x_sides']} day-sides, {s['failures']} failures, "
              f"max drift ${s['max_abs_diff']:.0f}M, mean ${s['mean_abs_diff']:.1f}M)")
        if not s["passed"]:
            raise SystemExit("Ingestion did not reconcile; refusing to publish analysis.")

    weekly = build_weekly(raw)
    if int(weekly["partial"].iloc[-1]) == 1:        # drop trailing partial week
        weekly = weekly.iloc[:-1]
    weekly.to_csv(outdir / "weekly.csv")
    print(f"Weekly table: {len(weekly)} weeks, {weekly.index[0].date()} -> {weekly.index[-1].date()}")

    if args.report:
        print("Fetching T-bill issuance (Table III-B) for the interest split ...")
        bills = fetch_bill_issuance(start, args.end)
        path = generate_report(raw, weekly, bills, s, outdir)
        print(f"Report -> {path}  (+ 4 charts)")
    else:
        if args.category not in weekly.columns:
            raise SystemExit(f"Unknown category '{args.category}'.")
        _chart(weekly, args.category, args.window, outdir)


def _chart(weekly, category: str, window: int, outdir: Path) -> None:
    """Single-category YoY chart. The --report mode produces the full set."""
    _style()
    fig, ax = plt.subplots(figsize=(10, 5))
    _yoy_chart(ax, yoy_growth(weekly[category], window=window), "#1f4e79")
    ax.set_title(f"{category}, year-over-year growth")
    ax.set_ylabel("YoY growth")
    ax.text(0.0, -0.16, f"Daily Treasury Statement, weekly, YoY of trailing {window}-wk sum",
            transform=ax.transAxes, fontsize=9, color=MUTED)
    path = outdir / f"{category}_yoy.png"
    fig.savefig(path, bbox_inches="tight"); plt.close(fig)
    print(f"Chart -> {path}")


if __name__ == "__main__":
    main()
