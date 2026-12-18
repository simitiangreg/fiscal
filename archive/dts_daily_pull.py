import requests
import pandas as pd
from datetime import datetime, timedelta
import time

"""
Treasury DTS Deposits/Withdrawals Daily Time Series
====================================================
Pulls daily data from Oct 3, 2005 to present.
- Uses 'null' category totals when available (more accurate)
- Falls back to summing individual rows when null totals not present
- Skips weekends/holidays (empty data days)
- Outputs: date, deposits, withdrawals, net_change
"""

url = "https://api.fiscaldata.treasury.gov/services/api/fiscal_service/v1/accounting/dts/deposits_withdrawals_operating_cash"

start_date = datetime(2005, 10, 3)
end_date = datetime.now()

results = []
first_null_date = None

current_date = start_date
while current_date <= end_date:
    date_str = current_date.strftime("%Y-%m-%d")
    
    params = {
        "fields": "record_date,transaction_catg,transaction_type,transaction_today_amt",
        "filter": f"record_date:eq:{date_str}",
        "page[size]": 1000
    }
    
    try:
        r = requests.get(url, params=params)
        r.raise_for_status()
        data = r.json()["data"]
        
        if not data:
            # Empty day (weekend/holiday) - skip
            current_date += timedelta(days=1)
            continue
        
        df_day = pd.DataFrame(data)
        df_day["transaction_today_amt"] = pd.to_numeric(df_day["transaction_today_amt"], errors="coerce")
        
        # Separate deposits and withdrawals
        deposits_df = df_day[df_day["transaction_type"] == "Deposit"]
        withdrawals_df = df_day[df_day["transaction_type"] == "Withdrawal"]
        
        # Check for 'null' category rows (these are the official totals)
        null_deposit = deposits_df[deposits_df["transaction_catg"] == "null"]
        null_withdrawal = withdrawals_df[withdrawals_df["transaction_catg"] == "null"]
        
        has_null_totals = len(null_deposit) > 0 and len(null_withdrawal) > 0
        
        if has_null_totals:
            # Use the null totals (more accurate)
            deposit_total = null_deposit["transaction_today_amt"].sum()
            withdrawal_total = null_withdrawal["transaction_today_amt"].sum()
            
            if first_null_date is None:
                first_null_date = date_str
                print(f"*** First 'null' totals appeared on: {date_str} ***")
        else:
            # Sum all rows manually (no null totals available)
            deposit_total = deposits_df["transaction_today_amt"].sum()
            withdrawal_total = withdrawals_df["transaction_today_amt"].sum()
        
        results.append({
            "date": date_str,
            "deposits": deposit_total,
            "withdrawals": withdrawal_total,
            "net_change": deposit_total - withdrawal_total,
            "used_null_totals": has_null_totals
        })
        
        # Progress update every 250 days
        if len(results) % 250 == 0:
            print(f"Processed {len(results)} days, currently at {date_str}")
        
    except requests.exceptions.RequestException as e:
        print(f"Error on {date_str}: {e}")
        time.sleep(1)  # Wait a bit on error before continuing
    
    current_date += timedelta(days=1)
    
    # Small delay to be nice to the API
    time.sleep(0.05)

# Create final DataFrame
df_final = pd.DataFrame(results)
df_final["date"] = pd.to_datetime(df_final["date"])
df_final = df_final.set_index("date")

# Summary
print("\n" + "="*60)
print("SUMMARY")
print("="*60)
print(f"Total days processed: {len(df_final)}")
print(f"Date range: {df_final.index.min().date()} to {df_final.index.max().date()}")
print(f"First 'null' totals date: {first_null_date}")

# Count how many days used null vs summed
null_count = df_final["used_null_totals"].sum()
sum_count = len(df_final) - null_count
print(f"Days using null totals: {null_count}")
print(f"Days using summed rows: {sum_count}")

# Save to CSV
output_file = "dts_daily_deposits_withdrawals.csv"
df_final.to_csv(output_file)
print(f"\nSaved to {output_file}")

# Display sample
print("\nFirst 10 rows:")
print(df_final.head(10))
print("\nLast 10 rows:")
print(df_final.tail(10))

# Basic stats
print("\n" + "="*60)
print("BASIC STATISTICS (in millions)")
print("="*60)
print(df_final[["deposits", "withdrawals", "net_change"]].describe() / 1_000_000)
