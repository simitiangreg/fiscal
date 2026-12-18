"""
make_docx.py: the project description as a Word document with the charts pasted in.

Builds the schema and the four chart images from out/weekly.csv, then assembles
out/fiscal_dts_project.docx. Run after `fiscal_dts.py --report` has written weekly.csv.
"""
import textwrap
from pathlib import Path

import pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.dates as mdates
from matplotlib.patches import FancyBboxPatch

from docx import Document
from docx.shared import Inches, Pt, RGBColor
from docx.enum.text import WD_ALIGN_PARAGRAPH

from fiscal_dts import yoy_growth, _yoy_chart, GRID
from make_project_pdf import NARRATIVE, STEPS, ACCENT, ORANGE, GREEN, RED

A = Path("out/docx_assets"); A.mkdir(parents=True, exist_ok=True)
DOCX = Path("out/fiscal_dts_project.docx")
GREY = RGBColor(0x8a, 0x8a, 0x8a)
DARK = RGBColor(0x1b, 0x1b, 0x1b)
BODY = RGBColor(0x33, 0x33, 0x33)


def _save(fig, name):
    p = A / name
    fig.savefig(p, dpi=150, bbox_inches="tight"); plt.close(fig)
    return str(p)


# ── Images ─────────────────────────────────────────────────────────────────────
def img_schema():
    fig, ax = plt.subplots(figsize=(8.0, 5.8))
    ax.set_xlim(0, 1); ax.set_ylim(0, 1); ax.axis("off")
    n, box_h, gap, top = len(STEPS), 0.12, 0.028, 0.97
    for i, (title, color, sub) in enumerate(STEPS):
        yt = top - i * (box_h + gap)
        ax.add_patch(FancyBboxPatch((0.03, yt - box_h), 0.94, box_h,
                                    boxstyle="round,pad=0.004,rounding_size=0.02",
                                    lw=1.6, edgecolor=color, facecolor=color + "12"))
        ax.text(0.055, yt - 0.034, title, fontsize=12, fontweight="bold", color=color, va="top")
        for j, line in enumerate(textwrap.wrap(sub, width=94)):
            ax.text(0.055, yt - 0.064 - j * 0.028, line, fontsize=8.6, color="#333333", va="top")
        if i < n - 1:
            ax.annotate("", xy=(0.5, yt - box_h - gap + 0.006), xytext=(0.5, yt - box_h - 0.002),
                        arrowprops=dict(arrowstyle="-|>", color="#888888", lw=1.4))
    return _save(fig, "schema.png")


def img_outlays(w):
    fig, ax = plt.subplots(figsize=(8.6, 3.9))
    _yoy_chart(ax, yoy_growth(w["outlays_total"], window=4).loc["2007":], ACCENT,
               events=[("2020-03-27", "CARES Act")], peak_in=("2020-02", "2020-12"))
    ax.xaxis.set_major_locator(mdates.YearLocator(2))
    ax.set_title("Total federal outlays, year-over-year growth"); ax.set_ylabel("YoY growth")
    return _save(fig, "outlays.png")


def img_tariffs(w):
    fig, ax = plt.subplots(figsize=(8.6, 3.9))
    _yoy_chart(ax, yoy_growth(w["tariffs"], window=4).loc["2023":], ORANGE,
               events=[("2025-04-02", '"Liberation Day" tariffs')], peak_in=("2025-04", None))
    ax.set_title("Customs duties (tariff receipts), year-over-year growth"); ax.set_ylabel("YoY growth")
    return _save(fig, "tariffs.png")


def img_interest(w):
    fig, ax = plt.subplots(figsize=(8.6, 3.9))
    _yoy_chart(ax, yoy_growth(w["interest"], window=26).loc["2018":], GREEN,
               events=[("2022-03-16", "Fed hiking begins")], peak_in=("2023-01", "2025-06"))
    ax.set_title("Interest on Treasury securities (coupon), year-over-year growth"); ax.set_ylabel("YoY growth")
    return _save(fig, "interest.png")


def img_receipts(w):
    fig, ax = plt.subplots(figsize=(8.6, 3.9))
    rec = (w["receipts_total"].rolling(52).sum() / 1000.0).loc["2007":]
    out = (w["outlays_total"].rolling(52).sum() / 1000.0).loc["2007":]
    ax.plot(rec.index, rec, color=GREEN, lw=2.2, label="receipts")
    ax.plot(out.index, out, color=RED, lw=2.2, label="outlays")
    ax.fill_between(out.index, rec, out, where=(out >= rec), color=RED, alpha=0.10)
    ax.set_title("Federal receipts and outlays, trailing 12-month total ($T)"); ax.set_ylabel("$ trillion")
    ax.legend(loc="upper left", frameon=False, fontsize=9)
    for sp in ("top", "right"):
        ax.spines[sp].set_visible(False)
    ax.grid(color=GRID, lw=0.8); ax.set_axisbelow(True)
    return _save(fig, "receipts_outlays.png")


def captions(w):
    pk = yoy_growth(w["outlays_total"], window=4).loc["2020-02":"2020-12"].max()
    pre = w["tariffs"].loc["2024-01":"2024-12"].mean()
    now = w["tariffs"].iloc[-13:].mean()
    gap = ((w["outlays_total"] - w["receipts_total"]).rolling(52).sum() / 1000.0).iloc[-1]
    return {
        "outlays": (f"Daily Treasury cash caught the 2020 stimulus surge weeks before it reached the "
                    f"monthly budget statement. Outlays ran about {pk:+.0f}% above the prior year at the "
                    f"peak, then fell below zero as the one-off programs rolled off the base."),
        "tariffs": (f"Customs receipts stepped up after the April 2025 tariffs. Weekly collections now "
                    f"average ${now:.1f}B against ${pre:.1f}B through 2024, about {now/pre:.1f}x. The series "
                    f"is stitched across three Treasury renames of the customs line; without that it reads "
                    f"flat until the current name appears in late 2025."),
        "interest": ("The DTS interest line is coupon interest on notes and bonds. It accelerated as the "
                     "debt repriced to higher rates after the Fed began hiking in 2022. Bills carry no "
                     "coupon, so their cost shows up as rollover in the debt tables, not on this line."),
        "receipts": (f"The shaded gap between outlays and receipts is what Treasury finances with new debt, "
                     f"about ${gap:.1f}T over the last twelve months. It widened sharply in 2020 and has "
                     f"stayed wide. The size of that gap sets how much new debt Treasury issues."),
    }


# ── Assemble the document ──────────────────────────────────────────────────────
def _heading(doc, text, size):
    p = doc.add_paragraph()
    r = p.add_run(text); r.bold = True; r.font.size = Pt(size); r.font.color.rgb = DARK
    return p


def _image(doc, path, width=6.4):
    doc.add_picture(path, width=Inches(width))
    doc.paragraphs[-1].alignment = WD_ALIGN_PARAGRAPH.CENTER


def build():
    w = pd.read_csv("out/weekly.csv", parse_dates=["week_ending"]).set_index("week_ending")
    caps = captions(w)
    charts = [(img_outlays(w), "outlays"), (img_tariffs(w), "tariffs"),
              (img_interest(w), "interest"), (img_receipts(w), "receipts")]

    doc = Document()
    sec = doc.sections[0]
    sec.page_width, sec.page_height = Inches(8.5), Inches(11)
    for m in ("top", "bottom", "left", "right"):
        setattr(sec, f"{m}_margin", Inches(0.9))

    _heading(doc, "A Daily Treasury Statement pipeline", 20)
    sub = doc.add_paragraph()
    rs = sub.add_run("Weekly federal cash flows from a public Treasury dataset.  Coding sample.")
    rs.font.size = Pt(11); rs.font.color.rgb = GREY

    for para in NARRATIVE:
        p = doc.add_paragraph(para)
        p.paragraph_format.space_after = Pt(8)
        for run in p.runs:
            run.font.size = Pt(10.5)

    _heading(doc, "Pipeline", 13)
    _image(doc, img_schema(), width=6.2)

    doc.add_page_break()
    _heading(doc, "Exhibits", 14)
    for i, (path, key) in enumerate(charts):
        _image(doc, path, width=6.5)
        cap = doc.add_paragraph(caps[key])
        cap.paragraph_format.space_after = Pt(16)
        for run in cap.runs:
            run.font.size = Pt(9.5); run.font.color.rgb = BODY
        if i == 1:                       # two exhibits per page
            doc.add_page_break()

    src = doc.add_paragraph("Source: U.S. Treasury, Daily Treasury Statement (FiscalData API), public domain.")
    for run in src.runs:
        run.font.size = Pt(8.5); run.font.color.rgb = GREY

    doc.save(DOCX)
    print(f"DOCX -> {DOCX}")


if __name__ == "__main__":
    build()
