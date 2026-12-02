"""Step 3 of the pipeline: turn my cleaned monthly file into the CSVs Tableau uses.

The cleaning lives in src/clean.py. This script starts from its output
(data/clean/monthly_index.csv) and only adds the analysis:
zone averages, a 12-month rolling mean, yearly means, the event study and the
before/after comparison against control cities with no clean air zone
(Leeds, Manchester, Leicester), so "ULEZ did this" can be told apart from
"everything got cleaner anyway" (newer cars, COVID lockdowns, weather).

Run from the project folder:
    python src/clean.py
    python src/build_tableau_data.py

Outputs (data/tableau/):
    monthly_zone.csv    one row per zone / pollutant / month
    annual_zone.csv     yearly means per zone, with WHO + UK limits
    event_study.csv     months before/after each launch, London zone vs control
    phase_effects.csv   the headline table: before vs after, vs control
    sites.csv           sensor list with lat/lon for the map
    ulez_phases.csv     the three ULEZ launch dates
"""
import os
import pandas as pd

# ===== SETTINGS =====
LAST_FULL_MONTH = pd.Timestamp("2026-10-01")   # November 2026 isn't finished yet
LAST_FULL_YEAR = 2025                          # 2026 isn't finished yet
WINDOW = 12        # months before / after each launch
EVENT_SPAN = 24    # months either side shown in the event study
# England's national lockdowns: traffic collapsed everywhere, so these months
# are left out of the before/after windows (they'd make ANY policy look amazing)
LOCKDOWN_MONTHS = pd.to_datetime(["2020-03-01", "2020-04-01", "2020-05-01", "2020-06-01",
                                  "2020-11-01", "2021-01-01", "2021-02-01", "2021-03-01"])


# ===== 1. LOAD =====
def load():
    ms = pd.read_csv("data/clean/monthly_index.csv", parse_dates=["month"])
    ms = ms[ms["month"] <= LAST_FULL_MONTH]
    ms = ms[["site_code", "pollutant", "month", "value", "index"]]
    sites = pd.read_csv("data/sites.csv")
    phases = pd.read_csv("data/ulez_phases.csv", parse_dates=["start_date"])
    return ms, sites, phases


# ===== 2. ZONE AVERAGES + CONTROL + ROLLING 12 MONTHS =====
def to_monthly_zone(ms, sites):
    # stick the zone onto every sensor row
    ms = ms.merge(sites[["site_code", "zone"]], on="site_code")

    # one row per zone / pollutant / month
    z = (ms.groupby(["zone", "pollutant", "month"])
           .agg(mean_ugm3=("value", "mean"),
                index_vs_2016_18=("index", "mean"),
                n_sites=("site_code", "nunique"))
           .reset_index())

    # put the control cities' index next to every zone, same pollutant + month
    ctrl = z[z["zone"] == "Control"][["pollutant", "month", "index_vs_2016_18"]]
    ctrl = ctrl.rename(columns={"index_vs_2016_18": "control_index"})
    z = z.merge(ctrl, on=["pollutant", "month"], how="left")

    # > 0 means the London zone fell MORE than the control cities since 2016-18
    z["gap_vs_control"] = z["control_index"] - z["index_vs_2016_18"]

    # 12-month rolling average (needs at least 9 of the 12 months)
    z = z.sort_values(["zone", "pollutant", "month"])
    z["rolling_12m_ugm3"] = (z.groupby(["zone", "pollutant"])["mean_ugm3"]
                              .transform(lambda s: s.rolling(12, min_periods=9).mean()))
    return z


# ===== 3. YEARLY AVERAGES =====
def to_annual(ms, sites):
    ms = ms.merge(sites[["site_code", "zone"]], on="site_code")
    ms["year"] = ms["month"].dt.year
    a = (ms.groupby(["zone", "pollutant", "year"])["value"]
           .mean()
           .reset_index(name="annual_mean_ugm3"))
    a = a[a["year"] <= LAST_FULL_YEAR]
    a["who_2021_limit"] = a["pollutant"].map({"NO2": 10, "PM2.5": 5})
    a["uk_legal_limit"] = a["pollutant"].map({"NO2": 40, "PM2.5": 20})
    return a


# ===== 4. EVENT STUDY: line up the three launches =====
def event_study(mz, phases):
    london = mz[mz["zone"] != "Control"]
    pieces = []
    for _, ph in phases.iterrows():
        launch = ph["start_date"].to_period("M").to_timestamp()   # 8 Apr 2019 -> 1 Apr 2019
        e = london.copy()
        # how many months is each row from the launch? (-1 = month before, 0 = launch month)
        e["months_from_launch"] = ((e["month"].dt.year - launch.year) * 12
                                   + (e["month"].dt.month - launch.month))
        e = e[e["months_from_launch"].between(-EVENT_SPAN, EVENT_SPAN)]
        e["phase"] = ph["phase"]
        e["phase_name"] = ph["phase_name"]
        e["is_target_zone"] = e["zone"] == ph["zone"]
        pieces.append(e)
    e = pd.concat(pieces, ignore_index=True)

    e = e.rename(columns={"index_vs_2016_18": "zone_index"})
    e = e[["phase", "phase_name", "zone", "pollutant", "is_target_zone",
           "months_from_launch", "month", "zone_index", "control_index"]]

    # London zone as a % of the control cities
    e["ratio_vs_control"] = 100 * e["zone_index"] / e["control_index"]

    # re-base so the 12 months before launch average 100 (lockdown months left out)
    pre = e[e["months_from_launch"].between(-WINDOW, -1) & ~e["month"].isin(LOCKDOWN_MONTHS)]
    pre = (pre.groupby(["phase", "zone", "pollutant"])["ratio_vs_control"]
              .mean()
              .reset_index(name="pre"))
    e = e.merge(pre, on=["phase", "zone", "pollutant"], how="left")
    e["relative_index"] = 100 * e["ratio_vs_control"] / e["pre"]
    e = e.drop(columns="pre")

    # 3-month centred rolling average, to calm the month-to-month noise
    e = e.sort_values(["phase", "zone", "pollutant", "months_from_launch"])
    e["relative_index_3m"] = (e.groupby(["phase", "zone", "pollutant"])["relative_index"]
                               .transform(lambda s: s.rolling(3, center=True, min_periods=2).mean()))
    return e


# ===== 5. BEFORE vs AFTER vs CONTROL (difference-in-differences) =====
def phase_effects(mz, phases):
    no_lockdown = mz[~mz["month"].isin(LOCKDOWN_MONTHS)]
    pieces = []
    for _, ph in phases.iterrows():
        launch = ph["start_date"].to_period("M").to_timestamp()
        before_start = launch - pd.DateOffset(months=WINDOW)
        before_end = launch - pd.DateOffset(months=1)
        after_start = launch + pd.DateOffset(months=1)
        after_end = launch + pd.DateOffset(months=WINDOW)

        before = no_lockdown[no_lockdown["month"].between(before_start, before_end)]
        before = (before.groupby(["zone", "pollutant"])
                        .agg(before_ugm3=("mean_ugm3", "mean"),
                             before_index=("index_vs_2016_18", "mean"),
                             months_before=("month", "size"))
                        .reset_index())
        after = no_lockdown[no_lockdown["month"].between(after_start, after_end)]
        after = (after.groupby(["zone", "pollutant"])
                      .agg(after_ugm3=("mean_ugm3", "mean"),
                           after_index=("index_vs_2016_18", "mean"),
                           months_after=("month", "size"))
                      .reset_index())
        p = before.merge(after, on=["zone", "pollutant"])

        # need 8 of the 12 months on each side, after removing lockdowns
        p = p[(p["months_before"] >= 8) & (p["months_after"] >= 8)]

        p["phase"] = ph["phase"]
        p["phase_name"] = ph["phase_name"]
        p["launch_date"] = ph["start_date"].strftime("%Y-%m-%d")
        p["is_target_zone"] = p["zone"] == ph["zone"]
        p["before_window"] = before_start.strftime("%b %Y") + " - " + before_end.strftime("%b %Y")
        p["after_window"] = after_start.strftime("%b %Y") + " - " + after_end.strftime("%b %Y")
        p["months_used"] = (p["months_before"].astype(str) + " before / "
                            + p["months_after"].astype(str) + " after")
        # % change on the indexed series (robust to sensors joining/leaving)
        p["pct_change"] = 100 * (p["after_index"] / p["before_index"] - 1)
        pieces.append(p)
    pe = pd.concat(pieces, ignore_index=True)

    # the control cities' change for the same phase + pollutant, next to every zone
    ctrl = pe[pe["zone"] == "Control"][["phase", "pollutant", "pct_change"]]
    ctrl = ctrl.rename(columns={"pct_change": "control_pct_change"})
    pe = pe.merge(ctrl, on=["phase", "pollutant"], how="left")

    # how much MORE (or less) London changed than the control cities
    pe["extra_change_vs_control_pts"] = pe["pct_change"] - pe["control_pct_change"]

    pe = pe[["phase", "phase_name", "launch_date", "zone", "pollutant", "is_target_zone",
             "before_window", "after_window", "months_used", "before_ugm3", "after_ugm3",
             "pct_change", "control_pct_change", "extra_change_vs_control_pts"]]
    return pe.round(2)


# ===== RUN EVERYTHING + SAVE =====
ms, sites, phases = load()
mz = to_monthly_zone(ms, sites)
an = to_annual(ms, sites)
ev = event_study(mz, phases)
pe = phase_effects(mz, phases)

os.makedirs("data/tableau", exist_ok=True)
# float_format="%.2f" = write every decimal number with 2 decimals
mz.to_csv("data/tableau/monthly_zone.csv", index=False, float_format="%.2f")
an.to_csv("data/tableau/annual_zone.csv", index=False, float_format="%.2f")
ev.to_csv("data/tableau/event_study.csv", index=False, float_format="%.2f")
pe.to_csv("data/tableau/phase_effects.csv", index=False)
sites.to_csv("data/tableau/sites.csv", index=False)
phases.to_csv("data/tableau/ulez_phases.csv", index=False)

print(pe[pe["is_target_zone"]][["phase_name", "pollutant", "pct_change",
                                "control_pct_change", "extra_change_vs_control_pts"]].to_string(index=False))
print("saved ✅")
