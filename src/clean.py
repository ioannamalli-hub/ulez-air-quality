import glob
import pandas as pd

# ===== 1. IMPORT + 3a. STACK =====
files = glob.glob("data/raw_tables/*.csv")
hourly = pd.concat([pd.read_csv(f) for f in files], ignore_index=True)

# ===== 2. STANDARDISE types =====
hourly["datetime"] = pd.to_datetime(hourly["datetime"], errors="coerce")
hourly["value"]    = pd.to_numeric(hourly["value"], errors="coerce")
print(hourly.shape)

# ===== 4. DE-DUPLICATION =====
key = ["site_code", "pollutant", "datetime"]          # the grain

# --- A. Measure missing values first ---
print("measuring blanks...")
hourly["blank"] = hourly["value"].isna()
print(hourly.groupby(["source", "pollutant"])["blank"].mean() * 100)

laqn_gaps  = hourly[(hourly["source"] == "LAQN")  & hourly["blank"]][key]
defra_real = hourly[(hourly["source"] == "DEFRA") & ~hourly["blank"]][key]
filled = laqn_gaps.merge(defra_real, on=key, how="inner")
print(len(laqn_gaps), "London Air gaps,", len(filled), "filled by DEFRA")

# --- B. Drop blank rows + helper column ---
hourly = hourly.dropna(subset=["value"]).drop(columns="blank")

# --- C. Check DEFRA is a good replacement (BEFORE dedup) ---
print("validating DEFRA...")
laqn  = hourly[hourly["source"] == "LAQN"]
defra = hourly[hourly["source"] == "DEFRA"]
both  = laqn.merge(defra, on=key, suffixes=("_laqn", "_defra"))
print(len(both), "hours both have")
print(both.groupby("pollutant")[["value_laqn", "value_defra"]].corr())
print((both["value_defra"] - both["value_laqn"]).groupby(both["pollutant"]).mean())

# --- D. Rank -> sort -> keep (London Air wins) ---
print("de-duplicating...")
hourly["priority"] = hourly["source"].map({"LAQN": 1, "DEFRA": 2})
hourly = (hourly.sort_values(key + ["priority"])
                .drop_duplicates(subset=key, keep="first")
                .drop(columns="priority"))
assert hourly.duplicated(key).sum() == 0, "Still duplicates!"
print(hourly.groupby(["source", "pollutant"]).size())

# ===== 3b. JOIN sensor info =====
sites = pd.read_csv("data/sites.csv")
rows_before = len(hourly)
hourly = hourly.merge(sites[["site_code", "site_name", "zone", "site_type", "city"]],
                      on="site_code", how="left")
assert len(hourly) == rows_before, "Join explosion!"
assert hourly["zone"].isna().sum() == 0, "Missing zones!"
print(hourly.shape)
print(hourly.head())

# ===== 5. REBUILDING MISSING DATA =====
# --- A. Count hours per sensor, pollutant, day ---
print("counting hours per day...")
hourly["date"] = hourly["datetime"].dt.date
hours_per_day = (hourly.groupby(["site_code", "pollutant", "date"])
                       .size()
                       .reset_index(name="hours"))

print(hours_per_day["hours"].describe())                          # spread of hours per day
print((hours_per_day["hours"] < 18).mean() * 100, "% of days under 18 hours")
print(hours_per_day.groupby("pollutant")["hours"].apply(lambda s: (s < 18).mean() * 100))
print(hourly.groupby("pollutant")["value"].describe)
neg=hourly[hourly["value"]<0]
print(len(hourly),"negative hours")
print(neg.groupby("pollutant")["value"].describe())

# ===== 4b. FIX NEGATIVES (hourly level) =====
rows_before = len(hourly)
hourly = hourly[hourly["value"] >= -3]                 # drop big negatives
print(rows_before - len(hourly), "big negatives dropped")
hourly.loc[hourly["value"] < 0, "value"] = 0           # small ones become 0
assert (hourly["value"] < 0).sum() == 0, "Negatives left!"

# --- B. Daily averages, valid days only (18+ hours) ---
print("building daily averages...")
daily = (hourly.groupby(["site_code", "pollutant", "date"])
               .agg(value=("value", "mean"),
                    hours=("value", "size"))
               .reset_index())

days_before = len(daily)
daily = daily[daily["hours"] >= 18]
print(days_before - len(daily), "days dropped,", len(daily), "valid days kept")
print(daily.head())





# --- C. Monthly averages, valid months only (20+ valid days) ---
print("building monthly averages...")
daily["month"] = pd.to_datetime(daily["date"]).dt.to_period("M")

monthly = (daily.groupby(["site_code", "pollutant", "month"])
                .agg(value=("value", "mean"),
                     days=("value", "size"))
                .reset_index())

months_before = len(monthly)
monthly = monthly[monthly["days"] >= 20]
print(months_before - len(monthly), "months dropped,", len(monthly), "valid months kept")
print(monthly.head())
print(monthly.groupby("pollutant")["value"].describe())


# ===== 6. NORMALISATION: test two baselines =====
print("normalising...")
monthly["year"] = monthly["month"].dt.year
monthly["moy"]  = monthly["month"].dt.month          # month of year, 1-12
base = monthly[monthly["year"].between(2016, 2018)]  # the "starting weight" years

# --- Method A. Plain: one starting weight per sensor ---
plain = (base.groupby(["site_code", "pollutant"])["value"]
             .mean().reset_index(name="base_plain"))

# --- Method B. Seasonal: one starting weight per sensor AND month of year ---
seasonal = (base.groupby(["site_code", "pollutant", "moy"])["value"]
                .mean().reset_index(name="base_seasonal"))

# --- Stick both baselines onto every month, then divide ---
monthly = monthly.merge(plain, on=["site_code", "pollutant"], how="left")
monthly = monthly.merge(seasonal, on=["site_code", "pollutant", "moy"], how="left")
monthly["index_plain"]    = monthly["value"] / monthly["base_plain"] * 100
monthly["index_seasonal"] = monthly["value"] / monthly["base_seasonal"] * 100
print(monthly[["base_plain", "base_seasonal"]].isna().sum(), "rows with no baseline")

# --- Which is better? In 2016-18 a good index sits flat near 100 ---
check = monthly[monthly["year"].between(2016, 2018)]
print(check.groupby(["pollutant", "moy"])[["index_plain", "index_seasonal"]].mean().round(0))
print(check.groupby("pollutant")[["index_plain", "index_seasonal"]].std())


# --- D. Keep the winner: seasonal index ---
rows_before = len(monthly)
monthly = monthly.dropna(subset=["base_seasonal"])
print(rows_before - len(monthly), "months dropped")
monthly = monthly.drop(columns=["base_plain", "index_plain"]).rename(columns={"index_seasonal": "index", "base_seasonal": "baseline"})
assert monthly["index"].isna().sum() == 0, "Missing index!"
print(monthly.groupby("pollutant")["index"].describe())
print(monthly.head())

# ===== 7. VERIFICATION & ENRICHMENT =====
# --- A. Verify: look at the extremes ---
print("checking extremes...")
print(monthly.sort_values("index").head(10))                  # 10 lowest
print(monthly.sort_values("index", ascending=False).head(10)) # 10 highest

# COVID check: 2020 should dip, then recover
print(monthly.groupby(["pollutant", "year"])["index"].mean().round(1))

# Row count per sensor: any sensor with very few months?
print(monthly.groupby(["site_code", "pollutant"]).size().sort_values().head(10))

# --- B. Drop series too thin to trust (under 24 months) ---
counts = monthly.groupby(["site_code", "pollutant"])["index"].transform("size")
rows_before = len(monthly)
monthly = monthly[counts >= 24]
print(rows_before - len(monthly), "rows dropped (thin series)")

# --- C. Enrich: sensor info + ULEZ phase ---
monthly = monthly.merge(sites[["site_code", "site_name", "zone", "site_type", "city"]],
                        on="site_code", how="left")

phases = pd.read_csv("data/ulez_phases.csv")
phases["start_month"] = pd.to_datetime(phases["start_date"]).dt.to_period("M")
monthly = monthly.merge(phases[["zone", "phase_name", "start_month"]], on="zone", how="left")

monthly["after_ulez"] = monthly["start_month"].notna() & (monthly["month"] >= monthly["start_month"])
print(monthly.groupby(["zone", "after_ulez"])["index"].mean().round(1))

# ===== 8. EXPORT for Tableau =====
import os
os.makedirs("data/clean", exist_ok=True)           # build_tableau_data.py reads this file next

out = monthly.copy()
out["month"] = out["month"].dt.to_timestamp()       # Period → real date Tableau understands
out = out.drop(columns=["start_month"])             # helper column, not needed in Tableau

assert out.duplicated(["site_code", "pollutant", "month"]).sum() == 0, "Duplicate rows!"
out.to_csv("data/clean/monthly_index.csv", index=False)
print(out.shape, "saved ✅")
print(out.dtypes)