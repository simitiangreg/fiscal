"""
make_project_pdf.py: a 3-page project description (the coding sample as a PDF).

Page 1  narrative + the pipeline as a schema.
Page 2  two time-series exhibits (outlays through COVID, tariffs through 2025).
Page 3  two time-series exhibits (interest, and receipts vs outlays over 20 years).

Reproducible from out/weekly.csv, which `fiscal_dts.py --report` writes, so this script
needs no network. Output: out/fiscal_dts_project.pdf
"""
import textwrap
from pathlib import Path

import pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.dates as mdates
from matplotlib.patches import FancyBboxPatch
from matplotlib.backends.backend_pdf import PdfPages

from fiscal_dts import yoy_growth, _yoy_chart, _fmt_yoy_axis, INK, MUTED, GRID

ACCENT, ORANGE, GREEN, RED = "#1f4e79", "#c55a11", "#2e7d32", "#c0392b"
WEEKLY = Path("out/weekly.csv")
OUT = Path("out/fiscal_dts_project.pdf")

plt.rcParams.update({
    "font.size": 10.5, "font.family": "DejaVu Sans",
    "axes.titlesize": 12, "axes.titleweight": "bold",
    "axes.edgecolor": "#aaaaaa", "axes.linewidth": 0.8,
})


def load() -> pd.DataFrame:
    return pd.read_csv(WEEKLY, parse_dates=["week_ending"]).set_index("week_ending")


# ── Page 1: narrative + schema ─────────────────────────────────────────────────
NARRATIVE = [
    ("The Daily Treasury Statement reports the federal government's cash in and out every "
     "business day. This pipeline turns it into a clean set of weekly economic series that go "
     "back twenty years. Treasury publishes the cash under hundreds of line items and renames, "
     "splits and merges them over time, so the first job is to map those names into stable "
     "categories and reconcile the result against Treasury's own published totals before "
     "trusting it."),
    ("I built the first version at the end of 2024, before agentic coding tools were available. "
     "I wrote the data pull, the category map and the reconciliation by hand. I rebuilt and "
     "extended it with agentic coding tools through 2025 and 2026, and that is where the "
     "validation harness, the seam checks and the automated report came from. The "
     "judgment about what counts as a category and how to stitch a renamed line is mine, and "
     "the tools made the plumbing faster."),
    ("The schema below is the flow from Treasury's API to the exhibits. The next two pages show "
     "the clean series, each as a year-over-year growth rate or a twenty-year level."),
]

STEPS = [
    ("Treasury FiscalData API", ACCENT,
     "deposits and withdrawals, plus debt issuance (Table III-B). Public domain, no key."),
    ("Fetch", ACCENT,
     "every daily line item, 2005 to present, paged from the API into a tidy frame."),
    ("Reconcile  (gate)", RED,
     "the sum of all line items must equal Treasury's published daily total. If it does not, "
     "the run stops instead of publishing an analysis that does not tie out."),
    ("Clean and collapse", ORANGE,
     "drop non-economic flows, fold the 304 \u201cclosing balance \\$X\u201d parsing variants into "
     "one line, and stitch renamed or split lines back together  (497 raw names → 199)."),
    ("Aggregate", ACCENT,
     "weekly sums in billions, then year-over-year growth on a trailing-window sum so lumpy, "
     "calendar-driven cash events compare on the same basis year to year."),
    ("Exhibits", GREEN,
     "tariffs, the spending mix, the interest split and receipts vs outlays, each a chart with "
     "a short caption computed from the data."),
]


def page1(pdf):
    fig = plt.figure(figsize=(8.5, 11))
    ax = fig.add_axes([0, 0, 1, 1]); ax.axis("off")
    ax.set_xlim(0, 1); ax.set_ylim(0, 1)

    ax.text(0.09, 0.965, "A Daily Treasury Statement pipeline", fontsize=21, fontweight="bold", color=INK)
    ax.text(0.09, 0.943, "Weekly federal cash flows from a public Treasury dataset · coding sample",
            fontsize=11.5, color=MUTED)
    ax.plot([0.09, 0.91], [0.930, 0.930], color="#cccccc", lw=1.0)

    y = 0.905
    for para in NARRATIVE:
        for line in textwrap.wrap(para, width=99):
            ax.text(0.09, y, line, fontsize=10.5, color="#222222", va="top")
            y -= 0.0185
        y -= 0.012

    ax.text(0.09, y - 0.004, "Pipeline", fontsize=13, fontweight="bold", color=INK, va="top")
    top = y - 0.035
    box_h, gap, x0, x1 = 0.072, 0.0165, 0.14, 0.86
    for i, (title, color, sub) in enumerate(STEPS):
        yt = top - i * (box_h + gap)
        ax.add_patch(FancyBboxPatch((x0, yt - box_h), x1 - x0, box_h,
                                    boxstyle="round,pad=0.004,rounding_size=0.012",
                                    linewidth=1.6, edgecolor=color, facecolor=color + "12"))
        ax.text(x0 + 0.022, yt - 0.020, title, fontsize=11.5, fontweight="bold", color=color, va="top")
        sub_wrapped = textwrap.wrap(sub, width=92)
        for j, line in enumerate(sub_wrapped):
            ax.text(x0 + 0.022, yt - 0.040 - j * 0.0155, line, fontsize=8.8, color="#333333", va="top")
        if i < len(STEPS) - 1:
            ax.annotate("", xy=(0.5, yt - box_h - gap + 0.003), xytext=(0.5, yt - box_h - 0.002),
                        arrowprops=dict(arrowstyle="-|>", color="#888888", lw=1.4))

    ax.text(0.09, 0.022, "Source: U.S. Treasury, Daily Treasury Statement (FiscalData API), public domain.",
            fontsize=8.5, color=MUTED)
    pdf.savefig(fig); plt.close(fig)


# ── Pages 2-3: time-series exhibits ────────────────────────────────────────────
def _caption(ax, text):
    for i, line in enumerate(textwrap.wrap(text, width=112)):
        ax.text(0.0, -0.28 - i * 0.052, line, transform=ax.transAxes,
                fontsize=9.3, color="#333333", va="top")


def page2(pdf, w):
    fig = plt.figure(figsize=(8.5, 11))
    fig.text(0.09, 0.955, "Exhibits · the spending and tax sides, in daily cash",
             fontsize=14, fontweight="bold", color=INK)

    ax1 = fig.add_axes([0.11, 0.60, 0.80, 0.30])
    out_yoy = yoy_growth(w["outlays_total"], window=4).loc["2007":]
    _yoy_chart(ax1, out_yoy, ACCENT, events=[("2020-03-27", "CARES Act")],
               peak_in=("2020-02", "2020-12"))
    ax1.xaxis.set_major_locator(mdates.YearLocator(2))   # 20-year axis: label every other year
    ax1.set_title("Total federal outlays, year-over-year growth")
    ax1.set_ylabel("YoY growth")
    pk = yoy_growth(w["outlays_total"], window=4).loc["2020-02":"2020-12"].max()
    _caption(ax1, f"Daily Treasury cash caught the 2020 stimulus surge weeks before it reached the "
                  f"monthly budget statement. Outlays ran about {pk:+.0f}% above the prior year at the "
                  f"peak, then fell below zero as the one-off programs rolled off the base.")

    ax2 = fig.add_axes([0.11, 0.13, 0.80, 0.30])
    tar_yoy = yoy_growth(w["tariffs"], window=4).loc["2023":]
    _yoy_chart(ax2, tar_yoy, ORANGE, events=[("2025-04-02", '"Liberation Day" tariffs')],
               peak_in=("2025-04", None))
    ax2.set_title("Customs duties (tariff receipts), year-over-year growth")
    ax2.set_ylabel("YoY growth")
    pre = w["tariffs"].loc["2024-01":"2024-12"].mean()
    now = w["tariffs"].iloc[-13:].mean()
    _caption(ax2, f"Customs receipts stepped up after the April 2025 tariffs. Weekly collections now "
                  f"average \\${now:.1f}B against \\${pre:.1f}B through 2024, about {now/pre:.1f}x. The series "
                  f"is stitched across three Treasury renames of the customs line; without that it looks "
                  f"flat until the current name appears in late 2025.")
    pdf.savefig(fig); plt.close(fig)


def page3(pdf, w):
    fig = plt.figure(figsize=(8.5, 11))
    fig.text(0.09, 0.955, "Exhibits · the debt side, and the twenty-year picture",
             fontsize=14, fontweight="bold", color=INK)

    ax1 = fig.add_axes([0.11, 0.60, 0.80, 0.30])
    coupon = yoy_growth(w["interest"], window=26).loc["2018":]
    _yoy_chart(ax1, coupon, GREEN, events=[("2022-03-16", "Fed hiking begins")],
               peak_in=("2023-01", "2025-06"))
    ax1.set_title("Interest on Treasury securities (coupon), year-over-year growth")
    ax1.set_ylabel("YoY growth")
    _caption(ax1, "The DTS interest line is coupon interest on notes and bonds. It accelerated as the "
                  "debt repriced to higher rates after the Fed began hiking in 2022. Bills carry no "
                  "coupon, so their cost shows up as rollover in the debt tables, not on this line.")

    ax2 = fig.add_axes([0.11, 0.13, 0.80, 0.30])
    rec = (w["receipts_total"].rolling(52).sum() / 1000.0).loc["2007":]   # trailing 12m, $T
    out = (w["outlays_total"].rolling(52).sum() / 1000.0).loc["2007":]
    ax2.plot(rec.index, rec, color=GREEN, lw=2.2, label="receipts")
    ax2.plot(out.index, out, color=RED, lw=2.2, label="outlays")
    ax2.fill_between(out.index, rec, out, where=(out >= rec), color=RED, alpha=0.10)
    ax2.set_title("Federal receipts and outlays, trailing 12-month total (\\$T)")
    ax2.set_ylabel("\\$ trillion")
    ax2.legend(loc="upper left", frameon=False, fontsize=9)
    for spine in ("top", "right"):
        ax2.spines[spine].set_visible(False)
    ax2.grid(color=GRID, lw=0.8); ax2.set_axisbelow(True)
    gap = (out.iloc[-1] - rec.iloc[-1])
    _caption(ax2, f"The shaded gap between outlays and receipts is what Treasury finances with new debt, "
                  f"about \\${gap:.1f}T over the last twelve months. It widened sharply in 2020 and has "
                  f"stayed wide. The size of that gap sets how much new debt Treasury issues.")
    pdf.savefig(fig); plt.close(fig)


def main():
    w = load()
    OUT.parent.mkdir(parents=True, exist_ok=True)
    with PdfPages(OUT) as pdf:
        page1(pdf)
        page2(pdf, w)
        page3(pdf, w)
    print(f"PDF -> {OUT}  ({len(w)} weeks, {w.index[0].date()} -> {w.index[-1].date()})")


if __name__ == "__main__":
    main()
