"""
make_fiscal_charts.py: four standalone figures from the Daily Treasury Statement.

  1  fiscal_impulse_monthly.png   monthly outlays (+) less receipts (-), stacked to the net
  2  flows_sankey.png             receipts and borrowing in, spending out
  3  revenue_breakdown.png        receipts by source, last 12 months
  4  spending_breakdown.png       outlays by program, last 12 months

Built from the local category_data/ pull, no network. Output folder: charts/output/fiscal_charts/
"""
import glob
import os

import numpy as np
import pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.dates as mdates
import plotly.graph_objects as go

import os as _os, sys as _sys
_sys.path.insert(0, _os.path.join(_os.path.dirname(_os.path.abspath(__file__)), "..", "pipeline"))
import paths as P
import chartstyle  # noqa: F401  (time-series charts run edge to edge)
from category_map import CHANGE_IN_BALANCE_PREFIX, filter_excluded, load_map

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(P.CHART_OUT, "fiscal_charts")
os.makedirs(OUT, exist_ok=True)

plt.rcParams.update({"font.size": 11, "font.family": "DejaVu Sans", "figure.dpi": 150,
                     "axes.titlesize": 14, "axes.titleweight": "bold",
                     "axes.edgecolor": "#aaaaaa", "axes.linewidth": 0.8})
INK, MUTED, GRID = "#1b1b1b", "#8a8a8a", "#e6e6e6"


# ── Load + map ─────────────────────────────────────────────────────────────────
def load():
    df = pd.concat(
        [pd.read_csv(f, usecols=["record_date", "transaction_catg", "transaction_type",
                                 "transaction_today_amt"])
         for f in sorted(glob.glob(os.path.join(P.RAW, "*_categories.csv")))],
        ignore_index=True)
    df = filter_excluded(df)
    df["record_date"] = pd.to_datetime(df["record_date"])
    df = df.rename(columns={"transaction_type": "side", "transaction_today_amt": "amt"})
    _, cmap = load_map()
    canon = df["transaction_catg"].map(lambda n: cmap.get(n, n))
    df["canonical"] = canon.where(~canon.str.startswith(CHANGE_IN_BALANCE_PREFIX),
                                  CHANGE_IN_BALANCE_PREFIX)
    return df


def _select(df, lines, side):
    d = df[df["side"] == side]
    if lines == ["__TOTAL__"]:
        return d
    names = set(lines)
    return d[d["canonical"].isin(names) | d["transaction_catg"].isin(names)]


def monthly(df, lines, side):
    """Monthly sum in $B."""
    return _select(df, lines, side).groupby(pd.Grouper(key="record_date", freq="MS"))["amt"].sum() / 1e3


def window(df, lines, side, start):
    """Total over [start, end] in $B."""
    d = _select(df, lines, side)
    return d.loc[d["record_date"] >= start, "amt"].sum() / 1e3


# category line definitions (from analysis_categories.json)
SS = ["SSA - Benefits Payments"]
MEDICARE = ["Medicare"]
MEDICAID = ["HHS - Grants to States for Medicaid"]
HEALTH = MEDICARE + MEDICAID
DEFENSE = ["Dept of Defense (DoD) - misc", "DoD - Military Active Duty Pay",
           "DoD - Military Retirement", "DoD - Health"]
VETERANS = ["Dept of Veterans Affairs (VA)", "VA - Benefits"]
INTEREST = ["Interest on Treasury Securities"]
UNEMP = ["DOL - Unemployment Benefits", "Unemployment Assist - FEMA Lost Wage Pmt"]
SNAP = ["USDA - Supp Nutrition Assist Prog (SNAP)"]
SSI = ["SSA - Supplemental Security Income"]
SALARIES = ["Federal Salaries (EFT)"]
REFUNDS = ["Taxes - Individual Tax Refunds (EFT)", "Taxes - Business Tax Refunds (EFT)"]
INCOME_SUPPORT = UNEMP + SNAP + SSI
TAX_WH = ["Taxes - Withheld Individual/FICA"]
TAX_NONWH = ["Taxes - Non Withheld Ind/SECA Electronic", "Taxes - Non Withheld Ind/SECA Other"]
TAX_CORP = ["Taxes - Corporate Income"]
TARIFFS = ["DHS - Customs Duties, Taxes, and Fees"]


# ── 1. Monthly fiscal impulse ──────────────────────────────────────────────────
def chart_impulse(df, start="2005-10-01"):
    idx = pd.date_range(start, df["record_date"].max(), freq="MS")

    def m(lines, side):
        return monthly(df, lines, side).reindex(idx).fillna(0.0)

    outlays_total = m(["__TOTAL__"], "Withdrawals")
    receipts_total = m(["__TOTAL__"], "Deposits")
    parts = [
        ("Social Security", m(SS, "Withdrawals"), "#1f4e79"),
        ("Health (Medicare + Medicaid)", m(HEALTH, "Withdrawals"), "#2e7d32"),
        ("Defense", m(DEFENSE, "Withdrawals"), "#7b5ea7"),
        ("Veterans", m(VETERANS, "Withdrawals"), "#5a9bd4"),
        ("Interest", m(INTEREST, "Withdrawals"), "#c0392b"),
        ("Income support (UI, SNAP, SSI)", m(INCOME_SUPPORT, "Withdrawals"), "#e08a1e"),
    ]
    named = sum(s for _, s, _ in parts)
    parts.append(("Other outlays", outlays_total - named, "#b0b7bf"))
    net = outlays_total - receipts_total

    # drop a trailing partial month
    full = df["record_date"].max().is_month_end or df["record_date"].max().day >= 25
    if not full and len(idx):
        keep = idx[:-1]
        parts = [(n, s.reindex(keep), c) for n, s, c in parts]
        receipts_total, net, idx = receipts_total.reindex(keep), net.reindex(keep), keep

    fig, ax = plt.subplots(figsize=(16, 6.8))
    w = 25
    bottom = np.zeros(len(idx))
    for name, s, c in parts:
        ax.bar(idx, s.values, width=w, bottom=bottom, color=c, label=name, linewidth=0)
        bottom += s.values
    ax.bar(idx, -receipts_total.values, width=w, color="#111111", alpha=0.80, label="Receipts (offsetting inflow)")
    ax.plot(idx, net.values, color="black", lw=1.2, label="Net fiscal impulse (outlays − receipts)")
    ax.axhline(0, color=INK, lw=1.0)
    ax.margins(x=0.005)
    ax.xaxis.set_major_locator(mdates.YearLocator(2 if len(idx) > 120 else 1))
    ax.xaxis.set_major_formatter(mdates.DateFormatter("%Y"))
    ax.set_ylabel("$ billion per month")
    ax.set_title("Federal net fiscal impulse: monthly outlays (+) less receipts (−)")
    for sp in ("top", "right"):
        ax.spines[sp].set_visible(False)
    ax.grid(axis="y", color=GRID, lw=0.8); ax.set_axisbelow(True)
    ax.legend(loc="upper left", ncol=2, frameon=False, fontsize=9)
    ax.text(0.0, -0.09, "U.S. Daily Treasury Statement, monthly. Bars sum to the net line.",
            transform=ax.transAxes, fontsize=9, color=MUTED)
    p = os.path.join(OUT, "1_fiscal_impulse_monthly.png")
    fig.savefig(p, bbox_inches="tight"); plt.close(fig)
    return p


# ── 2. Sankey ──────────────────────────────────────────────────────────────────
def chart_sankey(df, months=12):
    start = df["record_date"].max() - pd.Timedelta(days=365)

    def w(lines, side):
        return window(df, lines, side, start)

    receipts = w(["__TOTAL__"], "Deposits")
    outlays = w(["__TOTAL__"], "Withdrawals")
    wh, nonwh, corp, tar = w(TAX_WH, "Deposits"), w(TAX_NONWH, "Deposits"), w(TAX_CORP, "Deposits"), w(TARIFFS, "Deposits")
    other_rec = receipts - (wh + nonwh + corp + tar)
    borrowing = max(outlays - receipts, 0.0)

    ss, health, defense = w(SS, "Withdrawals"), w(HEALTH, "Withdrawals"), w(DEFENSE, "Withdrawals")
    vets, interest, income = w(VETERANS, "Withdrawals"), w(INTEREST, "Withdrawals"), w(INCOME_SUPPORT, "Withdrawals")
    other_out = outlays - (ss + health + defense + vets + interest + income)

    sources = [("Individual & payroll taxes", wh + nonwh, "#1f4e79"),
               ("Corporate income tax", corp, "#5a9bd4"),
               ("Customs duties (tariffs)", tar, "#c55a11"),
               ("Other receipts", other_rec, "#9aa7b4"),
               ("Net borrowing", borrowing, "#c0392b")]
    uses = [("Social Security", ss, "#1f4e79"),
            ("Health (Medicare + Medicaid)", health, "#2e7d32"),
            ("Defense", defense, "#7b5ea7"),
            ("Veterans", vets, "#5a9bd4"),
            ("Interest on the debt", interest, "#c0392b"),
            ("Income support", income, "#e08a1e"),
            ("Other outlays", other_out, "#b0b7bf")]

    labels = [f"{n}  ${v/1e3:,.2f}T" for n, v, _ in sources] + ["Federal cash"] + [f"{n}  ${v/1e3:,.2f}T" for n, v, _ in uses]
    node_colors = [c for _, _, c in sources] + ["#444444"] + [c for _, _, c in uses]
    hub = len(sources)
    s_idx, t_idx, vals, link_c = [], [], [], []
    for i, (_, v, c) in enumerate(sources):
        s_idx.append(i); t_idx.append(hub); vals.append(v); link_c.append(_rgba(c, 0.45))
    for j, (_, v, c) in enumerate(uses):
        s_idx.append(hub); t_idx.append(hub + 1 + j); vals.append(v); link_c.append(_rgba(c, 0.45))

    fig = go.Figure(go.Sankey(
        arrangement="snap",
        node=dict(label=labels, color=node_colors, pad=16, thickness=18,
                  line=dict(color="white", width=0.5)),
        link=dict(source=s_idx, target=t_idx, value=vals, color=link_c)))
    fig.update_layout(
        title=dict(text=f"Federal cash flows, {start:%b %Y} to {df['record_date'].max():%b %Y}",
                   font=dict(size=30, color=INK, family="DejaVu Sans, Arial, Helvetica, sans-serif")),
        font=dict(size=24, color=INK, family="DejaVu Sans, Arial, Helvetica, sans-serif"),
        paper_bgcolor="white", margin=dict(l=10, r=10, t=60, b=20))
    p = os.path.join(OUT, "2_flows_sankey.png")
    fig.write_image(p, width=1500, height=850, scale=2)
    return p


def _rgba(hex_color, a):
    h = hex_color.lstrip("#")
    r, g, b = int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)
    return f"rgba({r},{g},{b},{a})"


# ── 3 + 4. Composition bars ────────────────────────────────────────────────────
def _hbar(items, title, outfile, unit_total):
    items = sorted(items, key=lambda kv: kv[1])
    labels = [k for k, _ in items]
    vals = [v for _, v in items]
    colors = ["#9aa7b4" if lbl.startswith("Other") else "#1f4e79" for lbl in labels]
    fig, ax = plt.subplots(figsize=(10.5, 0.52 * len(items) + 1.6))
    ax.barh(labels, vals, color=colors, edgecolor="white")
    for y, v in enumerate(vals):
        ax.text(v + max(vals) * 0.01, y, f"${v/1e3:,.2f}T  ({v/unit_total*100:.0f}%)",
                va="center", fontsize=9.5, color=INK)
    ax.set_xlim(0, max(vals) * 1.22)
    ax.set_xlabel("$ billion, last 12 months")
    for sp in ("top", "right"):
        ax.spines[sp].set_visible(False)
    ax.grid(axis="x", color=GRID, lw=0.8); ax.set_axisbelow(True)
    ax.set_title(title)
    p = os.path.join(OUT, outfile)
    fig.savefig(p, bbox_inches="tight"); plt.close(fig)
    return p


PRE = (pd.Timestamp("2024-01-20"), pd.Timestamp("2025-01-19"))   # 12 months before Jan 20, 2025


def _between(df, lines, side, a, b):
    d = _select(df, lines, side)
    return d.loc[(d["record_date"] >= a) & (d["record_date"] <= b), "amt"].sum() / 1e3


def _prepost(df, named, side, title, outfile):
    end = df["record_date"].max()
    post = (end - pd.Timedelta(days=364), end)
    rows = [(label, _between(df, lines, side, *PRE), _between(df, lines, side, *post))
            for label, lines in named]
    tot_pre = _between(df, ["__TOTAL__"], side, *PRE)
    tot_post = _between(df, ["__TOTAL__"], side, *post)
    rows.append(("Other", tot_pre - sum(r[1] for r in rows), tot_post - sum(r[2] for r in rows)))
    rows.sort(key=lambda r: r[2] - r[1])
    d = [b - a for _, a, b in rows]
    fig, ax = plt.subplots(figsize=(12, 0.55 * len(rows) + 2.0))
    ax.barh([r[0] for r in rows], d, color=["#2e7d32" if v >= 0 else "#c0392b" for v in d])
    span = max(abs(v) for v in d)
    for k, (lbl, a, b) in enumerate(rows):
        v = b - a
        txt = f"{v:+,.0f}B ({v/a*100:+.0f}%)   \\${a:,.0f}B to \\${b:,.0f}B"
        ax.text(v + (span * 0.015 if v >= 0 else -span * 0.015), k, txt, va="center",
                ha="left" if v >= 0 else "right", fontsize=9.5, color=INK)
    ax.axvline(0, color=INK, lw=1.0)
    ax.set_xlim(-span * 0.9, span * 1.9)
    ax.set_xlabel("change in $ billion, 12-month totals")
    for sp in ("top", "right"):
        ax.spines[sp].set_visible(False)
    ax.grid(axis="x", color=GRID, lw=0.8); ax.set_axisbelow(True)
    ax.set_title(title)
    ax.annotate( f"{PRE[0]:%b %Y} to {PRE[1]:%b %Y} (12 months before Jan 20, 2025) vs "
            f"{post[0]:%b %Y} to {post[1]:%b %Y}. Total: \\${tot_pre/1e3:,.2f}T to \\${tot_post/1e3:,.2f}T "
            f"({(tot_post/tot_pre-1)*100:+.0f}%). Nominal dollars.",
            xy=(0, 0), xycoords="axes fraction", xytext=(0, -52), textcoords="offset points",
            fontsize=9, color=MUTED)
    p = os.path.join(OUT, outfile)
    fig.savefig(p, bbox_inches="tight"); plt.close(fig)
    return p


def chart_revenue(df):
    named = [("Withheld income & payroll", TAX_WH), ("Non-withheld individual", TAX_NONWH),
             ("Corporate income", TAX_CORP), ("Customs duties (tariffs)", TARIFFS)]
    return _prepost(df, named, "Deposits", "Change in federal receipts since January 2025",
                    "3_revenue_breakdown.png")


def chart_spending(df):
    named = [("Social Security", SS), ("Medicare", MEDICARE), ("Medicaid", MEDICAID),
             ("Defense", DEFENSE), ("Veterans", VETERANS), ("Interest on the debt", INTEREST),
             ("Unemployment", UNEMP), ("SNAP", SNAP), ("Supplemental Security Income", SSI),
             ("Federal salaries", SALARIES), ("Tax refunds", REFUNDS)]
    return _prepost(df, named, "Withdrawals", "Change in federal outlays since January 2025",
                    "4_spending_breakdown.png")


def main():
    df = load()
    print("loaded", len(df), "rows,", df["record_date"].min().date(), "->", df["record_date"].max().date())
    for p in (chart_impulse(df), chart_sankey(df), chart_revenue(df), chart_spending(df)):
        print("wrote", p)


if __name__ == "__main__":
    main()
