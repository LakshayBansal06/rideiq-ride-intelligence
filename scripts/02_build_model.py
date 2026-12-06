"""
Builds the TMDL semantic model for "Ride Intelligence" v3 (real NYC TLC Uber/Lyft data).
Re-run this script after moving the project folder: it re-points the DataFolder parameter to <root>/Data.
Output: <root>/Rapido Ride Intelligence.SemanticModel/
"""
import json
import shutil
import uuid
from pathlib import Path
from textwrap import dedent

ROOT = Path(__file__).resolve().parents[1]
NAME = "Rapido Ride Intelligence"
SM = ROOT / f"{NAME}.SemanticModel"
DEF = SM / "definition"
DATA_FOLDER = str(ROOT / "Data") + "\\"
NS = uuid.UUID("6f1c8f1e-55a1-4c3e-9a5e-2b7f0b1d0c11")
T = "\t"
CARD = json.loads((ROOT / "Data" / "model_card.json").read_text())
SCHED, LONG = 30, 10


def tag(*parts): return str(uuid.uuid5(NS, "|".join(parts)))


def q(name):
    if all(c.isalnum() or c == "_" for c in name) and not name[0].isdigit():
        return name
    return "'" + name.replace("'", "''") + "'"


def col(table, name, dtype, *, fmt=None, hidden=False, summarize="none", sort_by=None, category=None, key=False,
        calc=False, source=None):
    out = [f"{T}column {q(name)}", f"{T*2}dataType: {dtype}"]
    if fmt:
        out.append(f"{T*2}formatString: {fmt}")
    if hidden:
        out.append(f"{T*2}isHidden")
    if key:
        out.append(f"{T*2}isKey")
    out.append(f"{T*2}lineageTag: {tag(table, 'col', name)}")
    if category:
        out.append(f"{T*2}dataCategory: {category}")
    out.append(f"{T*2}summarizeBy: {summarize}")
    out += ([f"{T*2}isNameInferred", f"{T*2}sourceColumn: [{source or name}]"] if calc else [f"{T*2}sourceColumn: {source or name}"])
    if sort_by:
        out.append(f"{T*2}sortByColumn: {q(sort_by)}")
    out += ["", f"{T*2}annotation SummarizationSetBy = Automatic"]
    return "\n".join(out) + "\n"


def partition(table, kind, code):
    body = dedent(code).strip("\n").split("\n")
    return "\n".join([f"{T}partition {q(table)} = {kind}", f"{T*2}mode: import", f"{T*2}source ="] +
                     [f"{T*4}{l}" if l.strip() else "" for l in body]) + "\n"


MT = {"date": ("type date", "dateTime"), "int": ("Int64.Type", "int64"), "num": ("type number", "double"),
      "text": ("type text", "string")}


def pq_m(file, cols, extra=",\n        Result = Typed"):
    types = ", ".join(f'{{"{c}", {MT[t][0]}}}' for c, t in cols)
    names = ", ".join(f'"{c}"' for c, _ in cols)
    return f"""
    let
        Source = Parquet.Document(File.Contents(DataFolder & "{file}")),
        Selected = Table.SelectColumns(Source, {{{names}}}),
        Typed = Table.TransformColumnTypes(Selected, {{{types}}}, "en-US"){extra}
    in
        Result
    """


MEASURES = []
def M(name, expr, fmt=None, folder=None, desc=None):
    MEASURES.append((name, dedent(expr).strip("\n"), fmt, folder, desc))


INT, PCT, USD, USD2 = "#,0", "0.0%", "$#,0", "$#,0.00"
MIN = r"0.0 \m\i\n"
DELTA = "+0.0%;-0.0%;0.0%"
MILL = r"#,0.0\M"
THOU = r"#,0.0\K"
WM = lambda a, b: " + ".join(f"SUM ( ZoneHour[WM{k}] )" for k in range(a, b))

# ============================================================================ DEMAND
F = "1. Demand"
M("Trips", "SUM ( ZoneHour[Trips] )", INT, F, "All completed Uber/Lyft trips (TLC publishes completed trips only)")
M("Trips (M)", "DIVIDE ( [Trips], 1000000 )", MILL, F)
M("Trips (K)", "DIVIDE ( [Trips], 1000 )", THOU, F)
M("Trips (Text)", """
    VAR _v = [Trips]
    RETURN IF ( _v >= 1000000, FORMAT ( _v / 1000000, "0.0" ) & "M", IF ( _v >= 1000, FORMAT ( _v / 1000, "0.0" ) & "K", FORMAT ( _v, "0" ) ) )""", None, F)
M("Days in Period", "DISTINCTCOUNT ( ZoneHour[Date] )", INT, F)
M("Avg Daily Trips", "DIVIDE ( [Trips], [Days in Period] )", INT, F)
M("Avg Trips per Day", "DIVIDE ( [Trips], DISTINCTCOUNT ( ZoneHour[Date] ) )", INT, F)
M("Peak Hour", "FORMAT ( TIME ( MAXX ( TOPN ( 1, VALUES ( 'Hour'[Hour] ), [Trips], DESC ), 'Hour'[Hour] ), 0, 0 ), \"h AM/PM\" )", None, F)
M("Peak Hour Share", """
    VAR _top = TOPN ( 1, VALUES ( 'Hour'[Hour] ), [Trips], DESC )
    RETURN DIVIDE ( CALCULATE ( [Trips], _top ), [Trips] )""", PCT, F)
M("Weekend Share", "DIVIDE ( CALCULATE ( [Trips], 'Date'[DayType] = \"Weekend\" ), [Trips] )", PCT, F)
M("Airport Trip %", "DIVIDE ( SUM ( ZoneHour[AirportTrips] ), [Trips] )", PCT, F)
M("Shared Ride %", "DIVIDE ( SUM ( ZoneHour[Shared] ), [Trips] )", PCT, F)
M("Company Share", "DIVIDE ( [Trips], CALCULATE ( [Trips], REMOVEFILTERS ( ZoneHour[Company] ) ) )", PCT, F)
M("Trips Context", 'FORMAT ( [Avg Daily Trips], "#,0" ) & " trips a day"', None, F)
M("Daily Trips Context", """
    VAR _wd = CALCULATE ( [Avg Daily Trips], 'Date'[DayType] = "Weekday" )
    VAR _we = CALCULATE ( [Avg Daily Trips], 'Date'[DayType] = "Weekend" )
    RETURN "weekday " & FORMAT ( _wd / 1000, "0" ) & "K · weekend " & FORMAT ( _we / 1000, "0" ) & "K a day\"""", None, F)

# ============================================================================ SERVICE (clean trips)
F = "2. Service (clean trips)"
M("Clean Trips", "SUM ( ZoneHour[CleanTrips] )", INT, F,
  "Trips used for service metrics: excludes airport pickups and 30+ min request-to-pickup gaps (likely scheduled)")
M("Excluded Share", "1 - DIVIDE ( [Clean Trips], [Trips] )", PCT, F)
M("Excluded Label", 'FORMAT ( [Excluded Share], "0.0%" ) & " of trips excluded (airports " & FORMAT ( DIVIDE ( SUM ( ZoneHour[AirportTrips] ), [Trips] ), "0.0%" ) & ", likely scheduled " & FORMAT ( DIVIDE ( SUM ( ZoneHour[ScheduledTrips] ), [Trips] ), "0.0%" ) & ")"',
  None, F)
M("Avg Wait", "DIVIDE ( SUM ( ZoneHour[WaitMinClean] ), [Clean Trips] )", MIN, F)
M("Long Waits", WM(LONG, SCHED), INT, F, "Clean trips that waited 10+ minutes from request to pickup")
M("Long Wait %", "DIVIDE ( [Long Waits], [Clean Trips] )", PCT, F)
M("Fast Pickup %", f"DIVIDE ( {WM(0, 5)}, [Clean Trips] )", PCT, F, "Clean trips picked up within 5 minutes")
M("Bucket Trips", "SWITCH ( SELECTEDVALUE ( 'Wait Minute'[Minute] ), " +
  ", ".join(f"{k}, SUM ( ZoneHour[WM{k}] )" for k in range(SCHED)) + " )", INT, F)


def pct_wait(p):
    return f"""
    VAR _target = {p} * [Clean Trips]
    VAR _t = ADDCOLUMNS ( ALL ( 'Wait Minute'[Minute] ), "@c", [Bucket Trips] )
    VAR _t2 = ADDCOLUMNS ( _t, "@cum", SUMX ( FILTER ( _t, 'Wait Minute'[Minute] <= EARLIER ( 'Wait Minute'[Minute] ) ), [@c] ) )
    VAR _k = MINX ( FILTER ( _t2, [@cum] >= _target ), 'Wait Minute'[Minute] )
    VAR _before = SUMX ( FILTER ( _t2, 'Wait Minute'[Minute] < _k ), [@c] )
    VAR _in = MAXX ( FILTER ( _t2, 'Wait Minute'[Minute] = _k ), [@c] )
    RETURN IF ( [Clean Trips] > 0, _k + DIVIDE ( _target - _before, _in ) )"""


M("Median Wait", pct_wait(0.5), MIN, F, "50th percentile request-to-pickup wait, clean trips (interpolated within 1-min buckets)")
M("P90 Wait", pct_wait(0.9), MIN, F, "90th percentile request-to-pickup wait, clean trips")
M("Median Context", '"average " & FORMAT ( [Avg Wait], "0.0" ) & " min · " & FORMAT ( [Fast Pickup %], "0%" ) & " picked up in under 5"', None, F)
M("Long Wait Context", 'FORMAT ( [Long Waits] / 1000000, "0.0" ) & "M clean trips waited 10+ min"', None, F)
M("Hour Wait Color", """
    VAR _r = DIVIDE ( [Long Wait %], CALCULATE ( [Long Wait %], REMOVEFILTERS ( 'Hour' ) ) )
    RETURN SWITCH ( TRUE (), ISBLANK ( _r ), "#5B6170", _r >= 1.3, "#FF5C7A", _r >= 1.1, "#FFB020", "#2DD4BF" )""", None, F,
  "Colour of an hour by its 10+ min share vs the all-day share: red 30%+ above, amber 10%+ above")
M("Network Long Wait %", "CALCULATE ( [Long Wait %], REMOVEFILTERS ( Zone ), REMOVEFILTERS ( Borough ) )", PCT, F)
M("Long Wait vs Network", "DIVIDE ( [Long Wait %], [Network Long Wait %] )", "0.00x", F)
M("Gap Color", """
    VAR _r = [Long Wait vs Network]
    RETURN SWITCH ( TRUE (), ISBLANK ( _r ), "#5B6170", _r >= 2, "#FF5C7A", _r >= 1.3, "#FFB020", "#2DD4BF" )""", None, F)
M("Red Zones", f"COUNTROWS ( FILTER ( VALUES ( Zone[ZoneID] ), [Clean Trips] >= 1000 && [Long Wait vs Network] >= 2 ) )", "0", F,
  "Non-airport zones with 1,000+ clean trips and a long-wait rate at least 2x the network")
M("Zones Served", "COUNTROWS ( FILTER ( VALUES ( Zone[ZoneID] ), [Clean Trips] >= 1000 ) )", "0", F)
M("Red Zones Label", '"of " & FORMAT ( [Zones Served], "0" ) & " busy zones · 2x+ network"', None, F)
M("Top 8 Long Wait", """
    VAR _rk = RANKX ( FILTER ( ALLSELECTED ( Zone[Zone] ), [Clean Trips] >= 1000 ), [Long Wait %], , DESC )
    RETURN IF ( [Clean Trips] >= 1000 && _rk <= 8, [Long Wait %] )""", PCT, F)
M("Borough Long Wait %", "IF ( [Trips] >= 0.01 * CALCULATE ( [Trips], REMOVEFILTERS ( Borough ) ), [Long Wait %] )", PCT, F)
M("Map X", "AVERAGE ( Zone[MapX] )", "#,0", F)
M("Map Y", "AVERAGE ( Zone[MapY] )", "#,0", F)
M("Wait Band Trips", """
    SWITCH (
        SELECTEDVALUE ( 'Wait Band'[Order] ),
        1, """ + WM(0, 3) + """,
        2, """ + WM(3, 5) + """,
        3, """ + WM(5, 10) + """,
        4, """ + WM(10, 15) + """,
        5, """ + WM(15, 30) + """
    )""", INT, F)
M("Wait Band Share", "DIVIDE ( [Wait Band Trips], [Clean Trips] )", PCT, F)
M("Wait Band Color", "IF ( SELECTEDVALUE ( 'Wait Band'[Order] ) >= 4, \"#FF5C7A\", IF ( SELECTEDVALUE ( 'Wait Band'[Order] ) = 3, \"#FFB020\", \"#2DD4BF\" ) )", None, F)

# ============================================================================ PRICING & DRIVERS
F = "3. Pricing & drivers"
M("Base Fare", "SUM ( ZoneHour[BaseFare] )", USD, F)
M("Rider Spend", "SUM ( ZoneHour[RiderFare] )", USD, F, "Base fare + tolls, taxes, congestion and airport fees (excl. tips)")
M("Price Index", "DIVIDE ( SUM ( ZoneHour[BaseFarePI] ), SUM ( ZoneHour[ExpectedFarePI] ) )", "0.00", F,
  "Base fare / fare predicted by a per-month weekday 10am-2pm quadratic fare model (non-airport, non-shared trips)")
M("Premium Trip %", "DIVIDE ( SUM ( ZoneHour[PremiumTrips] ), SUM ( ZoneHour[PriceTrips] ) )", PCT, F,
  "Share of priced trips charged 25%+ above the off-peak expected fare")
M("Avg Rider Fare", "DIVIDE ( [Rider Spend], [Trips] )", USD2, F)
M("Driver Pay", "SUM ( ZoneHour[DriverPay] )", USD, F)
M("Tips", "SUM ( ZoneHour[Tips] )", USD, F)
M("Driver Pay Share", "DIVIDE ( [Driver Pay], [Base Fare] )", PCT, F)
M("Platform Margin", "DIVIDE ( [Base Fare] - [Driver Pay], [Base Fare] )", PCT, F)
M("Tip Rate", "DIVIDE ( [Tips], [Base Fare] )", PCT, F)
M("Pay per On-trip Hour", "DIVIDE ( [Driver Pay] + [Tips], SUM ( ZoneHour[TripSec] ) / 3600 )", USD2, F,
  "Pay + tips per hour WITH a passenger. Excludes idle time and driving to pickups, so true hourly earnings are lower")
M("Avg Trip Minutes", "DIVIDE ( SUM ( ZoneHour[TripSec] ) / 60, [Trips] )", "0.0", F)
M("Driver Pay per Trip", "DIVIDE ( [Driver Pay], [Trips] )", USD2, F, "Driver pay (excl. tips) per completed trip")
M("Pay per Trip Context", 'FORMAT ( [Driver Pay Share], "0%" ) & " of the base fare · tips add " & FORMAT ( DIVIDE ( [Tips], [Trips] ), "$0.00" )', None, F)
M("Premium Context", '"of priced trips · Uber " & FORMAT ( CALCULATE ( [Premium Trip %], ZoneHour[Company] = "Uber" ), "0%" ) & ", Lyft " & FORMAT ( CALCULATE ( [Premium Trip %], ZoneHour[Company] = "Lyft" ), "0%" )', None, F)
M("Margin Context", '"of the base fare kept by the platform"', None, F)
M("Spend Context", '"average fare " & FORMAT ( [Avg Rider Fare], "$0.00" ) & " incl. fees"', None, F)
M("Corr Context", '"24 hours · 10+ min share vs premium share"', None, F)
M("Price Wait Corr", """
    VAR _t = ADDCOLUMNS ( VALUES ( 'Hour'[Hour] ), "@x", [Long Wait %], "@y", [Premium Trip %] )
    VAR _mx = AVERAGEX ( _t, [@x] )
    VAR _my = AVERAGEX ( _t, [@y] )
    VAR _cov = SUMX ( _t, ( [@x] - _mx ) * ( [@y] - _my ) )
    VAR _sx = SQRT ( SUMX ( _t, ( [@x] - _mx ) ^ 2 ) )
    VAR _sy = SQRT ( SUMX ( _t, ( [@y] - _my ) ^ 2 ) )
    RETURN DIVIDE ( _cov, _sx * _sy )""", "0.00", F, "Pearson r across the 24 hours of the day: 10+ min share vs share of trips priced 25%+ above off-peak")
M("Price Wait Subtitle", """
    VAR _r = [Price Wait Corr]
    VAR _w = SWITCH ( TRUE (), ABS ( _r ) >= 0.7, "strong", ABS ( _r ) >= 0.4, "moderate", "weak" )
    RETURN "Each dot = one hour of the day · r = " & FORMAT ( _r, "0.00" ) & " (" & _w & IF ( _r >= 0, " positive", " negative" ) & ") · correlation, not cause\"""", None, F)
for m in ["Rider Spend", "Driver Pay"]:
    M(f"{m} (Text)", f"""
    VAR _v = [{m}]
    RETURN SWITCH ( TRUE (), _v >= 1000000000, FORMAT ( _v / 1000000000, "$0.00" ) & "B", _v >= 1000000, FORMAT ( _v / 1000000, "$0.0" ) & "M", FORMAT ( _v / 1000, "$0.0" ) & "K" )""",
      None, "3. Pricing & drivers\\Display")

# ============================================================================ WEATHER
F = "4. Weather"
M("Weather Effect", "SELECTEDVALUE ( WeatherEffect[Effect] )", DELTA, F)
M("Weather CI", 'FORMAT ( SELECTEDVALUE ( WeatherEffect[Lo] ), "+0%;-0%" ) & " to " & FORMAT ( SELECTEDVALUE ( WeatherEffect[Hi] ), "+0%;-0%" )', None, F)
M("Weather Effect Color", 'IF ( SELECTEDVALUE ( WeatherEffect[Significant] ) = "Yes", "#FFC72C", "#7A8193" )', None, F)
M("Rain Effect Waits", 'CALCULATE ( SELECTEDVALUE ( WeatherEffect[Effect] ), WeatherEffect[Metric] = "Avg clean wait" )', DELTA, F)
M("Rain Effect Trips", 'CALCULATE ( SELECTEDVALUE ( WeatherEffect[Effect] ), WeatherEffect[Metric] = "Trips" )', DELTA, F)
M("Rain Waits Color", 'IF ( CALCULATE ( SELECTEDVALUE ( WeatherEffect[Significant] ), WeatherEffect[Metric] = "Avg clean wait" ) = "Yes", "#FFC72C", "#4B5368" )', None, F)
M("Rain Trips Color", 'IF ( CALCULATE ( SELECTEDVALUE ( WeatherEffect[Significant] ), WeatherEffect[Metric] = "Trips" ) = "Yes", "#2DD4BF", "#4B5368" )', None, F)
M("Rain Waits CI", 'CALCULATE ( FORMAT ( SELECTEDVALUE ( WeatherEffect[Lo] ), "+0.0%;-0.0%" ) & " to " & FORMAT ( SELECTEDVALUE ( WeatherEffect[Hi] ), "+0.0%;-0.0%" ), WeatherEffect[Metric] = "Avg clean wait" )', None, F)
M("Rain Trips CI", 'CALCULATE ( FORMAT ( SELECTEDVALUE ( WeatherEffect[Lo] ), "+0.0%;-0.0%" ) & " to " & FORMAT ( SELECTEDVALUE ( WeatherEffect[Hi] ), "+0.0%;-0.0%" ), WeatherEffect[Metric] = "Trips" )', None, F)
M("Rain Wait Effect (NYC)", """
    VAR _t = FILTER ( WeatherEffect, WeatherEffect[Metric] = "Avg clean wait" )
    RETURN DIVIDE ( SUMX ( _t, WeatherEffect[Effect] * WeatherEffect[WetHours] ), SUMX ( _t, WeatherEffect[WetHours] ) )""", DELTA, F)
M("Rain Trips Effect (NYC)", """
    VAR _t = FILTER ( WeatherEffect, WeatherEffect[Metric] = "Trips" )
    RETURN DIVIDE ( SUMX ( _t, WeatherEffect[Effect] * WeatherEffect[WetHours] ), SUMX ( _t, WeatherEffect[WetHours] ) )""", DELTA, F)
M("Rain Label", """
    VAR _sig = CALCULATE ( COUNTROWS ( WeatherEffect ), WeatherEffect[Metric] = "Avg clean wait", WeatherEffect[Significant] = "Yes" )
    RETURN "waits · significant in " & _sig & " of 5 boroughs\"""", None, F)

# ============================================================================ FORECAST
F = "5. Forecast"
M("Actual Trips (Fcst)", "SUM ( Forecast[Trips] )", INT, F)
M("Model Forecast", "SUM ( Forecast[Model] )", INT, F, f"Selected method: {CARD['selected']}")
M("ML Forecast", "SUM ( Forecast[ML] )", INT, F, "Challenger: gradient boosting")
M("Naive Forecast", "SUM ( Forecast[Naive] )", INT, F, "Baseline: same weekday last week")
M("Forecast Lower", "SUM ( Forecast[Lower] )", INT, F)
M("Forecast Upper", "SUM ( Forecast[Upper] )", INT, F)
for nm, colname in [("Model", "Model"), ("ML", "ML"), ("Naive", "Naive")]:
    M(f"{nm} WAPE (borough-day)", f"""
    VAR _t = FILTER ( Forecast, Forecast[Type] = "Backtest" && NOT ISBLANK ( Forecast[{colname}] ) )
    RETURN DIVIDE ( SUMX ( _t, ABS ( Forecast[Trips] - Forecast[{colname}] ) ), SUMX ( _t, Forecast[Trips] ) )""", PCT, F)
M("Zone WAPE Shipped (test)", f"{CARD['test_wape_selected']}", PCT, F, "Zone x band x day WAPE on the 2 held-out test weeks (Python backtest)")
M("Zone WAPE ML (test)", f"{CARD['test_wape_ml']}", PCT, F)
M("Zone WAPE Naive (test)", f"{CARD['test_wape_naive']}", PCT, F)
lo, hi = CARD["diff_vs_naive_ci90"]
lo2, hi2 = CARD["diff_vs_ml_ci90"]
d_naive = (CARD["test_wape_selected"] - CARD["test_wape_naive"]) * 100
d_ml = (CARD["test_wape_selected"] - CARD["test_wape_ml"]) * 100
M("Shipped Method Label", '"3-week weekday average (validated)"', None, F)
M("Diff vs Naive", f'"{d_naive:+.1f} pp"', None, F, "Shipped minus plain-naive test WAPE (negative = shipped is better)")
M("Shipped vs Naive Label", f'"90% CI {lo*100:+.1f} to {hi*100:+.1f} pp · not significant"', None, F)
M("Diff vs ML", f'"{-d_ml:+.1f} pp"', None, F, "ML minus shipped test WAPE (negative = ML is better)")
M("ML Label", f'"better on test (90% CI {lo2*100:.1f}–{hi2*100:.1f} pp)"', None, F)
M("P90 Error Label", f'"borough-day APE: median {CARD["borough_day_ape_p50"]*100:.1f}%, P90 {CARD["borough_day_ape_p90"]*100:.1f}%"', None, F)
M("Next 7 Days Forecast", 'CALCULATE ( [Model Forecast], Forecast[Type] = "Forecast" )', INT, F)
M("Next 7 Days (Text)", 'FORMAT ( [Next 7 Days Forecast] / 1000000, "0.00" ) & "M"', None, F)
M("Last 7 Days Trips", """
    VAR _end = CALCULATE ( MAX ( ZoneHour[Date] ), REMOVEFILTERS ( 'Date' ) )
    RETURN CALCULATE ( [Trips], DATESBETWEEN ( 'Date'[Date], _end - 6, _end ), Zone[IsAirport] = "Non-airport" )""", INT, F)
M("Forecast Growth Label", """
    VAR _g = DIVIDE ( [Next 7 Days Forecast], [Last 7 Days Trips] ) - 1
    RETURN IF ( ABS ( _g ) < 0.002, "≈ last week's weekday pattern", IF ( _g >= 0, "▲ ", "▼ " ) & FORMAT ( ABS ( _g ), "0.0%" ) & " vs last 7 days (non-airport)" )""",
  None, F)
M("Forecast Grid", 'DIVIDE ( CALCULATE ( [Model Forecast], Forecast[Type] = "Forecast" ), 1000 )', THOU, F)
M("Forecast Chart Title", '"Borough daily trips · 4 weekly backtests + next 7 days · shipped vs gradient boosting"', None, F)

# ============================================================================ PLAN & SCENARIO (assumptions = sliders)
F = "6. Plan & scenario"
M("Budget Hours", "SELECTEDVALUE ( Budget[Hours], 10000 )", INT, F, "ASSUMPTION (slider): extra driver-hours per week")
M("Cost per Driver Hour", "SELECTEDVALUE ( 'Hourly Cost'[Cost], 5 )", USD, F, "ASSUMPTION (slider): incentive the platform pays on top of fares for one positioned driver-hour")
M("Loss Share", "SELECTEDVALUE ( 'Loss Share'[Share], 0.15 )", "0%", F,
  "ASSUMPTION (slider): share of riders facing a 10+ min wait who are lost to a competitor or cancel")
EL = CARD["elasticity"]
PS = CARD["plan"]
M("Effect Mode", "SELECTEDVALUE ( Effect[Order], 1 )", "0", F, "1 = measured supply elasticity, 2 = best case (every positioned driver serves at-risk riders)")
M("At-risk Trips (7d)", "CALCULATE ( SUM ( Plan[TripsAtRisk7d] ), Plan[InPlan] = 1 )", INT, F,
  "Next-week forecast trips x recent 28-day 10+ min share, in slots above the volume floor (non-airport)")
M("Structural At-risk (7d)", "CALCULATE ( SUM ( Plan[TripsAtRisk7d] ), Plan[InPlan] = 0 )", INT, F,
  "At-risk trips in low-volume slots below the floor: a coverage-policy question, not a staffing one")
M("Structural Slots", "CALCULATE ( COUNTROWS ( Plan ), Plan[InPlan] = 0, Plan[LongWaitRate] >= 0.2 )", "0", F)
M("Rescued Measured", "VAR _b = [Budget Hours] RETURN CALCULATE ( SUM ( PlanStep[Rescued] ), PlanStep[CumHours] <= _b )", INT, F)
M("Rescued Lo", "VAR _b = [Budget Hours] RETURN CALCULATE ( SUM ( PlanStep[RescuedLo] ), PlanStep[CumHours] <= _b )", INT, F)
M("Rescued Hi", "VAR _b = [Budget Hours] RETURN CALCULATE ( SUM ( PlanStep[RescuedHi] ), PlanStep[CumHours] <= _b )", INT, F)
M("Rescued Best", "VAR _b = [Budget Hours] RETURN CALCULATE ( SUM ( PlanStep[RescuedBest] ), PlanStep[CumHours] <= _b )", INT, F)
M("Rescued Trips (7d)", "IF ( [Effect Mode] = 2, [Rescued Best], [Rescued Measured] )", INT, F,
  "Long waits avoided per week by the selected budget: measured elasticity, or the best-case bound")
M("Coverage", "DIVIDE ( [Rescued Trips (7d)], [At-risk Trips (7d)] )", PCT, F)
M("Slots in Budget", "VAR _b = [Budget Hours] RETURN CALCULATE ( DISTINCTCOUNT ( PlanStep[SlotKey] ), PlanStep[CumHours] <= _b )", "#,0", F)
M("Zones in Budget", "VAR _b = [Budget Hours] RETURN CALCULATE ( DISTINCTCOUNT ( PlanStep[ZoneID] ), PlanStep[CumHours] <= _b )", "#,0", F)
M("Hours Used", "VAR _b = [Budget Hours] RETURN CALCULATE ( SUM ( PlanStep[Hours] ), PlanStep[CumHours] <= _b )", INT, F)
M("Weekly Cost", "[Hours Used] * [Cost per Driver Hour]", USD, F)
M("Avg Plan Fare", "CALCULATE ( DIVIDE ( SUMX ( Plan, Plan[AvgFare] * Plan[TripsAtRisk7d] ), SUM ( Plan[TripsAtRisk7d] ) ), Plan[InPlan] = 1 )", USD2, F)
M("Revenue Protected", "[Rescued Trips (7d)] * [Loss Share] * [Avg Plan Fare]", USD, F)
M("Revenue Range Label", '"net " & FORMAT ( [Rescued Trips (7d)] * 0.05 * [Avg Plan Fare] - [Weekly Cost], "$#,0;-$#,0" ) & " to " & FORMAT ( [Rescued Trips (7d)] * 0.40 * [Avg Plan Fare] - [Weekly Cost], "$#,0;-$#,0" ) & " at 5–40% churn"', None, F)
M("Break-even Loss Share", "DIVIDE ( [Weekly Cost], [Rescued Trips (7d)] * [Avg Plan Fare] )", "0.0%", F,
  "Share of long-wait riders who must otherwise be lost for the budget to pay for itself (assumption-free)")
M("Break-even Label", """
    VAR _b = [Break-even Loss Share]
    RETURN IF ( _b > 1, "above 100%: cannot pay back on fares", "pays back at " & FORMAT ( _b, "0%" ) & "+ churn" )""", None, F)
M("Break-even Display", """
    VAR _b = [Break-even Loss Share]
    RETURN IF ( ISBLANK ( _b ), "–", IF ( _b > 1, ">100%", FORMAT ( _b, "0%" ) ) )""", None, F)
M("Net Weekly Value", "[Revenue Protected] - [Weekly Cost]", "$#,0;-$#,0", F)
M("Net Color", 'IF ( [Net Weekly Value] >= 0, "#34D399", "#FF5C7A" )', None, F)
M("Cost Label", 'FORMAT ( [Hours Used], "#,0" ) & " h × " & FORMAT ( [Cost per Driver Hour], "$0" ) & "/h incentive"', None, F)
M("Rescued Label", """
    IF ( [Effect Mode] = 2, "best case · measured: " & FORMAT ( [Rescued Measured], "#,0" ),
        "90% CI " & FORMAT ( [Rescued Lo], "#,0" ) & "–" & FORMAT ( [Rescued Hi], "#,0" ) & " · best case " & FORMAT ( [Rescued Best], "#,0" ) )""", None, F)
M("Slots Label", 'FORMAT ( [Slots in Budget], "#,0" ) & " slots in " & FORMAT ( [Zones in Budget], "0" ) & " zones · best first"', None, F)
M("In Budget", 'IF ( NOT ISEMPTY ( Plan ), IF ( [Hours Used] > 0, "● Yes", "○ Later" ) )', None, F)
M("In Budget Color", 'IF ( NOT ISEMPTY ( Plan ), IF ( [Hours Used] > 0, "#FFC72C", "#7A8193" ) )', None, F)
M("Plan Long Wait Rate", "DIVIDE ( SUMX ( Plan, Plan[LongWaitRate] * Plan[Trips28] ), SUM ( Plan[Trips28] ) )", PCT, F)
M("Plan Forecast Trips", "SUM ( Plan[ForecastTrips7d] )", INT, F)
M("Plan Rescue Rate", "AVERAGE ( Plan[FirstStepRate] )", "0.000", F, "Long waits avoided per extra driver-hour in the slot's first step (measured)")
M("Curve Visible", "MAX ( PlanCurve[BudgetHours] ) <= MAX ( Budget[Hours] )", None, F)
M("Curve Coverage", "IF ( [Curve Visible], IF ( [Effect Mode] = 2, MAX ( PlanCurve[CoverageBest] ), MAX ( PlanCurve[Coverage] ) ) )", PCT, F)
M("Curve Coverage Measured", "IF ( [Curve Visible], MAX ( PlanCurve[Coverage] ) )", PCT, F)
M("Curve Coverage Best", "IF ( [Curve Visible], MAX ( PlanCurve[CoverageBest] ) )", PCT, F)
M("Curve Rescued", "IF ( [Curve Visible], IF ( [Effect Mode] = 2, MAX ( PlanCurve[RescuedBest] ), MAX ( PlanCurve[Rescued] ) ) )", INT, F)
M("Curve Bookings Protected", "[Curve Rescued] * [Loss Share] * [Avg Plan Fare]", USD, F, "Fares kept at the selected churn share, along the rescue curve")
M("Curve Cost", "IF ( [Curve Visible], MAX ( PlanCurve[BudgetHours] ) * [Cost per Driver Hour] )", USD, F)
M("Curve Coverage (Selected)", "IF ( MAX ( PlanCurve[BudgetHours] ) <= [Budget Hours], [Curve Coverage] )", PCT, F)
M("Plan Scope Label", '"busy slots · " & FORMAT ( [Structural Slots], "0" ) & " remote slots → policy"', None, F)
M("Rescue Order Label", '"of " & FORMAT ( [Budget Hours], "#,0" ) & " budget"', None, F)
M("Coverage Label", 'IF ( [Effect Mode] = 2, "best-case bound", "measured effect" ) & " · of at-risk trips"', None, F)
M("Effect Label", 'IF ( [Effect Mode] = 2, "Best case (upper bound)", "Measured from data" )', None, F)
t3, t0 = EL["tiers"]["3"], EL["tiers"]["0"]
M("Elasticity Label", f'"busiest zones {t3["beta"]:+.2f} · remote zones {t0["beta"]:+.2f}"', None, F,
  "Wait elasticity to driver arrivals, busiest vs most remote supply quartile")
# ============================================================================ VISUAL HELPERS
F = "7. Visual helpers"
RAMP_Y = ["#161A23", "#1F2129", "#2E2A1F", "#4A3B17", "#6B5014", "#8F6711", "#B8820E", "#E0A40B", "#FFC72C"]
def ramp(var):
    return ",\n            ".join(f"{var} < {(k + 1) / 9:.3f}, \"{c_}\"" for k, c_ in enumerate(RAMP_Y[:-1])) + f",\n            \"{RAMP_Y[-1]}\""
M("Heatmap Color", f"""
    VAR _v = [Avg Trips per Day]
    VAR _max = CALCULATE ( MAXX ( SUMMARIZE ( ZoneHour, 'Hour'[Hour], 'Date'[DayOfWeekNo] ), [Avg Trips per Day] ), ALLSELECTED ( 'Hour' ), ALLSELECTED ( 'Date'[DayShort], 'Date'[DayOfWeekNo] ) )
    VAR _min = CALCULATE ( MINX ( SUMMARIZE ( ZoneHour, 'Hour'[Hour], 'Date'[DayOfWeekNo] ), [Avg Trips per Day] ), ALLSELECTED ( 'Hour' ), ALLSELECTED ( 'Date'[DayShort], 'Date'[DayOfWeekNo] ) )
    VAR _r = DIVIDE ( _v - _min, _max - _min )
    RETURN SWITCH ( TRUE (), ISBLANK ( _v ), "#12161E",
            {ramp("_r")} )""", None, F)
M("Forecast Grid Color", f"""
    VAR _v = [Forecast Grid]
    VAR _max = CALCULATE ( MAXX ( SUMMARIZE ( Forecast, Borough[Borough], Forecast[Date] ), [Forecast Grid] ), ALLSELECTED ( Borough ), ALLSELECTED ( Forecast[DayLabel], Forecast[Date] ) )
    VAR _r = DIVIDE ( _v, _max )
    RETURN SWITCH ( TRUE (), ISBLANK ( _v ), "#12161E",
            {ramp("_r")} )""", None, F)
M("Forecast Grid Font", """
    VAR _max = CALCULATE ( MAXX ( SUMMARIZE ( Forecast, Borough[Borough], Forecast[Date] ), [Forecast Grid] ), ALLSELECTED ( Borough ), ALLSELECTED ( Forecast[DayLabel], Forecast[Date] ) )
    RETURN IF ( DIVIDE ( [Forecast Grid], _max ) >= 0.6, "#111318", "#E8EAF0" )""", None, F)
M("Trend Value", """
    SWITCH ( SELECTEDVALUE ( 'Trend Metric'[Metric], "Trips" ),
        "Trips", [Trips], "Spend", [Rider Spend], "Pay", [Driver Pay], "Waits", [Long Waits] )""", INT, F)
M("Trend 7D Avg", "AVERAGEX ( DATESINPERIOD ( 'Date'[Date], MAX ( 'Date'[Date] ), -7, DAY ), [Trend Value] )", INT, F)
M("Trend Title", '"Daily " & SWITCH ( SELECTEDVALUE ( \'Trend Metric\'[Metric], "Trips" ), "Spend", "rider spend", "Pay", "driver pay", "Waits", "long waits (10+ min)", "trips" ) & " with 7-day average · axis starts at zero"', None, F)
M("Top Destination Trips", "SUM ( OD[Trips] )", INT, F)
M("Top 10 Destinations", """
    VAR _rk = RANKX ( ALLSELECTED ( 'Drop Zone'[Drop Zone] ), [Top Destination Trips], , DESC, DENSE )
    RETURN IF ( _rk <= 10, [Top Destination Trips] )""", INT, F)
M("Tooltip Zone Name", 'IF ( HASONEVALUE ( Zone[ZoneLabel] ), VALUES ( Zone[ZoneLabel] ), "Multiple zones" )', None, F)
M("Drill Zone Title", 'IF ( HASONEVALUE ( Zone[ZoneLabel] ), "Zone deep-dive · " & VALUES ( Zone[ZoneLabel] ), "Zone deep-dive · right-click a zone and choose Drill through" )', None, F)
M("Peak Share Label", 'FORMAT ( [Peak Hour Share], "0.0%" ) & " of all trips start in this hour"', None, F)
M("Airport Label", '"excluded from wait and service KPIs"', None, F)
M("Weekend Label", '"of trips are on Sat–Sun"', None, F)
M("Wait Spread Label", '"median " & FORMAT ( [Median Wait], "0.0" ) & " · average " & FORMAT ( [Avg Wait], "0.0" ) & " min"', None, F)
M("P90 Label", '"1 in 10 riders waits longer than this"', None, F)

# ============================================================================ NARRATIVE
F = "9. Narrative"
M("Header Subtitle", """
    VAR _b = IF ( ISFILTERED ( Borough[Borough] ), CONCATENATEX ( VALUES ( Borough[Borough] ), Borough[Borough], ", " ), "All boroughs" )
    VAR _c = IF ( ISFILTERED ( ZoneHour[Company] ), CONCATENATEX ( VALUES ( ZoneHour[Company] ), ZoneHour[Company], " + " ), "Uber + Lyft" )
    RETURN _b & "  ·  " & _c & "  ·  " & FORMAT ( CALCULATE ( MIN ( ZoneHour[Date] ) ), "d mmm" ) & " – " & FORMAT ( CALCULATE ( MAX ( ZoneHour[Date] ) ), "d mmm yyyy" )""",
  None, F)
M("Headline Overview", """
    VAR _all = MAXX ( TOPN ( 1, VALUES ( Borough[Borough] ), [Long Wait %], DESC ), Borough[Borough] )
    VAR _big = MAXX ( TOPN ( 1, FILTER ( VALUES ( Borough[Borough] ), [Trips] >= 0.02 * CALCULATE ( [Trips], REMOVEFILTERS ( Borough ) ) ), [Long Wait %], DESC ), Borough[Borough] )
    VAR _pct = FORMAT ( CALCULATE ( [Long Wait %], Borough[Borough] = _all ), "0.0%" )
    VAR _tail = IF ( _all = _big, "worst in " & _all & " (" & _pct & ")",
        "worst in " & _all & " (" & _pct & ", low volume) and " & _big & " (" & FORMAT ( CALCULATE ( [Long Wait %], Borough[Borough] = _big ), "0.0%" ) & ")" )
    RETURN FORMAT ( [Avg Daily Trips], "#,0" ) & " trips a day. Median wait " & FORMAT ( [Median Wait], "0.0" ) & " min, but 1 in 10 riders waits over "
        & FORMAT ( [P90 Wait], "0" ) & " min; long waits are " & _tail & "."
    """, None, F)
M("Headline Demand", """
    "Demand peaks at " & [Peak Hour] & ". Rain barely moves trip volume (" & FORMAT ( [Rain Trips Effect (NYC)], "+0.0%;-0.0%" )
        & ") but lengthens waits " & FORMAT ( [Rain Wait Effect (NYC)], "+0.0%;-0.0%" ) & " after controlling for hour-of-week and date."
    """, None, F)
M("Headline Service", """
    VAR _band = MAXX ( TOPN ( 1, VALUES ( 'Hour'[TimeBand] ), [Long Wait %], DESC ), 'Hour'[TimeBand] )
    RETURN FORMAT ( [Red Zones], "0" ) & " busy non-airport zones run at 2x+ the network long-wait rate; the worst band is "
        & LOWER ( _band ) & " (" & FORMAT ( CALCULATE ( [Long Wait %], 'Hour'[TimeBand] = _band ), "0.0%" ) & " of clean trips wait 10+ min)."
    """, None, F)
M("Headline Drivers", """
    VAR _r = [Price Wait Corr]
    VAR _w = SWITCH ( TRUE (), ABS ( _r ) >= 0.7, "strongly", ABS ( _r ) >= 0.4, "moderately", "only weakly" )
    RETURN "Drivers keep " & FORMAT ( [Driver Pay Share], "0%" ) & " of the base fare (" & FORMAT ( [Driver Pay per Trip], "$0.00" ) & " a trip). "
        & FORMAT ( [Premium Trip %], "0%" ) & " of trips cost 25%+ over off-peak, " & _w & " linked to long waits (r = " & FORMAT ( _r, "0.00" ) & ")."
    """, None, F)
_tw = [CARD["test_wape_selected"], CARD["test_wape_naive"], CARD["test_wape_ml"]]
M("Headline Forecast", f"""
    "Next 7 days: " & FORMAT ( [Next 7 Days Forecast] / 1000000, "0.00" ) & "M non-airport trips. Methods land within {(max(_tw) - min(_tw)) * 100:.1f} pp "
        & "(~{CARD['test_wape_selected'] * 100:.0f}% zone error); ML won test, the 3-week average won validation and ships."
    """, None, F)
M("Headline Plan", """
    FORMAT ( [Budget Hours], "#,0" ) & " extra driver-hours a week avoid about " & FORMAT ( [Rescued Trips (7d)], "#,0" ) & " of "
        & FORMAT ( [At-risk Trips (7d)], "#,0" ) & " long waits (" & FORMAT ( [Coverage], "0.0%" ) & ", " & LOWER ( [Effect Label] )
        & "). Extra drivers help most in the busiest zones."
    """, None, F)
M("Headline Scenario", """
    VAR _be = [Break-even Loss Share]
    RETURN "A " & FORMAT ( [Cost per Driver Hour], "$0" ) & "/h incentive on this budget costs " & FORMAT ( [Weekly Cost], "$#,0" ) & " a week. "
        & IF ( _be > 1, "Even if every long-wait rider churned it would not pay back: pilot before funding.",
             "It pays back if " & FORMAT ( _be, "0%" ) & "+ of riders who wait 10+ min would otherwise churn." )
    """, None, F)

# ============================================================================ TABLES
ZH = [("Date", "date"), ("Hour", "int"), ("ZoneID", "int"), ("Company", "text"), ("Trips", "int"), ("CleanTrips", "int"),
      ("AirportTrips", "int"), ("ScheduledTrips", "int"), ("WaitMinClean", "num")] + [(f"WM{k}", "int") for k in range(SCHED)] + \
     [("Miles", "num"), ("TripSec", "int"), ("BaseFare", "num"), ("RiderFare", "num"), ("DriverPay", "num"), ("Tips", "num"),
      ("PriceTrips", "int"), ("BaseFarePI", "num"), ("ExpectedFarePI", "num"), ("PremiumTrips", "int"), ("Shared", "int"),
      ("DriverMin", "num")]


def cols_from(spec, visible=(), fmts=None, sort=None, cats=None):
    fmts, sort, cats = fmts or {}, sort or {}, cats or {}
    return [(c_, MT[t_][1], dict(hidden=c_ not in visible, fmt=fmts.get(c_, "Short Date" if t_ == "date" else None),
                                 summarize="none", sort_by=sort.get(c_), category=cats.get(c_))) for c_, t_ in spec]


tables = {}
tables["ZoneHour"] = (cols_from(ZH, visible=("Company",)), pq_m("fact_zone_hour.parquet", ZH),
                      "Fact: completed trips by pickup zone x date x hour x company (all 61.6M trips, aggregated)")
ZONE = [("ZoneID", "int"), ("Borough", "text"), ("Zone", "text"), ("ServiceZone", "text"), ("MapX", "num"), ("MapY", "num"),
        ("Latitude", "num"), ("Longitude", "num"), ("ZoneType", "text"), ("ZoneLabel", "text"), ("IsAirport", "text")]
tables["Zone"] = (cols_from(ZONE, visible=("Zone", "ServiceZone", "ZoneType", "ZoneLabel", "IsAirport"),
                            cats={"Latitude": "Latitude", "Longitude": "Longitude"}),
                  pq_m("dim_zone.parquet", ZONE), "Dimension: 265 TLC taxi zones")
tables["Drop Zone"] = ([("ZoneID", "int64", dict(hidden=True)), ("Drop Zone", "string", {}), ("Drop Borough", "string", {})],
                       pq_m("dim_zone.parquet", [("ZoneID", "int"), ("Zone", "text"), ("Borough", "text")],
                            ',\n        Result = Table.RenameColumns(Typed, {{"Zone", "Drop Zone"}, {"Borough", "Drop Borough"}})'),
                       "Role-playing dimension: drop-off zone")
tables["Borough"] = ([("Borough", "string", dict(sort_by="BoroughSort")), ("BoroughSort", "int64", dict(hidden=True))], """
    let
        Source = Parquet.Document(File.Contents(DataFolder & "dim_zone.parquet")),
        Distinct = Table.Distinct(Table.SelectColumns(Source, {"Borough"})),
        Typed = Table.TransformColumnTypes(Distinct, {{"Borough", type text}}),
        Result = Table.AddColumn(Typed, "BoroughSort", each List.PositionOf({"Manhattan", "Brooklyn", "Queens", "Bronx", "Staten Island", "EWR", "Unknown"}, [Borough]) + 1, Int64.Type)
    in
        Result
    """, "Dimension: borough")
OD = [("PickupZoneID", "int"), ("DropZoneID", "int"), ("Trips", "int"), ("Miles", "num"), ("RiderFare", "num")]
tables["OD"] = (cols_from(OD), pq_m("fact_od.parquet", OD), "Fact: pickup-to-dropoff flows")
FC = [("Borough", "text"), ("Date", "date"), ("Type", "text"), ("Origin", "date"), ("Horizon", "int"), ("Trips", "num"),
      ("Model", "num"), ("ML", "num"), ("Naive", "num"), ("Lower", "num"), ("Upper", "num")]
tables["Forecast"] = (cols_from(FC, visible=("Date", "Type", "Horizon"), fmts={"Date": "d mmm"}) +
                      [("DayLabel", "string", dict(sort_by="Date"))],
                      pq_m("fact_forecast.parquet", FC, ',\n        Result = Table.AddColumn(Typed, "DayLabel", each Date.ToText([Date], "ddd d MMM", "en-US"), type text)'),
                      "Fact: borough-day roll-up of the zone x band forecast backtest + next 7 days")
PL = [("SlotKey", "int"), ("ZoneID", "int"), ("TimeBand", "text"), ("BandSort", "int"), ("Trips28", "num"), ("ForecastTrips7d", "num"),
      ("AvgWaitMin", "num"), ("LongWaitRate", "num"), ("TripsAtRisk7d", "num"), ("AvgTripMin", "num"), ("ArrivalsWeek", "num"),
      ("Tier", "int"), ("Beta", "num"), ("InPlan", "int"), ("Rank", "int"), ("FirstStepRate", "num"), ("AvgFare", "num")]
tables["Plan"] = (cols_from(PL, visible=("TimeBand", "Rank", "InPlan"), sort={"TimeBand": "BandSort"}), pq_m("fact_plan.parquet", PL),
                  "Fact: next-week zone x band slots with forecast, 10+ min share, weekly driver arrivals and supply tier")
PST = [("SlotKey", "int"), ("ZoneID", "int"), ("Step", "int"), ("Order", "int"), ("Hours", "num"), ("CumHours", "num"),
       ("Rescued", "num"), ("RescuedLo", "num"), ("RescuedHi", "num"), ("RescuedBest", "num"), ("Rate", "num")]
tables["PlanStep"] = (cols_from(PST), pq_m("fact_plan_step.parquet", PST),
                      "Fact: +10% driver-hour steps per slot, ordered best-first by long waits avoided per extra hour")
PCV = [("BudgetHours", "num"), ("Rescued", "num"), ("RescuedLo", "num"), ("RescuedHi", "num"), ("RescuedBest", "num"),
       ("Coverage", "num"), ("CoverageBest", "num")]
tables["PlanCurve"] = (cols_from(PCV, visible=("BudgetHours",), fmts={"BudgetHours": "#,0"}), pq_m("fact_plan_curve.parquet", PCV),
                       "Fact: long waits avoided by weekly driver-hour budget (measured, 90% CI, best case)")
WE = [("Borough", "text"), ("Metric", "text"), ("Effect", "num"), ("Lo", "num"), ("Hi", "num"), ("WetHours", "int"),
      ("Hours", "int"), ("Significant", "text")]
tables["WeatherEffect"] = (cols_from(WE, visible=("Borough", "Metric", "Significant"), fmts={"Effect": DELTA, "Lo": DELTA, "Hi": DELTA}),
                           pq_m("fact_weather_effect.parquet", WE), "Fact: rain effect per borough with 90% bootstrap CI")
tables["Date"] = ([("Date", "dateTime", dict(fmt="d mmm yyyy", key=True)), ("MonthNo", "int64", dict(hidden=True)),
                   ("Month", "string", dict(sort_by="MonthNo")), ("WeekStart", "dateTime", dict(fmt="d mmm")),
                   ("DayOfWeekNo", "int64", dict(hidden=True)), ("DayName", "string", dict(sort_by="DayOfWeekNo")),
                   ("DayShort", "string", dict(sort_by="DayOfWeekNo")), ("DayType", "string", {}), ("Holiday", "string", {})], """
    let
        Dates = List.Dates(#date(2026, 7, 1), 92, #duration(1, 0, 0, 0)),
        Base = Table.TransformColumnTypes(Table.FromList(Dates, Splitter.SplitByNothing(), {"Date"}), {{"Date", type date}}),
        AddMonthNo = Table.AddColumn(Base, "MonthNo", each Date.Month([Date]), Int64.Type),
        AddMonth = Table.AddColumn(AddMonthNo, "Month", each Date.ToText([Date], "MMM yyyy", "en-US"), type text),
        AddWeek = Table.AddColumn(AddMonth, "WeekStart", each Date.StartOfWeek([Date], Day.Monday), type date),
        AddDow = Table.AddColumn(AddWeek, "DayOfWeekNo", each Date.DayOfWeek([Date], Day.Monday) + 1, Int64.Type),
        AddName = Table.AddColumn(AddDow, "DayName", each Date.ToText([Date], "dddd", "en-US"), type text),
        AddShort = Table.AddColumn(AddName, "DayShort", each Date.ToText([Date], "ddd", "en-US"), type text),
        AddType = Table.AddColumn(AddShort, "DayType", each if [DayOfWeekNo] >= 6 then "Weekend" else "Weekday", type text),
        Result = Table.AddColumn(AddType, "Holiday", each if List.Contains({#date(2026, 7, 3), #date(2026, 7, 4), #date(2026, 9, 7)}, [Date]) then "Holiday" else "Regular day", type text)
    in
        Result
    """, "Dimension: calendar (marked as date table)")
tables["Hour"] = ([("Hour", "int64", {}), ("HourLabel", "string", dict(sort_by="Hour")),
                   ("TimeBand", "string", dict(sort_by="BandSort")), ("BandSort", "int64", dict(hidden=True))], """
    let
        Source = Table.TransformColumnTypes(Table.FromList({0..23}, Splitter.SplitByNothing(), {"Hour"}), {{"Hour", Int64.Type}}),
        AddLabel = Table.AddColumn(Source, "HourLabel", each if [Hour] = 0 then "12a" else if [Hour] < 12 then Text.From([Hour]) & "a" else if [Hour] = 12 then "12p" else Text.From([Hour] - 12) & "p", type text),
        AddBand = Table.AddColumn(AddLabel, "TimeBand", each if [Hour] < 5 then "Late night" else if [Hour] < 7 then "Early morning" else if [Hour] < 10 then "AM peak" else if [Hour] < 16 then "Midday" else if [Hour] < 20 then "PM peak" else "Evening", type text),
        Result = Table.AddColumn(AddBand, "BandSort", each if [Hour] < 5 then 0 else if [Hour] < 7 then 1 else if [Hour] < 10 then 2 else if [Hour] < 16 then 3 else if [Hour] < 20 then 4 else 5, Int64.Type)
    in
        Result
    """, "Dimension: hour of day and time bands")

calc_tables = {
    "Trend Metric": ([("Metric", "string", dict(sort_by="Order")), ("Order", "int64", dict(hidden=True))],
                     'DATATABLE ( "Metric", STRING, "Order", INTEGER, { { "Trips", 1 }, { "Spend", 2 }, { "Pay", 3 }, { "Waits", 4 } } )'),
    "Wait Band": ([("Band", "string", dict(sort_by="Order")), ("Order", "int64", dict(hidden=True))],
                  'DATATABLE ( "Band", STRING, "Order", INTEGER, { { "< 3 min", 1 }, { "3–5", 2 }, { "5–10", 3 }, { "10–15", 4 }, { "15–30", 5 } } )'),
    "Wait Minute": ([("Minute", "int64", dict(hidden=True))], 'SELECTCOLUMNS ( GENERATESERIES ( 0, 29, 1 ), "Minute", [Value] )'),
    "Budget": ([("Hours", "double", dict(hidden=True)), ("Driver-hours / week", "string", dict(sort_by="Hours"))],
               'DATATABLE ( "Hours", DOUBLE, "Driver-hours / week", STRING, { { 1000, "1K" }, { 2500, "2.5K" }, { 5000, "5K" }, { 10000, "10K" }, { 25000, "25K" }, { 50000, "50K" }, { 100000, "100K" } } )'),
    "Effect": ([("Effect size", "string", dict(sort_by="Order")), ("Order", "int64", dict(hidden=True))],
               'DATATABLE ( "Effect size", STRING, "Order", INTEGER, { { "Measured", 1 }, { "Best case", 2 } } )'),
    "Hourly Cost": ([("Cost", "double", dict(hidden=True)), ("Cost / driver-hour", "string", dict(sort_by="Cost"))],
                    'DATATABLE ( "Cost", DOUBLE, "Cost / driver-hour", STRING, { { 2, "$2" }, { 5, "$5" }, { 10, "$10" }, { 20, "$20" } } )'),
    "Loss Share": ([("Share", "double", dict(hidden=True)), ("Riders lost after long wait", "string", dict(sort_by="Share"))],
                   'DATATABLE ( "Share", DOUBLE, "Riders lost after long wait", STRING, { { 0.05, "5%" }, { 0.10, "10%" }, { 0.15, "15%" }, { 0.25, "25%" }, { 0.40, "40%" } } )'),
}

CALC_GROUP = f"""table Compare
\tlineageTag: {tag('Compare')}

\tcalculationGroup
\t\tprecedence: 10

\t\tcalculationItem Value = SELECTEDMEASURE ()

\t\tcalculationItem 'Weekly (complete weeks)' =
\t\t\t\tVAR _end = CALCULATE ( MAX ( ZoneHour[Date] ), ALLSELECTED ( 'Date' ) )
\t\t\t\tVAR _start = CALCULATE ( MIN ( ZoneHour[Date] ), ALLSELECTED ( 'Date' ) )
\t\t\t\tVAR _wk = MAX ( 'Date'[WeekStart] )
\t\t\t\tRETURN IF ( _wk + 6 <= _end && _wk >= _start, SELECTEDMEASURE () )

\tcolumn Comparison
\t\tdataType: string
\t\tlineageTag: {tag('Compare', 'col', 'Comparison')}
\t\tsummarizeBy: none
\t\tsourceColumn: Name
\t\tsortByColumn: Ordinal

\t\tannotation SummarizationSetBy = Automatic

\tcolumn Ordinal
\t\tdataType: int64
\t\tformatString: 0
\t\tlineageTag: {tag('Compare', 'col', 'Ordinal')}
\t\tsummarizeBy: sum
\t\tsourceColumn: Ordinal

\t\tannotation SummarizationSetBy = Automatic
"""


def write(path, text):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8", newline="\n")


def main():
    if SM.exists():
        shutil.rmtree(SM)
    files = {}
    for tname, (cols, mcode, desc) in tables.items():
        head = [f"/// {desc}", f"table {q(tname)}", f"{T}lineageTag: {tag(tname)}"]
        if tname == "Date":
            head.append(f"{T}dataCategory: Time")
        body = [col(tname, n_, d_, **{k: v for k, v in o_.items() if v is not None}) for n_, d_, o_ in cols]
        body += [partition(tname, "m", mcode), f"{T}annotation PBI_ResultType = Table\n"]
        files[tname] = "\n".join(head) + "\n\n" + "\n".join(body)
    for tname, (cols, dax) in calc_tables.items():
        body = [col(tname, n_, d_, calc=True, **o_) for n_, d_, o_ in cols] + [partition(tname, "calculated", dax)]
        files[tname] = f"table {q(tname)}\n{T}lineageTag: {tag(tname)}\n\n" + "\n".join(body)
    files["Compare"] = CALC_GROUP
    mt = ["/// Every DAX measure, in display folders. Descriptions state definitions and assumptions.",
          "table 'Key Measures'", f"{T}lineageTag: {tag('Key Measures')}", ""]
    for name, expr, fmt, folder, desc in MEASURES:
        lines = [f"{T}/// {desc}"] if desc else []
        if "\n" in expr:
            lines.append(f"{T}measure {q(name)} =")
            lines += [f"{T*3}{l}" if l.strip() else "" for l in expr.split("\n")]
        else:
            lines.append(f"{T}measure {q(name)} = {expr}")
        if fmt:
            lines.append(f"{T*2}formatString: {fmt}")
        if folder:
            lines.append(f"{T*2}displayFolder: {folder}")
        lines.append(f"{T*2}lineageTag: {tag('measure', name)}")
        mt.append("\n".join(lines) + "\n")
    mt += [col("Key Measures", "_", "string", hidden=True, calc=True, source="_"),
           partition("Key Measures", "calculated", 'ROW ( "_", BLANK () )')]
    files["Key Measures"] = "\n".join(mt)
    for tname, text in files.items():
        write(DEF / "tables" / f"{tname}.tmdl", text)
    rels = [("ZoneHour", "ZoneID", "Zone", "ZoneID"), ("ZoneHour", "Date", "Date", "Date"), ("ZoneHour", "Hour", "Hour", "Hour"),
            ("Zone", "Borough", "Borough", "Borough"), ("Forecast", "Borough", "Borough", "Borough"),
            ("Plan", "ZoneID", "Zone", "ZoneID"), ("OD", "PickupZoneID", "Zone", "ZoneID"),
            ("OD", "DropZoneID", "Drop Zone", "ZoneID"), ("WeatherEffect", "Borough", "Borough", "Borough"),
            ("PlanStep", "SlotKey", "Plan", "SlotKey")]
    write(DEF / "relationships.tmdl", "\n".join(
        f"relationship {tag('rel', *r)}\n{T}fromColumn: {q(r[0])}.{q(r[1])}\n{T}toColumn: {q(r[2])}.{q(r[3])}\n" for r in rels))
    write(DEF / "expressions.tmdl",
          f'expression DataFolder = "{DATA_FOLDER}" meta [IsParameterQuery = true, Type = "Text", IsParameterQueryRequired = true]\n'
          f"{T}lineageTag: {tag('expr', 'DataFolder')}\n\n{T}annotation PBI_ResultType = Text\n")
    order = ["DataFolder"] + list(tables)
    write(DEF / "model.tmdl", dedent(f"""\
        model Model
        \tculture: en-US
        \tdefaultPowerBIDataSourceVersion: powerBI_V3
        \tdiscourageImplicitMeasures
        \tsourceQueryCulture: en-US
        \tdataAccessOptions
        \t\tlegacyRedirects
        \t\treturnErrorValuesAsNull

        annotation __PBI_TimeIntelligenceEnabled = 0

        annotation PBI_QueryOrder = {json.dumps(order)}

        annotation PBI_ProTooling = ["DevMode"]
        """) + "\n" + "\n".join(f"ref table {q(t_)}" for t_ in ["Key Measures"] + list(tables) + list(calc_tables) + ["Compare"]) + "\n"
          + "\n" + "\n".join(f"ref role {q(r_ + ' manager')}" for r_ in ["Manhattan", "Brooklyn", "Queens", "Bronx", "Staten Island"]) + "\n")
    roles = ["Manhattan", "Brooklyn", "Queens", "Bronx", "Staten Island"]
    for r_ in roles:
        write(DEF / "roles" / f"{r_} manager.tmdl",
              f"/// Row-level security: sees only {r_} (filters Zone, trips, plan, forecast and weather through Borough)\n"
              f"role {q(r_ + ' manager')}\n{T}modelPermission: read\n\n"
              f"{T}tablePermission Borough = [Borough] == \"{r_}\"\n\n{T}annotation PBI_Id = {tag('role', r_).replace('-', '')}\n")
    write(DEF / "database.tmdl", "database\n\tcompatibilityLevel: 1601\n")
    write(SM / "definition.pbism", json.dumps({
        "$schema": "https://developer.microsoft.com/json-schemas/fabric/item/semanticModel/definitionProperties/1.0.0/schema.json",
        "version": "4.0", "settings": {}}, indent=2))
    write(SM / ".platform", json.dumps({
        "$schema": "https://developer.microsoft.com/json-schemas/fabric/gitIntegration/platformProperties/2.0.0/schema.json",
        "metadata": {"type": "SemanticModel", "displayName": NAME}, "config": {"version": "2.0", "logicalId": tag("logical", "sm")}}, indent=2))
    print(f"tables: {len(files)}  measures: {len(MEASURES)}  relationships: {len(rels)}")


if __name__ == "__main__":
    main()
