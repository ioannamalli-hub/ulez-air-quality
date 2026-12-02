# Did ULEZ actually work? 🚗💨➡️🌱

London charges older, dirtier cars £12.50 a day to drive in the **ULEZ** (Ultra Low Emission Zone).
It rolled out in three waves, and every wave started a fight online about whether it does anything.

So I pulled **10 years of hourly air pollution data from 24 sensors** (3.1 million readings 🤯)
and checked. No vibes, just data.

> **TL;DR:** Yes for NO₂ (the traffic gas). Every ULEZ phase came with a bigger NO₂ drop than in UK
> cities that *don't* have a clean air zone. PM₂.₅ (tiny particles)? No consistent ULEZ effect, and
> there's a good reason why (keep scrolling).

👉 **Live dashboards on Tableau Public: [1. The big picture](https://public.tableau.com/app/profile/ioanna.malli4218/viz/ULEZ_17961440187420/Dashboard1) · [2. Did each phase work?](https://public.tableau.com/app/profile/ioanna.malli4218/viz/ULEZ_17961440187420/Dashboard2)** 👈

[![ULEZ dashboard](charts/dashboard.png)](https://public.tableau.com/app/profile/ioanna.malli4218/viz/ULEZ_17961440187420/Dashboard1)

---

## The big picture

Central and inner London went from **way over the legal limit** to below it. Between 2016 and 2025, annual NO₂ fell:

| | 2016 | 2025 | change |
|---|---|---|---|
| Central London | 57.6 µg/m³ | 24.2 µg/m³ | **-58%** |
| Inner London | 70.8 µg/m³ | 28.1 µg/m³ | **-60%** |
| Outer London | 33.9 µg/m³ | 20.5 µg/m³ | -40% |
| Control cities (Leeds, Manchester, Leicester) | 36.6 µg/m³ | 21.2 µg/m³ | -42% |

But wait. Air got cleaner in the control cities too (newer cars, electric buses, COVID...). So the real question is
**how much MORE did London improve, right when each phase launched?**

## The ULEZ effect 🎯

For each phase I compared the 12 months before launch with the 12 months after, in the zone that got the
ULEZ, and then took away whatever happened in the control cities over the same months
(a *difference-in-differences*, if you want to sound smart).

| Phase | Launched | NO₂ in the zone | NO₂ in control cities | ULEZ effect |
|---|---|---|---|---|
| 🔵 Central | 8 Apr 2019 | -17.8% | -5.6% | **-12.2 pts** |
| 🟠 Inner (to the North/South Circular) | 25 Oct 2021 | -10.9% | -5.1% | **-5.9 pts** |
| 🟢 London-wide | 29 Aug 2023 | -8.6% | -5.9% | **-2.7 pts** |

What I take from it:

- **Central ULEZ: the biggest effect.** Central London's NO₂ fell almost 18% in the year after launch, about
  12 points more than the control cities. Part of that likely happened before launch day, as drivers and
  businesses swapped their cars ahead of the deadline instead of paying £12.50 a day.
- **Inner ULEZ: a real but smaller effect.** Inner London's NO₂ fell almost 11% in the year after launch,
  about 6 points more than the control cities.
- **London-wide: smaller effect.** Outer London was already pretty clean and most cars there already met
  the standard, so there was less left to fix.
- **Plot twist: PM₂.₅ shows no consistent ULEZ effect.** Central London fell more than the control cities,
  but inner and outer London went the other way, and only 1 to 3 sensors per zone measure it. Tiny particles come from tyres and brakes (electric cars too),
  wood burners, building sites, and pollution that blows in from Europe. A tailpipe rule can't fix most of that.

## How I did it

Same playbook as my uni project on **COVID booster campaigns vs health outcomes in England**
(24COP511 Big Data Analytics & Visualisation), now applied to a new question:

1. **Pin the intervention date** onto the outcome time series (booster rollout → ULEZ launch)
2. **Smooth it** with rolling averages (30-day and 12-month) so weekly noise doesn't fool me
3. **Before vs after** comparison around each date
4. **Line up the launches** (an event study) to see how the gap opens up around each launch month
5. ✨ New this time: a **control group** of cities without a clean air zone, to rule out "everything got better anyway"

Tools: **Python** (pandas) for getting and cleaning the data, **Tableau** for the analysis and dashboard.

### The dashboards

**[Dashboard 1: the big picture](https://public.tableau.com/app/profile/ioanna.malli4218/viz/ULEZ_17961440187420/Dashboard1)** has three parts:

- **The big picture:** a line chart of NO₂ by zone (12-month rolling average), with a line at each ULEZ launch,
  the UK legal limit (40 µg/m³), and the control cities in grey
- **The ULEZ effect:** bars showing how much more NO₂ fell in each zone than in the control cities
  (Central -12.2, Inner -5.9, London-wide -2.7 pts), coloured by zone
- **The sensors:** a map of all 24 sensors, coloured by zone

**[Dashboard 2: did each phase work?](https://public.tableau.com/app/profile/ioanna.malli4218/viz/ULEZ_17961440187420/Dashboard2)** zooms in on the three launches:

- **KPI tiles:** the extra NO₂ fall vs control cities for each phase (-12.2 / -5.9 / -2.7 pts)
- **NO₂ dumbbell:** each zone's % change in the year after launch next to the control cities' change;
  the gap between the two dots is the ULEZ effect (Central -17.8% vs -5.6%)
- **Event study:** the three launches lined up at month 0, London vs control rebased to 100 the year before.
  Honest caveat: it's noisy, Central starts falling just before launch (people swapping cars early),
  and COVID hit London and the control cities differently in 2020, so it's a pattern, not proof
- **PM₂.₅ dumbbell:** no consistent effect (better than control in Central, worse in Inner and London-wide),
  because much PM₂.₅ comes from wood burning, brakes, tyres and air blown in from elsewhere

```
├── data/
│   ├── sites.csv            # 24 sensors: zone, type, lat/lon
│   ├── ulez_phases.csv      # the 3 launch dates
│   ├── clean/               # monthly_index.csv: one row per sensor / pollutant / month (made by clean.py)
│   └── tableau/             # Tableau-ready tables (the dashboard runs on these)
├── src/
│   ├── fetch_data.py          # 1. downloads hourly data from London Air + DEFRA, saves raw tables
│   ├── clean.py               # 2. all the cleaning, with data-quality checks (raw → monthly index)
│   └── build_tableau_data.py  # 3. the analysis on top: zone averages, 12-month rolling mean,
│                              #    yearly means, before/after vs control cities, event study
├── tableau/
│   ├── ULEZ.twb               # the Tableau workbook
│   └── README.md              # what's in the workbook
└── charts/
    └── dashboard.png
```

### Run it yourself

```bash
pip install -r requirements.txt
python src/fetch_data.py          # 1. raw tables, ~30 min the first time (the API is slow, it's cached after)
python src/clean.py               # 2. cleaning, prints every check -> data/clean/monthly_index.csv
python src/build_tableau_data.py  # 3. analysis -> the tables in data/tableau/
```

Then see the live dashboards ([1](https://public.tableau.com/app/profile/ioanna.malli4218/viz/ULEZ_17961440187420/Dashboard1), [2](https://public.tableau.com/app/profile/ioanna.malli4218/viz/ULEZ_17961440187420/Dashboard2)), or open `tableau/ULEZ.twb` in Tableau Desktop / Public. It reads the CSVs in `data/tableau/`; if Tableau can't find them, point it to that folder.

## The data

- **[London Air Quality Network](https://www.londonair.org.uk/)** (Imperial College London): hourly NO₂ and PM₂.₅ for 19 London sensors, via their API
- **[DEFRA UK-AIR](https://uk-air.defra.gov.uk/)** (the AURN network): the 5 control-city sensors, plus filling gaps in London sensors that are in both networks
- ULEZ dates from [Transport for London](https://tfl.gov.uk/modes/driving/ultra-low-emission-zone)
- Data runs January 2016 to October 2026

### Data cleaning choices

- A day only counts if it has at least 18 of 24 hours (the 75% rule UK air quality reports use), and a month needs 20 good days
- Each sensor is indexed to its own 2016–2018 average **for the same calendar month** (every January vs the 2016–18 Januaries, and so on) before averaging a zone. That way sensors joining or dropping out don't fake a trend, and winter vs summer doesn't look like a policy effect
- A sensor needs at least 24 indexed months to be used (this drops Victoria Park NO₂, which has only 17)
- Negative readings: the 319 below −3 µg/m³ were dropped as broken, the ~4,600 between −3 and 0 (sensor noise around zero) were set to 0
- **COVID lockdown months are left out** of the before/after windows. Traffic disappeared everywhere then, which would make any policy look amazing
- Zones are where each sensor sits (central = Congestion Charge zone, inner = inside the North/South Circular, outer = the rest)

### Things to keep in mind 🧐

- This is correlation with a control group, not a lab experiment. Weather, bus fleet upgrades and other London-only
  policies (like Low Emission Bus Zones) happen at the same time. One hint of that: inner London also improved a lot
  when only *central* ULEZ launched (-13.8 pts vs the control cities, with no ULEZ of its own yet), so not all of London's
  drop is down to the zone you're standing in.
- Leeds, Manchester and Leicester were picked because they never brought in a charging clean air zone. They're not perfect twins of London.
- Only a few sensors measure PM₂.₅ (1 to 3 per zone), so the PM₂.₅ numbers are shakier than the NO₂ ones.
- **What the research says:** [Ma, Graham & Stettler (2021)](https://iopscience.iop.org/article/10.1088/1748-9326/ac30c1), *Environmental Research Letters* 16, 124001,
  used weather-normalised data and a stricter method (regression discontinuity in time) and found the central ULEZ cut NO₂ by
  **less than 3%** on its own, with no clear effect on PM₂.₅. My before/after-vs-control numbers are bigger because they also pick up
  everything else that changed in London around each launch, so read them as an upper bound on the ULEZ effect.

---

*Data © London Air Quality Network / Imperial College London and © Crown copyright, DEFRA, via uk-air.defra.gov.uk, licensed under the [Open Government Licence v3.0](https://www.nationalarchives.gov.uk/doc/open-government-licence/version/3/).*
