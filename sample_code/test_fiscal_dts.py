"""
Offline unit tests for fiscal_dts.py. Run on small synthetic frames, no network.
(Isolating the one networked function lets every piece of logic be tested this way.)

Run:  pytest test_fiscal_dts.py -q
"""
import pandas as pd
import pytest

import fiscal_dts as f


def _frame(rows):
    df = pd.DataFrame(rows, columns=["record_date", "transaction_catg", "side", "amount"])
    df["record_date"] = pd.to_datetime(df["record_date"])
    return df


# Two-day fixture: a published total row, the lines that make it up, one excluded transfer,
# and the two March-2020 Medicare successor lines.
FIXTURE = _frame([
    ("2020-03-16", "null", "Withdrawals", 110.0),                       # published total
    ("2020-03-16", "Interest on Treasury Securities", "Withdrawals", 40.0),
    ("2020-03-16", "HHS - Federal Hospital Insr Trust Fund", "Withdrawals", 30.0),
    ("2020-03-16", "HHS - Federal Supple Med Insr Trust Fund", "Withdrawals", 25.0),
    ("2020-03-16", "Transfers to Depositaries", "Withdrawals", 15.0),   # excluded from analysis
    ("2020-03-17", "null", "Withdrawals", 50.0),
    ("2020-03-17", "Interest on Treasury Securities", "Withdrawals", 50.0),
])


def test_reconciliation_passes_when_lines_sum_to_total():
    # 110 = 40+30+25+15 (transfers included for reconciliation); 50 = 50.
    assert f.summarise(f.reconcile(FIXTURE))["passed"]


def test_reconciliation_flags_a_missing_line():
    broken = FIXTURE[~((FIXTURE["record_date"] == "2020-03-16") &
                       (FIXTURE["transaction_catg"] == "Interest on Treasury Securities"))]
    assert not f.summarise(f.reconcile(broken))["passed"]


def test_clean_drops_transfers_and_stitches_medicare():
    cleaned = f.clean(FIXTURE)
    assert "Transfers to Depositaries" not in set(cleaned["transaction_catg"])
    assert (cleaned["canonical"] == "Medicare").sum() == 2  # two successor lines -> one series


def test_clean_folds_closing_balance_parsing_variants():
    # The old DTS format emitted one line under many "closing balance $X" names; they fold to one.
    df = _frame([
        ("2020-03-16", f"{f.CHANGE_IN_BALANCE_PREFIX} (closing balance $ 37)", "Withdrawals", 1.0),
        ("2020-03-17", f"{f.CHANGE_IN_BALANCE_PREFIX} (closing balance $ 129)", "Withdrawals", 1.0),
        ("2020-03-18", f"{f.CHANGE_IN_BALANCE_PREFIX} (closing balance $ 4)", "Withdrawals", 1.0),
    ])
    assert f.clean(df)["canonical"].nunique() == 1  # three raw names -> one canonical series


def test_weekly_build_sums_and_converts_to_billions():
    cats = [{"id": "outlays_total", "side": "Withdrawals", "lines": ["__TOTAL__"]},
            {"id": "medicare", "side": "Withdrawals", "lines": ["Medicare"]}]
    row = f.build_weekly(FIXTURE, categories=cats).iloc[-1]  # week ending Fri 2020-03-20
    # analysis total excludes the 15 transfer: (40+30+25)+50 = 145 -> $0.145B; medicare 55 -> $0.055B
    assert row["outlays_total"] == pytest.approx(0.145, abs=1e-6)
    assert row["medicare"] == pytest.approx(0.055, abs=1e-6)


def test_yoy_growth_trailing_sum():
    # 56 weeks at 100 except the last at 200. Last 4-wk sum 500 vs base 400 -> +25%.
    # (56, not 53: the base week itself needs a full 4-week window to be non-NaN.)
    idx = pd.date_range("2024-01-05", periods=56, freq="W-FRI")
    level = pd.Series([100.0] * 55 + [200.0], index=idx)
    assert f.yoy_growth(level, window=4, lag=52).iloc[-1] == pytest.approx(25.0, abs=1e-6)
