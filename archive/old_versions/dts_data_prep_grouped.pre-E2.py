"""
dts_data_prep_grouped.py — Generate dts_data_grouped.js with merged categories
================================================================================
Identical to dts_data_prep.py except old/renamed category names are mapped to
their newest canonical name BEFORE the groupby step, producing continuous
time-series across historical renaming boundaries.

Run:  python dts_data_prep_grouped.py
"""
import glob, json, os, sys
from datetime import datetime
import pandas as pd

DATA_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "category_data")
OUT_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "dts_data_grouped.js")

# ═══════════════════════════════════════════════════════════════════════════════
#   CATEGORY MAPPING — old/discontinued name  →  current canonical name
#   Applied to BOTH withdrawals and deposits (only matches are remapped).
#   The groupby().sum() that follows will merge the renamed rows automatically.
# ═══════════════════════════════════════════════════════════════════════════════

CATEGORY_MAP = {
    # ── Department renames (pre-2019/2020 → current) ──────────────────────
    "Education Department programs":               "Dept of Education (ED)",
    "Energy Department programs":                  "Dept of Energy (DOE)",
    "NASA programs":                               "NASA",
    "GSA programs":                                "General Services Administration (GSA)",
    "GSA Programs":                                "General Services Administration (GSA)",
    "Veterans Affairs programs":                   "Dept of Veterans Affairs (VA)",
    "Veterans Affairs Programs":                   "Dept of Veterans Affairs (VA)",

    # ── SNAP / Food chain ─────────────────────────────────────────────────
    "Food Stamps":                                 "USDA - Supp Nutrition Assist Prog (SNAP)",
    "Supple. Nutrition Assist. Program (SNAP)":    "USDA - Supp Nutrition Assist Prog (SNAP)",

    # ── Social Security ───────────────────────────────────────────────────
    "Social Security Benefits (EFT)":              "SSA - Benefits Payments",

    # ── Unemployment ──────────────────────────────────────────────────────
    "Unemployment Insurance Benefits":             "DOL - Unemployment Benefits",

    # ── Medicaid ──────────────────────────────────────────────────────────
    "Medicaid":                                    "HHS - Grants to States for Medicaid",

    # ── HHS misc (old lump → misc successor) ─────────────────────────────
    "Health and Human Services Grants (misc)":     "Dept of Health & Human Serv (HHS) - misc",
    "Dept of Health & Human Serv (HHS) - Misc":   "Dept of Health & Human Serv (HHS) - misc",

    # ── TANF ──────────────────────────────────────────────────────────────
    "Temporary Assistance for Needy Families (HHS)": "HHS - Temp Assistance for Needy Families",

    # ── HHS Payments rename (Oct 2025) ────────────────────────────────────
    "HHS - Payments to States":                    "HHS - Payments to Children and Families",

    # ── Housing and Urban Development (split → misc) ──────────────────────
    "Housing and Urban Development programs":      "Dept of Housing & Urban Dev (HUD) - misc",

    # ── Justice ───────────────────────────────────────────────────────────
    "Justice Department programs":                 "Dept of Justice (DOJ)",

    # ── Transportation ────────────────────────────────────────────────────
    "Fed. Highway Administration programs":        "DOT - Federal Highway Administration",
    "Dept of Transportation (DOT) - Misc":         "Dept of Transportation (DOT) - misc",
    "DOT - Office of the Secretary":               "Dept of Transportation (DOT) - misc",

    # ── DHS / TSA ─────────────────────────────────────────────────────────
    "Transportation Security Admin. (DHS)":        "DHS - Transportation Security Admn (TSA)",
    "Air Transport Security Fees":                 "DHS - Transportation Security Admn (TSA)",

    # ── DHS Customs chain ─────────────────────────────────────────────────
    "Customs and Certain Excise Taxes":            "DHS - Customs Duties, Taxes, and Fees",
    "DHS - Customs and Certain Excise Taxes":      "DHS - Customs Duties, Taxes, and Fees",

    # ── IRS Tax Refunds (withdrawal side renames Feb 2023) ────────────────
    "IRS Tax Refunds Business (EFT)":              "Taxes - Business Tax Refunds (EFT)",
    "IRS Tax Refunds Individual (EFT)":            "Taxes - Individual Tax Refunds (EFT)",

    # ── Defense / DoD ─────────────────────────────────────────────────────
    "Defense Vendor Payments (EFT)":               "Dept of Defense (DoD) - misc",
    "Dept of Defense (DoD)":                       "Dept of Defense (DoD) - misc",
    "Military Active Duty Pay (EFT)":              "DoD - Military Active Duty Pay",

    # ── Commodity Credit Corporation ──────────────────────────────────────
    "Commodity Credit Corporation programs":       "USDA - Commodity Credit Corporation",

    # ── Federal Employees Insurance ───────────────────────────────────────
    "Federal Employees Insurance Payments":        "OPM - Federal Employee Insurance Payment",

    # ── Postal Service ────────────────────────────────────────────────────
    "Postal Service Money Orders and Other":       "United States Postal Service (USPS)",
    "Postal Service":                              "United States Postal Service (USPS)",

    # ── USDA Loan / Rural Services ────────────────────────────────────────
    "USDA - Loan Payments":                        "USDA - Rural Services",
    "USDA - Loan Repayments":                      "USDA - Rural Services",

    # ── USDA misc consolidation ───────────────────────────────────────────
    "USDA - Other Farm Service":                   "Dept of Agriculture (USDA) - misc",
    # Treasury 2020-11-16: renamed to "USDA - Loan Repayments" (-> Rural Services 2025-10-01).
    # USDA-misc deposits is new scope carved from Unclassified that day, not this line's successor.
    "Agriculture Loan Repayments (misc)":          "USDA - Rural Services",
    "Food and Nutrition Service (misc)":           "USDA - Child Nutrition",
    "Agriculture":                                 "Dept of Agriculture (USDA) - misc",

    # ── Marketplace ───────────────────────────────────────────────────────
    "Marketplace Payments":                        "HHS - Marketplace Payments",

    # ── Foreign Military Sales chain ──────────────────────────────────────
    "Foreign Deposits, Military Sales":            "IAP - Foreign Military Sales",
    "Foreign Military Sales Program":              "IAP - Foreign Military Sales",

    # ── Labor Dept ────────────────────────────────────────────────────────
    "Labor Dept. prgms (excl. unemployment)":      "Dept of Labor (DOL) - misc",

    # ── Deposits by States ────────────────────────────────────────────────
    "Deposits by States":                          "State Unemployment Insurance Deposits",

    # ── Interest on depositaries ──────────────────────────────────────────
    "Interest recd from T&L Depositaries":         "Interest recd from cash investments",

    # ── Cash FTD (Table IV) + post-2023 breakdown -> one continuous series ────
    # Pre-Feb 2023, ALL federal tax deposits (withheld individual, FICA, corporate,
    # FUTA, excise, railroad retirement) were reported as a single daily lump sum
    # called "Cash FTD's Received (Table IV)". After Feb 2023 they were broken out
    # into individual categories in Table II. We merge both eras into a single
    # "Taxes - All FTD" series so the deposit total is comparable across the
    # rename boundary. Non-withheld individual and estate/gift taxes were always
    # separately reported in Table II and keep their own continuity.
    # On 2023-02-14 the Table IV lump was relocated into Table II and the old
    # Table II non-withheld line was split by payment channel (Electronic/Other),
    # drawing on both. No sub-line is comparable across that date on its own;
    # the sum of every tax line is. So all tax receipts fold into one group.
    # Sub-splits (withheld vs corporate etc.) are honest only from 2023-02-14
    # and remain available in the raw (ungrouped) explorer.
    "FTD's Received (Table IV)":                  "Taxes - Total Receipts",   # 2005-10-03 -> 2012-09-28 spelling
    "Cash FTD's Received (Table IV)":             "Taxes - Total Receipts",
    "Taxes - Withheld Individual/FICA":            "Taxes - Total Receipts",
    "Taxes - Corporate Income":                    "Taxes - Total Receipts",
    "Taxes - Federal Unemployment (FUTA)":         "Taxes - Total Receipts",
    "Taxes - Miscellaneous Excise":                "Taxes - Total Receipts",
    "Taxes - Railroad Retirement":                 "Taxes - Total Receipts",
    "Taxes - IRS Collected Estate, Gift, misc":    "Taxes - Total Receipts",
    "Taxes - Non Withheld Ind/SECA Electronic":    "Taxes - Total Receipts",
    "Taxes - Non Withheld Ind/SECA Other":         "Taxes - Total Receipts",
    "Taxes - Estate and Gift":                     "Taxes - Total Receipts",
    "Individual Income and Employment Taxes, Not Withheld": "Taxes - Total Receipts",
    "Estate and Gift Taxes":                       "Taxes - Total Receipts",
    "Corporation Income Taxes":                    "Taxes - Corporate Income",
    "Federal Unemployment Taxes":                  "Taxes - Federal Unemployment (FUTA)",
    "Excise Taxes":                                "Taxes - Miscellaneous Excise",
    "Individual Income Taxes":                     "Taxes - Non Withheld Ind/SECA Electronic",
    "Railroad Retirement Taxes":                   "Taxes - Railroad Retirement",
    "Withheld Income and Employment Taxes":        "Taxes - Withheld Individual/FICA",
    "Estate and Gift Taxes & Misc IRS Rcpts.":     "Taxes - IRS Collected Estate, Gift, misc",

    # ── Medicare: one continuous series across the 2020-03-09 restructure ──────
    # Treasury removed "Medicare Advantage - Part C&D Payments" and "Medicare and
    # Other CMS Payments" and split them into the three trust-fund lines below.
    # Scope note: pre-2020 Part C sat in its own line; post-2020 it is inside the
    # SMI trust fund line. "HHS - Othr Cent Medicare & Medicaid Serv" is NOT
    # included — it came out of the HHS grants lump, not out of these lines.
    # The trust-fund split remains visible in the raw (ungrouped) explorer.
    "Medicare Advantage - Part C&D Payments":      "Medicare",
    "Medicare and Other CMS Payments":             "Medicare",
    "HHS - Federal Hospital Insr Trust Fund":      "Medicare",
    "HHS - Federal Supple Med Insr Trust Fund":    "Medicare",
    "HHS - Medicare Prescription Drugs":           "Medicare",

    # ── Residual bucket: one series across the 2023-10-02 format change ───────
    # "Other Withdrawals/Deposits" were the below-threshold lump until Treasury
    # removed the Other sections and started named daily lines plus "Unclassified".
    # Level steps DOWN at 2023-10-02 because dozens of lines were carved out.
    "Other Withdrawals":                           "Unclassified",
    "Other Deposits":                              "Unclassified - Deposits",

    # ── State Department one-off ──────────────────────────────────────────
    "State Department":                            "Dept of State (DOS)",

    # ── One-off / misc ────────────────────────────────────────────────────
    "Interntl Security Assistance (DSCA)":         "Int'l Assistance Programs (IAP) - misc",
    "Federal Crop Ins. Corp.":                     "USDA - Federal Crop Insurance Corp Fund",
    "U.S. District Courts (net)":                  "Judicial Branch - Courts",
    "IAP - Agency for Int'l Development (AID)":    "IAP - USAID",
}

# Target name for all 304 "Change in Balance of Uncollected Funds" variants
CHANGE_IN_BALANCE_TARGET = "Change in Balance of Uncollected Funds"


# ═══════════════════════════════════════════════════════════════════════════════
#   MAIN PIPELINE
# ═══════════════════════════════════════════════════════════════════════════════

print("Loading category CSVs...")
files = sorted(glob.glob(os.path.join(DATA_DIR, "*_categories.csv")))
if not files:
    print("ERROR: No CSV files found in", DATA_DIR)
    sys.exit(1)

df = pd.concat(
    [pd.read_csv(f, parse_dates=["record_date"]) for f in files],
    ignore_index=True,
)
df["transaction_today_amt"] = pd.to_numeric(df["transaction_today_amt"], errors="coerce")

# Filter out debt rollover, subtotals, and intragovernmental transfers.
# NOTE: We explicitly keep 'Cash FTD's Received (Table IV)' — that is real
#       federal tax deposit data. Only Table III-B (public debt cash flows)
#       and Table V (Fed account transfers) are excluded.
EXCLUDE_CATS = {
    "null",
    "Sub-Total Deposits",
    "Sub-Total Withdrawals",
    "Public Debt Cash Issues (Table III-B)",
    "Public Debt Cash Redemp. (Table III-B)",
    "Public Debt Cash Issues (Table IIIB)",
    "Public Debt Cash Redemp. (Table IIIB)",
    "Transfers from Federal Reserve Account (Table V)",
    "Transfers to Federal Reserve Account (Table V)",
    "Transfers from Depositaries",
    "Transfers to Depositaries",
}
before = len(df)
df = df[~df["transaction_catg"].isin(EXCLUDE_CATS)]
df = df[~df["transaction_catg"].str.contains(r"Table III|Table V\b", na=False, regex=True)]
df = df.dropna(subset=["transaction_today_amt"])
print(f"Filtered: {before:,} -> {len(df):,} records")

# ─── Apply category grouping ──────────────────────────────────────────────
print("\nApplying category groupings...")

# 1) Consolidate "Change in Balance of Uncollected Funds" variants
mask_change = df["transaction_catg"].str.startswith(
    "Change in Balance of Uncollected Funds", na=False
)
n_change = mask_change.sum()
if n_change > 0:
    df.loc[mask_change, "transaction_catg"] = CHANGE_IN_BALANCE_TARGET
    print(f"  Consolidated {n_change:,} 'Change in Balance' rows -> 1 category")

# 2) Resolve chained mappings to their terminal name, so entries like
#    "Corporation Income Taxes" -> "Taxes - Corporate Income" cascade through
#    "Taxes - Corporate Income" -> "Taxes - All FTD" instead of stranding
#    rows under an intermediate name (order-dependent single-pass bug).
def _terminal(name):
    seen = set()
    while name in CATEGORY_MAP and name not in seen:
        seen.add(name)
        name = CATEGORY_MAP[name]
    return name

for old_name in list(CATEGORY_MAP):
    resolved = _terminal(CATEGORY_MAP[old_name])
    if resolved != CATEGORY_MAP[old_name]:
        print(f"  chain resolved: {old_name} -> {CATEGORY_MAP[old_name]} -> {resolved}")
        CATEGORY_MAP[old_name] = resolved

# 3) Apply the main mapping
n_mapped = 0
for old_name, new_name in CATEGORY_MAP.items():
    if old_name == new_name:
        continue
    mask = df["transaction_catg"] == old_name
    count = mask.sum()
    if count > 0:
        df.loc[mask, "transaction_catg"] = new_name
        n_mapped += count
        print(f"  {old_name}  ->  {new_name}  ({count:,} rows)")

print(f"\nTotal rows remapped: {n_mapped:,}")

# ─── Build per-series data (identical to original) ────────────────────────
data = {"withdrawals": {}, "deposits": {}}

for tx_type in ["Withdrawals", "Deposits"]:
    key = "withdrawals" if tx_type == "Withdrawals" else "deposits"
    type_df = df[df["transaction_type"] == tx_type]

    # Daily total (for computing shares later)
    total = type_df.groupby("record_date")["transaction_today_amt"].sum().sort_index()
    data[key]["__TOTAL__"] = {
        "dates": total.index.strftime("%Y-%m-%d").tolist(),
        "values": [round(float(v), 1) for v in total.values],
    }

    # Per category (aggregate per day in case of dupes from merged categories)
    for cat, grp in type_df.groupby("transaction_catg"):
        daily = grp.groupby("record_date")["transaction_today_amt"].sum().sort_index()
        data[key][cat] = {
            "dates": daily.index.strftime("%Y-%m-%d").tolist(),
            "values": [round(float(v), 1) for v in daily.values],
        }

# Metadata
meta = {
    "n_withdrawal_cats": len(data["withdrawals"]) - 1,
    "n_deposit_cats": len(data["deposits"]) - 1,
    "date_range": (
        f"{df['record_date'].min().strftime('%Y-%m-%d')} to "
        f"{df['record_date'].max().strftime('%Y-%m-%d')}"
    ),
    "total_records": len(df),
    "generated": datetime.now().strftime("%Y-%m-%d %H:%M"),
}

output = {"metadata": meta, **data}

print(f"\nWriting {OUT_FILE}...")
with open(OUT_FILE, "w", encoding="utf-8") as f:
    f.write("const DTS_DATA = ")
    json.dump(output, f, separators=(",", ":"))
    f.write(";\n")

size_mb = os.path.getsize(OUT_FILE) / (1024 * 1024)
print(f"Done! {size_mb:.1f} MB")
print(f"  {meta['n_withdrawal_cats']} withdrawal categories")
print(f"  {meta['n_deposit_cats']} deposit categories")
print(f"  {meta['date_range']}")

# ─── Export mapping table as JSON (for the Grouped documentation tab) ─────
MAP_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "category_map.json")
map_export = []
for old_name, new_name in sorted(CATEGORY_MAP.items(), key=lambda x: x[1]):
    if old_name == new_name:
        continue
    map_export.append({"old": old_name, "canonical": new_name})
# Add Change in Balance entry
map_export.append({
    "old": "Change in Balance of Uncollected Funds (closing balance $...)",
    "canonical": CHANGE_IN_BALANCE_TARGET,
})
with open(MAP_FILE, "w", encoding="utf-8") as f:
    json.dump(map_export, f, indent=2)
print(f"  Mapping table written to {MAP_FILE} ({len(map_export)} entries)")
