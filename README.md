# rideiq · Ride Intelligence: Rapido's playbook on real ride-hailing data

The brief is "What if Rapido hired you as a Data Analyst?" Rapido publishes no trip data, so this dashboard runs the same analysis on the closest real equivalent: every Uber and Lyft trip in New York City, **1 Jul – 30 Sep 2026 (61.6M trips)**, from the NYC Taxi & Limousine Commission. The branding is neutral ("rideiq"). Rapido is the framing, not the data source, and the Recommendations page spells out what transfers to Rapido and what doesn't.

![Home page](docs/images/1_home.png)

## Open it
1. Clone the repo. The aggregated data the dashboard needs (`Data\*.parquet`, about 70 MB) is included.
2. Point the model at your copy of the data: run `python -P scripts\02_build_model.py`, or open the project and set **Transform data → Edit parameters → DataFolder** to `<your clone>\Data\` (keep the trailing backslash).
3. Open `Rapido Ride Intelligence.pbip` in Power BI Desktop and click **Refresh**.

To share it through the Power BI Service, see [PUBLISH.md](PUBLISH.md).

## Screenshots
| | |
|---|---|
| ![Executive Overview](docs/images/2_executive_overview.png) | ![Service & Supply Gaps](docs/images/3_service_supply_gaps.png) |
| ![Driver Plan](docs/images/4_driver_plan.png) | ![Recommendations](docs/images/5_recommendations.png) |

## Pages
| Page | Question it answers |
|---|---|
| Home | What this is, the headline numbers, and why they can be trusted |
| Executive Overview | Demand, service (median and P90 wait), where and when waits are worst |
| Demand Patterns | Hour × weekday heatmap, weekday vs weekend, rain effect per borough with 90% CIs |
| Service & Supply Gaps | Filled NYC zone map, the top 8 red zones, when service breaks (Uber vs Lyft) |
| Pricing & Driver Economics | Uber vs Lyft head to head, pay per trip, premium pricing vs long waits (hourly r) |
| Demand Forecast | Zone × time-band backtest: the 3-week average ships (won validation); ML was slightly better on test |
| Driver Plan | Where extra drivers help, based on a **measured** supply effect, with a best-case bound |
| Business Case | Incentive cost vs fares kept; break-even churn share |
| Recommendations | Five ranked actions (owner, KPI, confidence) and the Rapido-transfer note |
| Method & Data | Definitions, forecast method, supply-effect model, limitations, engineering |
| Zone Deep-dive (drillthrough) | Right-click any zone, then Drill through: hourly profile, wait distribution, destinations |

Every page has a dynamic one-line takeaway and 4 KPIs. The KPIs show context rather than "vs prior 4 weeks" arrows, which mostly reflected seasonality. The Borough, Company and Date filters stay in sync, and Reset clears them. The Effect size toggle (Measured / Best case) is synced across Driver Plan and Business Case. Page names are always visible in the left navigation, and every button and chart carries alt text.

## Key findings
- **Waits:** median 4.5 min, but 1 in 10 riders waits 10+ min. Long waits are worst in Staten Island (17.3%, low volume) and the Bronx (12.9%), and in the early-morning band (13.0%).
- **Supply effect (measured):** holding demand fixed, 10% more driver arrivals cut waits by 1.2% in the busiest quarter of zones but only 0.4% in the most remote quarter (elasticity −0.12 vs −0.04, 90% CIs from a day-clustered bootstrap). This suggests remote red zones are largely structural.
- **Plan:** 10,000 extra driver-hours a week avoid about 1,190 long waits (90% CI 990–1,350). The best-case bound is 6,230. At the measured effect, a $5/h incentive cannot pay back on fares, so the recommendation is a randomised pilot first.
- **Rain:** waits rise 2–4% in all 5 boroughs (significant), while trips move only 1.5–2.8%.
- **Forecast:** all three methods land within 0.7 pp (~11% zone WAPE). Gradient boosting was best on the test weeks (10.4% vs 10.7%, 90% CI 0.05–0.47 pp better). The 3-week same-weekday average ships because it won on the validation weeks, which were set aside to choose the method; it is statistically tied with plain naive.
- **Pricing:** 15% of trips are priced 25%+ above off-peak (Uber 17%, Lyft 12%). Across hours this is only weakly linked to long waits (r = 0.16).

## Honest notes
- TLC publishes **completed trips only**. Cancellations and "no driver found" are invisible, so service quality is measured with the real request-to-pickup wait.
- Service KPIs exclude airport pickups (3.9%, which use dedicated queues) and 30+ min request-to-pickup gaps (0.1%, likely scheduled rides).
- The supply effect is observational and could be biased either way, which is why a randomised pilot is recommended. The plan assumes one extra driver-hour equals one extra driver arrival in a slot.
- The incentive per hour and the churn share are assumptions (sliders). The break-even churn share is derived from the data.

## Rebuild
```powershell
python -P scripts\01_build_data.py   # TLC parquet -> aggregates, driver arrivals, elasticity, forecast, plan, weather
python -P scripts\02_build_model.py  # TMDL model: 21 tables, 168 measures, 5 borough RLS roles; re-points DataFolder
python -P scripts\03_build_report.py # PBIR report: 12 pages, theme, backgrounds incl. the filled zone map
python -P scripts\04_validate.py <json-schemas mirror>  # schema + field-reference checks (0 errors)
```
Requirements: Python 3 with `pandas`, `numpy`, `pyarrow`, `scikit-learn`, `pyshp` and `Pillow` (plus `jsonschema` and `referencing` for the validator), and Power BI Desktop.

**Raw inputs.** Only `01_build_data.py` needs them; the dashboard runs on the aggregated files already in `Data\`.
- **Trips (not included, about 1.5 GB):** download the High Volume For-Hire Vehicle files `fhvhv_tripdata_2026-07.parquet`, `-08` and `-09` from the [NYC TLC Trip Record Data page](https://www.nyc.gov/site/tlc/about/tlc-trip-record-data.page) into `Data\raw\`.
- **Included in `Data\raw\`:** the TLC taxi-zone lookup and boundaries (`taxi_zone_lookup.csv`, `taxi_zones.zip`), and hourly weather for one point per borough from the [Open-Meteo historical weather API](https://open-meteo.com/) (`weather_<Borough>.json`: precipitation, weather code, temperature).

The first run aggregates the trip files into a cache in `Data\raw`, and later runs take a few minutes. If you move the folder, re-run `02_build_model.py`. The scripts for the earlier synthetic-India version are kept in `scripts\legacy_synthetic` (its data is not included).

## Data credits
- Trip records: NYC Taxi & Limousine Commission, TLC Trip Record Data.
- Weather: [Open-Meteo](https://open-meteo.com/), licensed under CC BY 4.0.
- This is an independent portfolio project. It is not affiliated with Rapido, Uber, Lyft or the NYC TLC.
