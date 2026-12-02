# The Tableau workbook

`ULEZ.twb` reads the CSVs in `../data/tableau/` (made by `src/build_tableau_data.py`).
Live versions: [Dashboard 1](https://public.tableau.com/app/profile/ioanna.malli4218/viz/ULEZ_17961440187420/Dashboard1) · [Dashboard 2](https://public.tableau.com/app/profile/ioanna.malli4218/viz/ULEZ_17961440187420/Dashboard2)

## Dashboard 1: the big picture

| Sheet | Data | What it shows |
| --- | --- | --- |
| NO2 over time | `monthly_zone.csv` | 12-month rolling NO₂ by zone, a reference line at each ULEZ launch, the UK legal limit (40 µg/m³), control cities in grey |
| Extra NO2 drop vs cities without ULEZ | `phase_effects.csv` (target zone, NO₂) | How much more NO₂ fell in each zone than in the control cities |
| Where the sensors are | `sites.csv` | Map of the 24 sensors, coloured by zone |

## Dashboard 2: did each phase work?

| Sheet | Data | What it shows |
| --- | --- | --- |
| KPI tiles | `phase_effects.csv` (target zone, NO₂) | Extra NO₂ fall vs control cities per phase |
| NO₂ dumbbell | `phase_effects.csv` (target zone, NO₂) | Zone % change vs control cities' % change, 12 months before vs after each launch |
| Event study | `event_study.csv` (target zone, NO₂) | 3-month smoothed London-vs-control index around each launch (month 0), rebased to 100 the year before |
| PM₂.₅ dumbbell | `phase_effects.csv` (target zone, PM₂.₅) | Same as the NO₂ dumbbell: no consistent effect |
