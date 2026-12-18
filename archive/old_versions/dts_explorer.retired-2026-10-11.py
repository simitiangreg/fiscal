"""
DTS Category Explorer — Bokeh Server
=====================================
Run:  bokeh serve dts_explorer.py --show
"""

import glob
import os
from datetime import datetime

import numpy as np
import pandas as pd
from bokeh.layouts import column, row
from bokeh.models import (
    ColumnDataSource,
    Div,
    FactorRange,
    HoverTool,
    Legend,
    LegendItem,
    LinearColorMapper,
    MultiChoice,
    RadioButtonGroup,
    RangeSlider,
    Select,
    Slider,
    Span,
    TabPanel,
    Tabs,
    TextInput,
    Toggle,
)
from bokeh.palettes import Blues9, Category20_20
from bokeh.plotting import curdoc, figure

# ─── Config ───────────────────────────────────────────────────────────────────

DATA_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "category_data")
FIRST_YEAR = 2005
CURRENT_YEAR = datetime.now().year
FORMAT_CHANGE_MS = pd.Timestamp("2022-04-18").timestamp() * 1000

PERIOD_MAP = {
    "Daily": "D", "Weekly": "W", "Monthly": "ME",
    "Quarterly": "QE", "Annual": "YE",
}
FREQ_SHIFTS = {"D": 365, "W": 52, "ME": 12, "QE": 4, "YE": 1}
COLORS = list(Category20_20)
MAX_LINES = 25

MODE_LABELS = ["Levels ($B)", "YoY Change ($B)", "Shares (%)", "Share Change (pp)"]
YAXIS_LABELS = ["$ Billions", "$ Billions (YoY)", "% of Total", "pp (YoY)"]

# ─── Load data ────────────────────────────────────────────────────────────────

files = sorted(glob.glob(os.path.join(DATA_DIR, "*_categories.csv")))
if files:
    df_all = pd.concat(
        [pd.read_csv(f, parse_dates=["record_date"]) for f in files],
        ignore_index=True,
    )
    df_all["transaction_today_amt"] = pd.to_numeric(
        df_all["transaction_today_amt"], errors="coerce"
    )
else:
    df_all = pd.DataFrame(
        columns=["record_date", "transaction_catg", "transaction_type", "transaction_today_amt"]
    )

# ─── Helpers ──────────────────────────────────────────────────────────────────


def get_range_df():
    y0, y1 = int(year_slider.value[0]), int(year_slider.value[1])
    return df_all[
        (df_all["record_date"].dt.year >= y0) & (df_all["record_date"].dt.year <= y1)
    ]


def cats_active_in_last_year(df_range, tx_type):
    """Return set of categories that appeared in the last 365 days of the range."""
    if df_range.empty:
        return set()
    latest = df_range["record_date"].max()
    cutoff = latest - pd.DateOffset(years=1)
    recent = df_range[
        (df_range["record_date"] >= cutoff) & (df_range["transaction_type"] == tx_type)
    ]
    return set(recent["transaction_catg"].unique())


def resample_sum(series, period_code, rolling_n, use_rolling_sum=True):
    s = series.resample(period_code).sum() / 1_000
    if rolling_n > 1:
        if use_rolling_sum:
            s = s.rolling(rolling_n, min_periods=1).sum()
        else:
            s = s.rolling(rolling_n, min_periods=1).mean()
    return s


def apply_mode(s, grand_total, mode_idx, period_code):
    shift = FREQ_SHIFTS.get(period_code, 12)
    if mode_idx == 0:
        return s
    elif mode_idx == 1:
        return s - s.shift(shift)
    elif mode_idx == 2:
        return (s / grand_total * 100).replace([np.inf, -np.inf], np.nan)
    elif mode_idx == 3:
        sh = (s / grand_total * 100).replace([np.inf, -np.inf], np.nan)
        return sh - sh.shift(shift)
    return s


def _add_format_line(fig):
    fig.add_layout(
        Span(
            location=FORMAT_CHANGE_MS, dimension="height",
            line_color="red", line_dash="dashed", line_width=1.5, line_alpha=0.5,
        )
    )


def _make_line_pool(fig, n):
    """Create a reusable pool of line renderers + their data sources."""
    sources = [ColumnDataSource(dict(x=[], y=[], name=[])) for _ in range(n)]
    renderers = []
    for i, src in enumerate(sources):
        r = fig.line(
            "x", "y", source=src,
            line_color=COLORS[i % len(COLORS)],
            line_width=2, line_alpha=0,
        )
        fig.add_tools(HoverTool(
            renderers=[r],
            tooltips=[("", "@name"), ("Value", "@y{0.00}")],
            mode="mouse",
        ))
        renderers.append(r)
    legend = Legend(items=[], click_policy="hide", label_text_font_size="9px")
    fig.add_layout(legend)
    return sources, renderers, legend


def _fill_pool(sources, renderers, legend, series_list):
    """series_list: list of (name, color, xs, ys, dash)"""
    items = []
    for idx, r in enumerate(renderers):
        if idx < len(series_list):
            name, color, xs, ys, dash = series_list[idx]
            sources[idx].data = dict(x=xs, y=ys, name=[name] * len(xs))
            r.glyph.line_color = color
            r.glyph.line_alpha = 1
            r.glyph.line_dash = dash
            items.append(LegendItem(label={"value": name}, renderers=[r]))
        else:
            sources[idx].data = dict(x=[], y=[], name=[])
            r.glyph.line_alpha = 0
    legend.items = items


# ─── Shared Widgets ───────────────────────────────────────────────────────────

year_slider = RangeSlider(
    start=FIRST_YEAR, end=CURRENT_YEAR,
    value=(FIRST_YEAR, CURRENT_YEAR),
    step=1, title="Year Range", width=360,
)
period_select = Select(
    title="Aggregation", value="Weekly",
    options=list(PERIOD_MAP.keys()), width=140,
)
rolling_slider = Slider(
    start=1, end=104, value=52, step=1,
    title="Rolling Window", width=220,
)
rolling_type = RadioButtonGroup(
    labels=["Sum", "Avg"], active=0, width=120,
)
active_only_toggle = Toggle(
    label="Only show categories active in last year",
    active=False, width=320, button_type="warning",
)

# ─── Explore Widgets ──────────────────────────────────────────────────────────

exp_type = RadioButtonGroup(
    labels=["Withdrawals", "Deposits"], active=0, width=280,
)
exp_metric = RadioButtonGroup(
    labels=MODE_LABELS, active=0, width=540,
)
exp_rank = RadioButtonGroup(
    labels=["Highest", "Lowest", "Highest Abs"], active=0, width=340,
)
exp_count = RadioButtonGroup(
    labels=["Top 10", "Top 20", "Threshold"], active=0, width=340,
)
exp_threshold = TextInput(value="2.0", title="Threshold (metric units)", width=140)

# ─── Time Series Widgets ─────────────────────────────────────────────────────

ts_type = RadioButtonGroup(
    labels=["Withdrawals", "Deposits", "Both + Impulse"], active=0, width=420,
)
ts_mode = RadioButtonGroup(labels=MODE_LABELS, active=0, width=540)
ts_cats = MultiChoice(options=[], value=[], title="Categories", width=980)
ts_total = Toggle(label="Show total", active=False, width=160)

# ─── Census Widgets ───────────────────────────────────────────────────────────

census_type = Select(
    title="Type", value="Withdrawals",
    options=["Withdrawals", "Deposits"], width=160,
)

# ─── Explore Figures ──────────────────────────────────────────────────────────

exp_bar_fig = figure(
    y_range=FactorRange(factors=[]),
    height=460, width=480,
    toolbar_location="above",
    tools="pan,wheel_zoom,reset,save",
    title="Rankings",
)
exp_bar_src = ColumnDataSource(dict(cats=[], vals=[], colors=[]))
exp_bar_fig.hbar(
    y="cats", right="vals", source=exp_bar_src,
    height=0.7, color="colors", alpha=0.85,
)
exp_bar_fig.add_tools(HoverTool(
    tooltips=[("Category", "@cats"), ("Value", "@vals{0.00}")]
))
exp_bar_fig.xgrid.grid_line_color = "#eee"

exp_ts_fig = figure(
    x_axis_type="datetime",
    height=460, width=500,
    toolbar_location="above",
    tools="pan,wheel_zoom,box_zoom,reset,save",
    title="Time series of ranked categories",
)
exp_ts_fig.xgrid.grid_line_color = "#eee"
exp_ts_fig.ygrid.grid_line_color = "#eee"
_add_format_line(exp_ts_fig)
exp_sources, exp_renderers, exp_legend = _make_line_pool(exp_ts_fig, MAX_LINES)

# ─── Time Series Figure ──────────────────────────────────────────────────────

ts_fig = figure(
    x_axis_type="datetime",
    height=480, width=980,
    toolbar_location="above",
    tools="pan,wheel_zoom,box_zoom,reset,save",
    title="Select categories to plot",
)
ts_fig.xgrid.grid_line_color = "#eee"
ts_fig.ygrid.grid_line_color = "#eee"
ts_fig.outline_line_color = None
_add_format_line(ts_fig)
ts_sources, ts_renderers, ts_legend = _make_line_pool(ts_fig, MAX_LINES)
_ts_zero = ColumnDataSource(dict(x=[], y=[]))
ts_fig.line("x", "y", source=_ts_zero, line_color="#cccccc", line_width=1)

# ─── Census Figure ────────────────────────────────────────────────────────────

census_src = ColumnDataSource(dict(year=[], cat=[], value=[], log_value=[]))
census_mapper = LinearColorMapper(palette=Blues9[::-1], low=0, high=4)
census_fig = figure(
    x_range=FactorRange(factors=[]),
    y_range=FactorRange(factors=[]),
    height=600, width=980,
    toolbar_location="above",
    tools="pan,wheel_zoom,reset,save",
    tooltips=[("Category", "@cat"), ("Year", "@year"), ("$B", "@value{0.1f}")],
    title="Annual $B by category (log color). White = absent.",
)
census_fig.rect(
    x="year", y="cat", width=0.9, height=0.9,
    source=census_src,
    fill_color={"field": "log_value", "transform": census_mapper},
    line_color=None,
)
census_fig.xaxis.major_label_orientation = 0.8
census_fig.xaxis.major_label_text_font_size = "10px"
census_fig.yaxis.major_label_text_font_size = "10px"


# ═══════════════════════════════════════════════════════════════════════════════
#  EXPLORE TAB LOGIC
# ═══════════════════════════════════════════════════════════════════════════════

def _do_explore():
    df_range = get_range_df()
    _fill_pool(exp_sources, exp_renderers, exp_legend, [])  # clear

    if df_range.empty:
        exp_bar_fig.title.text = "No data"
        return

    tx = exp_type.labels[exp_type.active]
    metric_idx = exp_metric.active
    rank_idx = exp_rank.active
    count_idx = exp_count.active
    period_code = PERIOD_MAP[period_select.value]
    rolling_n = int(rolling_slider.value)
    use_sum = rolling_type.active == 0

    type_df = df_range[df_range["transaction_type"] == tx].set_index("record_date").sort_index()
    if type_df.empty:
        return

    grand_total = resample_sum(type_df["transaction_today_amt"], period_code, rolling_n, use_sum)

    # Get categories, optionally filtered to active-in-last-year
    all_cats = list(type_df["transaction_catg"].unique())
    if active_only_toggle.active:
        active = cats_active_in_last_year(df_range, tx)
        all_cats = [c for c in all_cats if c in active]

    # Compute metric for each category
    cat_values = {}
    cat_series = {}
    for cat in all_cats:
        raw = type_df[type_df["transaction_catg"] == cat]["transaction_today_amt"]
        s = resample_sum(raw, period_code, rolling_n, use_sum)
        transformed = apply_mode(s, grand_total, metric_idx, period_code).dropna()
        if len(transformed) < 2:
            continue
        cat_series[cat] = transformed
        cat_values[cat] = float(transformed.iloc[-1])

    if not cat_values:
        return

    ms = pd.Series(cat_values)

    # Rank
    if rank_idx == 0:
        ms = ms.sort_values(ascending=False)
    elif rank_idx == 1:
        ms = ms.sort_values(ascending=True)
    else:
        ms = ms.loc[ms.abs().sort_values(ascending=False).index]

    # Count filter
    if count_idx == 0:
        ms = ms.head(10)
    elif count_idx == 1:
        ms = ms.head(20)
    else:
        try:
            thresh = float(exp_threshold.value)
        except ValueError:
            thresh = 2.0
        ms = ms[ms.abs() >= thresh].head(30)

    if ms.empty:
        exp_bar_fig.title.text = "No categories pass the filter"
        return

    selected = list(ms.index)

    # Bar chart (bottom-to-top = reversed so highest on top)
    bar_colors = ["#2ca02c" if v >= 0 else "#d62728" for v in ms.values]
    exp_bar_src.data = dict(
        cats=list(reversed(selected)),
        vals=list(reversed(ms.values.tolist())),
        colors=list(reversed(bar_colors)),
    )
    exp_bar_fig.y_range.factors = list(reversed(selected))
    exp_bar_fig.title.text = f"{tx} — {MODE_LABELS[metric_idx]}"
    exp_bar_fig.xaxis.axis_label = MODE_LABELS[metric_idx]

    # Time series of ranked categories
    sl = []
    for i, cat in enumerate(selected):
        s = cat_series[cat]
        sl.append((cat[:45], COLORS[i % len(COLORS)], s.index.tolist(), s.values.tolist(), "solid"))
    _fill_pool(exp_sources, exp_renderers, exp_legend, sl)
    exp_ts_fig.title.text = f"Top {len(selected)} — {MODE_LABELS[metric_idx]}"
    exp_ts_fig.yaxis.axis_label = YAXIS_LABELS[metric_idx]


# ═══════════════════════════════════════════════════════════════════════════════
#  TIME SERIES TAB LOGIC
# ═══════════════════════════════════════════════════════════════════════════════

def _do_ts_cat_options():
    """Rebuild the category dropdown based on type + active filter."""
    df_range = get_range_df()
    tx = ts_type.labels[ts_type.active]

    if tx == "Both + Impulse":
        w_cats = sorted(
            df_range[df_range["transaction_type"] == "Withdrawals"]["transaction_catg"].unique()
        ) if not df_range.empty else []
        d_cats = sorted(
            df_range[df_range["transaction_type"] == "Deposits"]["transaction_catg"].unique()
        ) if not df_range.empty else []
        if active_only_toggle.active:
            w_act = cats_active_in_last_year(df_range, "Withdrawals")
            d_act = cats_active_in_last_year(df_range, "Deposits")
            w_cats = [c for c in w_cats if c in w_act]
            d_cats = [c for c in d_cats if c in d_act]
        opts = [f"[W] {c}" for c in w_cats] + [f"[D] {c}" for c in d_cats]
    else:
        cats = sorted(
            df_range[df_range["transaction_type"] == tx]["transaction_catg"].unique()
        ) if not df_range.empty else []
        if active_only_toggle.active:
            active = cats_active_in_last_year(df_range, tx)
            cats = [c for c in cats if c in active]
        opts = cats

    current = [v for v in ts_cats.value if v in opts]
    ts_cats.options = opts
    ts_cats.value = current
    _do_ts_chart()


def _do_ts_chart():
    df_range = get_range_df()
    tx = ts_type.labels[ts_type.active]
    mode_idx = ts_mode.active
    period_code = PERIOD_MAP[period_select.value]
    rolling_n = int(rolling_slider.value)
    use_sum = rolling_type.active == 0
    categories = list(ts_cats.value)

    _fill_pool(ts_sources, ts_renderers, ts_legend, [])
    _ts_zero.data = dict(x=[], y=[])

    if df_range.empty:
        ts_fig.title.text = "No data"
        return

    series_list = []

    if tx == "Both + Impulse":
        wd_df = df_range[df_range["transaction_type"] == "Withdrawals"].set_index("record_date")
        dep_df = df_range[df_range["transaction_type"] == "Deposits"].set_index("record_date")
        wd_tot = resample_sum(wd_df["transaction_today_amt"], period_code, rolling_n, use_sum)
        dep_tot = resample_sum(dep_df["transaction_today_amt"], period_code, rolling_n, use_sum)
        impulse = wd_tot - dep_tot

        if ts_total.active:
            if mode_idx == 2:
                # Shares mode: show 100% reference
                ref = pd.Series(100.0, index=wd_tot.dropna().index)
                series_list.append(
                    ("100% ref", "#999999", ref.index.tolist(), ref.values.tolist(), "dotted")
                )
            else:
                # Show Total W, Total D, Impulse
                for label, tot, gt, color in [
                    ("Total Withdrawals", wd_tot, wd_tot, "#d62728"),
                    ("Total Deposits", dep_tot, dep_tot, "#2ca02c"),
                    ("Net Impulse (W-D)", impulse, wd_tot, "black"),
                ]:
                    s = apply_mode(tot, gt, mode_idx, period_code).dropna()
                    series_list.append(
                        (label, color, s.index.tolist(), s.values.tolist(), "dashed")
                    )

        # Individual categories
        for i, cat_str in enumerate(categories):
            if cat_str.startswith("[W] "):
                cat_df, gt = wd_df, wd_tot
            elif cat_str.startswith("[D] "):
                cat_df, gt = dep_df, dep_tot
            else:
                continue
            cat_name = cat_str[4:]
            raw = cat_df[cat_df["transaction_catg"] == cat_name]["transaction_today_amt"]
            s = resample_sum(raw, period_code, rolling_n, use_sum)
            s = apply_mode(s, gt, mode_idx, period_code).dropna()
            series_list.append(
                (cat_str[:50], COLORS[i % len(COLORS)], s.index.tolist(), s.values.tolist(), "solid")
            )

    else:
        # Single type: Withdrawals or Deposits
        type_df = df_range[df_range["transaction_type"] == tx].set_index("record_date")
        grand_total = resample_sum(type_df["transaction_today_amt"], period_code, rolling_n, use_sum)

        if ts_total.active:
            if mode_idx == 2:
                ref = pd.Series(100.0, index=grand_total.dropna().index)
                series_list.append(
                    ("100% ref", "#999999", ref.index.tolist(), ref.values.tolist(), "dotted")
                )
            else:
                s = apply_mode(grand_total, grand_total, mode_idx, period_code).dropna()
                series_list.append(
                    ("TOTAL", "black", s.index.tolist(), s.values.tolist(), "dashed")
                )

        for i, cat in enumerate(categories):
            raw = type_df[type_df["transaction_catg"] == cat]["transaction_today_amt"]
            s = resample_sum(raw, period_code, rolling_n, use_sum)
            s = apply_mode(s, grand_total, mode_idx, period_code).dropna()
            series_list.append(
                (cat[:50], COLORS[i % len(COLORS)], s.index.tolist(), s.values.tolist(), "solid")
            )

    _fill_pool(ts_sources, ts_renderers, ts_legend, series_list)

    # Zero reference
    all_dates = [d for _, _, xs, _, _ in series_list for d in xs]
    if all_dates:
        _ts_zero.data = dict(x=[min(all_dates), max(all_dates)], y=[0, 0])

    roll_type_str = "sum" if use_sum else "avg"
    roll_str = f" / {rolling_n}-per rolling {roll_type_str}" if rolling_n > 1 else ""
    ts_fig.title.text = f"{tx} — {period_select.value}{roll_str} — {MODE_LABELS[mode_idx]}"
    ts_fig.yaxis.axis_label = YAXIS_LABELS[mode_idx]


# ═══════════════════════════════════════════════════════════════════════════════
#  CENSUS TAB LOGIC
# ═══════════════════════════════════════════════════════════════════════════════

def _do_census():
    y0, y1 = int(year_slider.value[0]), int(year_slider.value[1])
    ct = census_type.value
    sub = df_all[
        (df_all["transaction_type"] == ct)
        & (df_all["record_date"].dt.year >= y0)
        & (df_all["record_date"].dt.year <= y1)
    ].copy()

    if sub.empty:
        census_src.data = dict(year=[], cat=[], value=[], log_value=[])
        return

    sub["year"] = sub["record_date"].dt.year
    pivot = (
        sub.groupby(["transaction_catg", "year"])["transaction_today_amt"]
        .sum().unstack() / 1_000
    )
    pivot = pivot.loc[pivot.mean(axis=1).sort_values(ascending=False).index]

    years, cats, vals, logs = [], [], [], []
    for cat in pivot.index:
        for yr in pivot.columns:
            v = pivot.loc[cat, yr]
            v = 0.0 if np.isnan(v) else float(v)
            years.append(str(yr))
            cats.append(cat)
            vals.append(v)
            logs.append(float(np.log10(v + 1)) if v > 0 else 0.0)

    census_src.data = dict(year=years, cat=cats, value=vals, log_value=logs)
    census_fig.x_range.factors = [str(y) for y in range(y0, y1 + 1)]
    census_fig.y_range.factors = list(pivot.index)[::-1]
    if logs:
        census_mapper.high = max(logs) or 4


# ═══════════════════════════════════════════════════════════════════════════════
#  CALLBACKS  — Bokeh requires (attr, old, new) positional signature
# ═══════════════════════════════════════════════════════════════════════════════

def cb_shared(attr, old, new):
    _do_explore()
    _do_ts_cat_options()
    _do_census()

def cb_explore(attr, old, new):
    _do_explore()

def cb_ts_cats(attr, old, new):
    _do_ts_cat_options()

def cb_ts(attr, old, new):
    _do_ts_chart()

def cb_census(attr, old, new):
    _do_census()

# Shared
year_slider.on_change("value", cb_shared)
period_select.on_change("value", cb_shared)
rolling_slider.on_change("value", cb_shared)
rolling_type.on_change("active", cb_shared)
active_only_toggle.on_change("active", cb_shared)

# Explore
exp_type.on_change("active", cb_explore)
exp_metric.on_change("active", cb_explore)
exp_rank.on_change("active", cb_explore)
exp_count.on_change("active", cb_explore)
exp_threshold.on_change("value", cb_explore)

# Time Series
ts_type.on_change("active", cb_ts_cats)
ts_mode.on_change("active", cb_ts)
ts_cats.on_change("value", cb_ts)
ts_total.on_change("active", cb_ts)

# Census
census_type.on_change("value", cb_census)


# ═══════════════════════════════════════════════════════════════════════════════
#  LAYOUT
# ═══════════════════════════════════════════════════════════════════════════════

header = Div(
    text=(
        "<h2 style='margin:6px 0 2px'>DTS Category Explorer</h2>"
        f"<span style='color:#888;font-size:12px'>Daily Treasury Statement · "
        f"{FIRST_YEAR}–{CURRENT_YEAR} · Red line = April 2022 format change</span>"
    ),
    width=980,
)

shared_bar = row(year_slider, period_select, rolling_slider, rolling_type, active_only_toggle)

# Explore tab
explore_panel = TabPanel(
    title="Explore",
    child=column(
        row(Div(text="<b>Type:</b>", width=40), exp_type,
            Div(text="<b>Metric:</b>", width=55), exp_metric),
        row(Div(text="<b>Rank:</b>", width=40), exp_rank,
            Div(text="<b>Show:</b>", width=45), exp_count, exp_threshold),
        row(exp_bar_fig, exp_ts_fig),
    ),
)

# Time Series tab
ts_panel = TabPanel(
    title="Time Series",
    child=column(
        row(Div(text="<b>Type:</b>", width=40), ts_type,
            Div(text="<b>Mode:</b>", width=45), ts_mode, ts_total),
        ts_cats,
        ts_fig,
    ),
)

# Census tab
census_panel = TabPanel(
    title="Census",
    child=column(census_type, census_fig),
)

tabs = Tabs(tabs=[explore_panel, ts_panel, census_panel])

curdoc().add_root(column(header, shared_bar, tabs))
curdoc().title = "DTS Explorer"

# ─── Initialize ───────────────────────────────────────────────────────────────
_do_explore()
_do_ts_cat_options()
_do_census()
