"""
make_charts.py: a set of charts on U.S. federal cash flows, written to sample_code/charts/.

Reuses the data layer in make_fiscal_charts.py (local category_data pull, no network for the
core charts). Net/gross issuance pulls DTS Table III-B from the public API if reachable; if
that call fails the script still writes every other chart.
"""
import os
import time

import numpy as np
import pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.dates as mdates
import requests

import make_fiscal_charts as base
import paths as P   # make_fiscal_charts already put pipeline/ on sys.path

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = P.SAMPLE_CHARTS
os.makedirs(OUT, exist_ok=True)
base.OUT = OUT                      # redirect the reused charts into this folder

INK, MUTED, GRID = base.INK, base.MUTED, base.GRID
BLUE, GREEN, ORANGE, RED, PURPLE, SKY, GREY = \
    "#1f4e79", "#2e7d32", "#c55a11", "#c0392b", "#7b5ea7", "#5a9bd4", "#b0b7bf"
PUBDEBT = ("https://api.fiscaldata.treasury.gov/services/api/fiscal_service/"
           "v1/accounting/dts/public_debt_transactions")


def _save(fig, name):
    for a in fig.axes:
        a.margins(x=0.005)
    p = os.path.join(OUT, name)
    fig.savefig(p, bbox_inches="tight"); plt.close(fig)
    print("wrote", os.path.relpath(p, HERE))
    return p


def _clean_axes(ax, pct=False):
    for sp in ("top", "right"):
        ax.spines[sp].set_visible(False)
    ax.grid(axis="y", color=GRID, lw=0.8); ax.set_axisbelow(True)
    if pct:
        ax.yaxis.set_major_formatter(plt.FuncFormatter(lambda v, _: f"{v:.0f}%"))


# ── Composition of outlays over 20 years (stacked shares) ──────────────────────
def chart_outlay_shares(df, start="2009-01-01"):
    idx = pd.date_range(start, df["record_date"].max(), freq="MS")

    def m(lines):
        return base.monthly(df, lines, "Withdrawals").reindex(idx).fillna(0.0).rolling(12).sum()

    total = base.monthly(df, ["__TOTAL__"], "Withdrawals").reindex(idx).fillna(0.0).rolling(12).sum()
    comp = [("Social Security", m(base.SS), BLUE),
            ("Health (Medicare + Medicaid)", m(base.HEALTH), GREEN),
            ("Defense", m(base.DEFENSE), PURPLE),
            ("Veterans", m(base.VETERANS), SKY),
            ("Interest", m(base.INTEREST), RED),
            ("Income support (UI, SNAP, SSI)", m(base.INCOME_SUPPORT), ORANGE)]
    named = sum(s for _, s, _ in comp)
    comp.append(("Other outlays", total - named, GREY))
    shares = [(n, (s / total * 100).loc[start:], c) for n, s, c in comp]
    x = shares[0][1].dropna().index

    fig, ax = plt.subplots(figsize=(12, 6))
    ax.stackplot(x, *[s.reindex(x).values for _, s, _ in shares],
                 labels=[n for n, _, _ in shares], colors=[c for _, _, c in shares], alpha=0.95)
    ax.set_xlim(x.min(), x.max()); ax.set_ylim(0, 100)
    ax.set_ylabel("share of federal outlays")
    ax.yaxis.set_major_formatter(plt.FuncFormatter(lambda v, _: f"{v:.0f}%"))
    ax.set_title("Composition of federal outlays, 12-month rolling share")
    ax.legend(loc="upper center", bbox_to_anchor=(0.5, -0.08), ncol=4, frameon=False, fontsize=9)
    return _save(fig, "05_outlay_composition_shares.png")


# ── Interest as a share of outlays ─────────────────────────────────────────────
def chart_interest_share(df, start="2008-01-01"):
    idx = pd.date_range(start, df["record_date"].max(), freq="MS")
    interest = base.monthly(df, base.INTEREST, "Withdrawals").reindex(idx).fillna(0.0).rolling(12).sum()
    total = base.monthly(df, ["__TOTAL__"], "Withdrawals").reindex(idx).fillna(0.0).rolling(12).sum()
    share = (interest / total * 100).dropna()
    fig, ax = plt.subplots(figsize=(11, 5))
    ax.plot(share.index, share.values, color=RED, lw=2.6)
    ax.fill_between(share.index, 0, share.values, color=RED, alpha=0.08)
    ax.axvline(pd.Timestamp("2022-03-16"), color=MUTED, lw=1.1, ls="--")
    ax.annotate("Fed hiking begins", xy=(pd.Timestamp("2022-03-16"), ax.get_ylim()[1]),
                xytext=(6, -12), textcoords="offset points", fontsize=9, color=MUTED, va="top")
    _clean_axes(ax, pct=True)
    ax.set_ylabel("cash interest / total outlays")
    ax.set_title("Interest on Treasury securities as a share of federal outlays")
    ax.text(0.0, -0.12, "DTS cash coupon interest, 12-month rolling. Excludes the discount cost of bills.",
            transform=ax.transAxes, fontsize=9, color=MUTED)
    return _save(fig, "06_interest_share_of_outlays.png")


# ── Interest paid in cash vs bill rollover ───────────────────────────────────
def chart_interest_vs_rollover(df, pd3, start="2015-01-01"):
    cash = base.monthly(df, base.INTEREST, "Withdrawals").loc[start:]
    b = pd3[(pd3["security_type"] == "Bills") & (pd3["transaction_type"] == "Redemptions")]
    roll = b.groupby(pd.Grouper(key="record_date", freq="MS"))["amt"].sum().loc[start:]
    if df["record_date"].max().day < 25:
        cash, roll = cash.iloc[:-1], roll.iloc[:-1]
    fig, (a1, a2) = plt.subplots(2, 1, figsize=(12, 7.5), sharex=True)
    a1.bar(cash.index, cash.values, width=22, color=RED)
    a1.set_ylabel("$ billion per month"); _clean_axes(a1)
    a1.set_title("Interest paid in cash on notes and bonds", loc="left", fontsize=12)
    a2.bar(roll.index, roll.values / 1000, width=22, color=ORANGE)
    a2.set_ylabel("$ trillion per month"); _clean_axes(a2)
    a2.set_title("Treasury bills maturing and rolled over", loc="left", fontsize=12)
    fig.suptitle("Interest on the debt: cash coupons vs bill rollover", fontweight="bold", fontsize=14)
    a2.annotate("Bills pay no coupon. Their interest is the discount, paid when they mature and are "
                "refinanced, so it sits inside this rollover and not in the cash interest line above.",
                xy=(0, 0), xycoords="axes fraction", xytext=(0, -38), textcoords="offset points",
                fontsize=9, color=MUTED)
    fig.tight_layout()
    return _save(fig, "07_interest_cash_vs_bill_rollover.png")


# ── Bills outstanding and the bill rate ────────────────────────────────────────
def chart_bills_and_rate(start="2005-10-01"):
    b = pd.read_csv(P.derived("interest_bills_est_monthly.csv"), parse_dates=["period_end"])
    b = b[b["period_end"] >= start].set_index("period_end")
    fig, ax = plt.subplots(figsize=(11, 5.2))
    ax.plot(b.index, b["bills_outstanding_B"] / 1000.0, color=BLUE, lw=2.4, label="bills outstanding (left)")
    ax.set_ylabel("$ trillion", color=BLUE); ax.tick_params(axis="y", colors=BLUE)
    for sp in ("top",):
        ax.spines[sp].set_visible(False)
    ax.grid(axis="y", color=GRID, lw=0.8); ax.set_axisbelow(True)
    ax2 = ax.twinx()
    ax2.plot(b.index, b["bill_rate_pct"], color=RED, lw=1.8, label="average bill rate (right)")
    ax2.set_ylabel("average bill rate", color=RED); ax2.tick_params(axis="y", colors=RED)
    ax2.yaxis.set_major_formatter(plt.FuncFormatter(lambda v, _: f"{v:.0f}%"))
    ax2.spines["top"].set_visible(False)
    ax.set_title("Treasury bills outstanding and the average bill rate")
    lines = ax.get_lines() + ax2.get_lines()
    ax.legend(lines, [l.get_label() for l in lines], loc="upper left", frameon=False, fontsize=9)
    return _save(fig, "08_bills_outstanding_and_rate.png")


# ── Tariff receipts, monthly level ─────────────────────────────────────────────
def chart_tariff_level(df, start="2015-01-01"):
    s = base.monthly(df, base.TARIFFS, "Deposits").loc[start:]
    full = df["record_date"].max().day >= 25
    if not full:
        s = s.iloc[:-1]
    fig, ax = plt.subplots(figsize=(11, 5))
    ax.bar(s.index, s.values, width=22, color=ORANGE, edgecolor="white", linewidth=0.2)
    ax.axvline(pd.Timestamp("2025-04-02"), color=MUTED, lw=1.2, ls="--")
    ax.annotate('April 2025 tariffs', xy=(pd.Timestamp("2025-04-02"), ax.get_ylim()[1]),
                xytext=(6, -12), textcoords="offset points", fontsize=9, color=MUTED, va="top")
    _clean_axes(ax)
    ax.set_ylabel("$ billion per month")
    ax.set_title("Customs duty (tariff) receipts, monthly")
    return _save(fig, "09_tariff_receipts_level.png")


# ── COVID unemployment surge ───────────────────────────────────────────────────
def chart_covid_ui(df, start="2005-10-01"):
    s = base.monthly(df, base.UNEMP, "Withdrawals").loc[start:]
    fig, ax = plt.subplots(figsize=(11, 5))
    ax.bar(s.index, s.values, width=22, color=BLUE, edgecolor="white", linewidth=0.2)
    ax.axvline(pd.Timestamp("2020-03-27"), color=MUTED, lw=1.2, ls="--")
    ax.annotate("CARES Act", xy=(pd.Timestamp("2020-03-27"), ax.get_ylim()[1]),
                xytext=(6, -12), textcoords="offset points", fontsize=9, color=MUTED, va="top")
    _clean_axes(ax)
    ax.set_ylabel("$ billion per month")
    ax.set_title("Unemployment insurance benefits paid, monthly")
    return _save(fig, "10_covid_unemployment.png")


# ── Seasonality of the net impulse ─────────────────────────────────────────────
def chart_seasonality(df, years=(2019, 2025)):
    out = base.monthly(df, ["__TOTAL__"], "Withdrawals")
    rec = base.monthly(df, ["__TOTAL__"], "Deposits")
    net = (out - rec)
    net = net[(net.index.year >= years[0]) & (net.index.year <= years[1])]
    by_month = net.groupby(net.index.month).mean()
    labels = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]
    colors = [GREEN if v < 0 else BLUE for v in by_month.values]
    fig, ax = plt.subplots(figsize=(11, 5))
    ax.bar(range(1, 13), by_month.reindex(range(1, 13)).values, color=colors, edgecolor="white")
    ax.axhline(0, color=INK, lw=1.0)
    ax.set_xticks(range(1, 13)); ax.set_xticklabels(labels)
    _clean_axes(ax)
    ax.set_ylabel("$ billion per month (deficit +)")
    ax.set_title(f"Average monthly net impulse by calendar month, {years[0]}-{years[1]}")
    ax.text(0.0, -0.12, "April runs a surplus as individual income taxes come in. Green bars are surplus months.",
            transform=ax.transAxes, fontsize=9, color=MUTED)
    return _save(fig, "11_seasonality_net_impulse.png")


# ── Net vs gross issuance (needs Table III-B) ──────────────────────────────────
def fetch_pubdebt(start, end):
    http = requests.Session()
    rows, page = [], 1
    while True:
        r = http.get(PUBDEBT, timeout=60, params={
            "fields": "record_date,transaction_type,security_type,transaction_today_amt",
            "filter": f"record_date:gte:{start},record_date:lte:{end},security_market:eq:Marketable",
            "sort": "record_date", "page[size]": 10_000, "page[number]": page})
        r.raise_for_status()
        pl = r.json()
        rows.extend(pl["data"])
        if len(rows) >= pl["meta"]["total-count"] or not pl["data"]:
            break
        page += 1; time.sleep(0.2)
    d = pd.DataFrame(rows)
    d["record_date"] = pd.to_datetime(d["record_date"])
    d["amt"] = pd.to_numeric(d["transaction_today_amt"], errors="coerce") / 1000.0  # $B
    return d


def chart_gross_vs_net_bills(pd3, start="2018-01-01"):
    b = pd3[pd3["security_type"] == "Bills"]
    iss = b[b["transaction_type"] == "Issues"].groupby(pd.Grouper(key="record_date", freq="MS"))["amt"].sum()
    red = b[b["transaction_type"] == "Redemptions"].groupby(pd.Grouper(key="record_date", freq="MS"))["amt"].sum()
    iss, red = iss.loc[start:], red.reindex(iss.loc[start:].index).fillna(0.0)
    net = iss - red
    fig, (a1, a2) = plt.subplots(2, 1, figsize=(11, 7.2), sharex=True, height_ratios=[2, 1])
    a1.plot(iss.index, iss.values, color=BLUE, lw=1.8, label="gross issues")
    a1.plot(red.index, red.values, color=GREY, lw=1.6, label="redemptions")
    a1.legend(loc="upper left", frameon=False, fontsize=9)
    a1.set_ylabel("$ billion per month"); _clean_axes(a1)
    a1.set_title("Treasury bills: gross issuance is almost all rollover")
    a2.bar(net.index, net.values, width=22, color=[GREEN if v >= 0 else RED for v in net.values],
           edgecolor="white", linewidth=0.2)
    a2.axhline(0, color=INK, lw=1.0); _clean_axes(a2)
    a2.set_ylabel("$B per month")
    a2.text(0.0, -0.22, "Net = issues minus redemptions = the actual new bill borrowing (change in bills "
                        "outstanding).", transform=a2.transAxes, fontsize=9, color=MUTED)
    return _save(fig, "12_bills_gross_vs_net.png")


def chart_net_issuance_by_type(pd3, start="2006-10-01"):
    order = ["Bills", "Notes", "Bonds", "Inflation-Protected Securities", "Floating Rate Notes"]
    colors = {"Bills": ORANGE, "Notes": BLUE, "Bonds": PURPLE,
              "Inflation-Protected Securities": GREEN, "Floating Rate Notes": SKY}
    net_by = {}
    for st in order:
        d = pd3[pd3["security_type"] == st]
        iss = d[d["transaction_type"] == "Issues"].groupby(pd.Grouper(key="record_date", freq="MS"))["amt"].sum()
        red = d[d["transaction_type"] == "Redemptions"].groupby(pd.Grouper(key="record_date", freq="MS"))["amt"].sum()
        full = iss.index.union(red.index)
        net_by[st] = (iss.reindex(full).fillna(0) - red.reindex(full).fillna(0)).rolling(12).sum()
    idx = pd.date_range(start, max(s.index.max() for s in net_by.values()), freq="MS")
    fig, ax = plt.subplots(figsize=(11.5, 6))
    bottom_pos = np.zeros(len(idx)); bottom_neg = np.zeros(len(idx))
    for st in order:
        v = net_by[st].reindex(idx).fillna(0.0).values
        base_arr = np.where(v >= 0, bottom_pos, bottom_neg)
        ax.bar(idx, v, width=22, bottom=base_arr, color=colors[st], label=st, edgecolor="white", linewidth=0.2)
        bottom_pos += np.where(v >= 0, v, 0); bottom_neg += np.where(v < 0, v, 0)
    net_total = sum(net_by[st].reindex(idx).fillna(0.0) for st in order)
    ax.plot(idx, net_total.values, color="black", lw=1.6, label="net total")
    ax.axhline(0, color=INK, lw=1.0); _clean_axes(ax)
    ax.set_ylabel("$ billion, 12-month net issuance")
    ax.set_title("Net marketable issuance by security type (new borrowing, not rollover)")
    ax.legend(loc="upper left", frameon=False, fontsize=9, ncol=2)
    return _save(fig, "13_net_issuance_by_type.png")


SETS = {
    # folder: (start for levels, start for 12-month rolling series, seasonality years)
    "full_sample_2005_2026": ("2005-10-01", "2006-10-01", (2006, 2025)),
    "since_2018": ("2018-01-01", "2018-01-01", (2018, 2025)),
}


def main():
    global OUT
    import shutil
    df = base.load()
    root = P.SAMPLE_CHARTS
    for f in os.listdir(root):
        fp = os.path.join(root, f)
        shutil.rmtree(fp) if os.path.isdir(fp) else os.remove(fp)
    pd3 = None
    try:
        pd3 = fetch_pubdebt("2005-01-01", df["record_date"].max().strftime("%Y-%m-%d"))
    except Exception as e:
        print("issuance pull failed:", repr(e)[:160])
    for folder, (lvl, roll, yrs) in SETS.items():
        OUT = base.OUT = os.path.join(root, folder)
        os.makedirs(OUT, exist_ok=True)
        base.chart_impulse(df, start=lvl)
        chart_outlay_shares(df, start=roll)
        chart_interest_share(df, start=roll)
        chart_bills_and_rate(start=lvl)
        chart_tariff_level(df, start=lvl)
        chart_covid_ui(df, start=lvl)
        chart_seasonality(df, years=yrs)
        if pd3 is not None:
            chart_interest_vs_rollover(df, pd3, start=lvl)
            chart_gross_vs_net_bills(pd3, start=lvl)
            chart_net_issuance_by_type(pd3, start=roll)
        if folder == "since_2018":       # 12-month snapshots and before/after comparisons
            base.chart_sankey(df); base.chart_revenue(df); base.chart_spending(df)
            chart_policy_grid(df)
    for folder in SETS:
        print(folder, sorted(os.listdir(os.path.join(root, folder))))


if __name__ == "__main__":
    main()


# ── Policy lines: before vs after 2024 ─────────────────────────────────────────
POLICY = [
    ("Tariffs", base.TARIFFS, "Deposits"),
    ("Interest on the debt", base.INTEREST, "Withdrawals"),
    ("Individual tax refunds", ["Taxes - Individual Tax Refunds (EFT)"], "Withdrawals"),
    ("Dept of Education", ["Dept of Education (ED)"], "Withdrawals"),
    ("SNAP", base.SNAP, "Withdrawals"),
    ("Medicaid", base.MEDICAID, "Withdrawals"),
    ("ACA marketplace", ["HHS - Marketplace Payments"], "Withdrawals"),
    ("Federal salaries", base.SALARIES, "Withdrawals"),
]


def chart_policy_grid(df, start="2018-01-01"):
    inaug = pd.Timestamp("2025-01-20")
    fig, axes = plt.subplots(2, 4, figsize=(18, 8.5), sharex=True)
    for ax, (label, lines, side) in zip(axes.flat, POLICY):
        m = base.monthly(df, lines, side)
        if df["record_date"].max().day < 25:
            m = m.iloc[:-1]
        r = m.rolling(12).sum().loc[start:]
        base24 = m.loc["2024-01":"2024-12"].sum()
        chg = (r.iloc[-1] / base24 - 1) * 100
        ax.plot(r.index, r.values, color=BLUE, lw=2.6)
        ax.axvspan(inaug, r.index.max(), color=ORANGE, alpha=0.10, lw=0)
        ax.set_title(label, fontsize=14, loc="left", fontweight="bold")
        ax.text(0.02, 0.06, f"{chg:+.0f}% vs 2024", transform=ax.transAxes, fontsize=13,
                color=GREEN if chg >= 0 else RED, fontweight="bold")
        ax.set_ylim(bottom=0)
        _clean_axes(ax)
        ax.tick_params(labelsize=11)
        ax.xaxis.set_major_locator(mdates.YearLocator(2))
        ax.xaxis.set_major_formatter(mdates.DateFormatter("%Y"))
    fig.suptitle("Before and after January 2025: 12-month totals, \\$ billion  (shaded = since Jan 20, 2025)",
                 fontsize=16, fontweight="bold")
    fig.tight_layout()
    return _save(fig, "14_policy_lines_vs_2024.png")


# ── Fiscal impulse, 12-month trailing sums ────────────────────────────────────
def chart_impulse_12m(df, start="2006-10-01"):
    idx = pd.date_range("2005-10-01", df["record_date"].max(), freq="MS")
    if df["record_date"].max().day < 25:
        idx = idx[:-1]

    def m(lines, side):
        return base.monthly(df, lines, side).reindex(idx).fillna(0.0).rolling(12).sum().loc[start:] / 1e3

    out = m(["__TOTAL__"], "Withdrawals"); rec = m(["__TOTAL__"], "Deposits")
    parts = [("Social Security", m(base.SS, "Withdrawals"), BLUE),
             ("Health (Medicare + Medicaid)", m(base.HEALTH, "Withdrawals"), GREEN),
             ("Interest", m(base.INTEREST, "Withdrawals"), RED),
             ("Income support (UI, SNAP, SSI)", m(base.INCOME_SUPPORT, "Withdrawals"), ORANGE)]
    parts.append(("Everything else", out - sum(p[1] for p in parts), GREY))
    x = out.index
    fig, ax = plt.subplots(figsize=(14, 7))
    ax.stackplot(x, *[p[1].values for p in parts], labels=[p[0] for p in parts],
                 colors=[p[2] for p in parts], alpha=0.95)
    ax.fill_between(x, 0, -rec.values, color="#444444", alpha=0.85, label="Receipts")
    ax.plot(x, (out - rec).values, color="black", lw=2.6, label="Deficit (outlays minus receipts)")
    ax.axhline(0, color=INK, lw=1)
    _clean_axes(ax)
    ax.set_ylabel("$ trillion, 12-month total")
    ax.xaxis.set_major_locator(mdates.YearLocator(2)); ax.xaxis.set_major_formatter(mdates.DateFormatter("%Y"))
    ax.set_title("Federal outlays, receipts and the deficit, 12-month totals", fontweight="bold", fontsize=15)
    ax.legend(loc="upper left", frameon=False, fontsize=10, ncol=2)
    return _save(fig, "impulse_12m.png")
