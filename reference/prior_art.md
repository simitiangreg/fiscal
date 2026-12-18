# Prior art — other attempts at cleaning the Daily Treasury Statement

One section per project. For each: what it did, what it learned that we learned the hard
way, and what we could still borrow. Register IDs (A10, E1...) refer to PROJECT_GUIDE.md.

---

## 1. csvsoundsystem/federal-treasury-api ("treasury.io"), 2013–2017

https://github.com/csvsoundsystem/federal-treasury-api · read 2026-12-17

**What it was.** Volunteer project (launched July 2013) that scraped Treasury's daily
fixed-width text files ("fixies"), parsed all eight DTS tables into SQLite, and served them
through a SQL API, a query builder and a Twitter bot. Cron at 4:30pm daily, emailed tests.
Python 2. Died in April 2017 when Treasury changed how the text files were posted; a repair
branch never merged; Enigma re-hosted a rewrite in 2018. Treasury's own FiscalData API
(what we use) replaced the need for scraping.

**What they found that we also hit**

| Their finding | Ours |
|---|---|
| Issue #145 (Jul 2013): the tax line appears as both `FTD s Received (Table IV)` and `Cash FTD s Received (Table IV)`; merged to "FTDs Received", raw kept | We missed the first spelling until Oct 2026 — ~$2T/yr of 2005–12 receipts absent (E1) |
| Kept an `account` column on Table II (Tax and Loan accounts vs Federal Reserve Account) | We never requested `account_type`; that gap is why the TT&L double count went unnoticed |
| `Change in Balance of Uncollected Funds (closing balance $X)` normalised to one name | Our 304 junk names (A6) |
| Issue #205 (2016, never done): Medicare split, FMS rename, new lines out of "Other" | Exactly our seams; they never stitched series across renames |
| Issue #175: days with only deposits or only withdrawals = broken parse | Not tested by us (cheap check) |
| Issue #130: "alert us if today's data look strange" | Our reconciliation + seam harness, stronger |

**Design choices worth noting**

- Every row stores `item_raw` (Treasury's text) next to `item` (normalised). We rewrite
  spellings in place at ingestion (B9) and lose the original.
- Flags on every row: `is_total`, `is_net` ("(net)" items), `parent_item` (sub-lines),
  `footnote` (the footnote text attached to its row), source `url`.
- Normalisation was one flat JSON rename table edited by hand, with no proof a rename was
  right. Some entries are doubtful (`Farm Services Agency` -> `FSA Tobacco Assessments`,
  `SNAP` -> `Food Stamps`). Our seam harness exists because such tables are unverified claims.
- Tests checked shape only (types, nulls, distinct values, missing columns), never money.
  No reconciliation to Treasury's totals.

**What we could borrow**

1. **Table I (operating cash balance) as ground truth before 2022.** They parsed it. Closing −
   opening = deposits − withdrawals closes the open half of E1 back to 2005. FiscalData
   serves it (`dts/operating_cash_balance`).
2. **Table VI (income tax refunds issued)** as an independent check on the refund seams
   (B6, C10, C15). FiscalData serves it (`dts/income_tax_refunds_issued`).
3. **Keep a raw-name column** rather than rewriting spellings in the stored CSVs.
4. **Footnotes as change history.** DTS footnotes announce line changes day by day; our
   announcements file only starts 2019-11 (A10). Not yet checked whether FiscalData carries
   footnotes; their shipped SQLite file is empty.
5. **One-sided-day check** (issue #175) as a third line in `validate_dts.py`.

**Lesson about survival.** It died of an upstream format change with no maintainer. Our
exposure is the same risk on a smaller scale: `refresh.py` stops loudly on a failed check,
but nothing runs it on a schedule or tells anyone when Treasury changes the API.
