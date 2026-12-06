"""
Builds the TMDL semantic model for the Rapido Ride Intelligence PBIP project.
Output: <root>/Rapido Ride Intelligence.SemanticModel/
"""
import json
import uuid
from pathlib import Path
from textwrap import dedent

ROOT = Path(__file__).resolve().parents[1]
NAME = "Rapido Ride Intelligence"
SM = ROOT / f"{NAME}.SemanticModel"
DEF = SM / "definition"
DATA_FOLDER = str(ROOT / "Data") + "\\"

NS = uuid.UUID("6f1c8f1e-55a1-4c3e-9a5e-2b7f0b1d0c11")
def tag(*parts):
    return str(uuid.uuid5(NS, "|".join(parts)))

T = "\t"

def q(name):
    """Quote a TMDL object name when needed."""
    if all(c.isalnum() or c == "_" for c in name) and not name[0].isdigit():
        return name
    return "'" + name.replace("'", "''") + "'"

# ----------------------------------------------------------------------------- columns
def col(table, name, dtype, *, fmt=None, hidden=False, summarize="none", sort_by=None,
        category=None, key=False, calc=False, source=None, desc=None):
    out = []
    if desc:
        out.append(f"{T}/// {desc}")
    out.append(f"{T}column {q(name)}")
    out.append(f"{T*2}dataType: {dtype}")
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
    if calc:
        out.append(f"{T*2}isNameInferred")
        out.append(f"{T*2}sourceColumn: [{source or name}]")
    else:
        out.append(f"{T*2}sourceColumn: {source or name}")
    if sort_by:
        out.append(f"{T*2}sortByColumn: {q(sort_by)}")
    out.append("")
    out.append(f"{T*2}annotation SummarizationSetBy = Automatic")
    if dtype == "dateTime" and not calc:
        pass
    return "\n".join(out) + "\n"


def m_partition(table, m_code):
    body = dedent(m_code).strip("\n").split("\n")
    lines = [f"{T}partition {q(table)} = m", f"{T*2}mode: import", f"{T*2}source ="]
    lines += [f"{T*4}{l}" if l.strip() else "" for l in body]
    return "\n".join(lines) + "\n"


def calc_partition(table, dax):
    body = dedent(dax).strip("\n").split("\n")
    lines = [f"{T}partition {q(table)} = calculated", f"{T*2}mode: import", f"{T*2}source ="]
    lines += [f"{T*4}{l}" if l.strip() else "" for l in body]
    return "\n".join(lines) + "\n"


def csv_m(file, cols_types, extra=""):
    """cols_types: list of (name, mtype)."""
    names = ", ".join(f'"{c}"' for c, _ in cols_types)
    types = ", ".join(f'{{"{c}", {t}}}' for c, t in cols_types)
    return f"""
    let
        Source = Csv.Document(File.Contents(DataFolder & "{file}"), [Delimiter = ",", Encoding = 65001, QuoteStyle = QuoteStyle.Csv]),
        Promoted = Table.PromoteHeaders(Source, [PromoteAllScalars = true]),
        Selected = Table.SelectColumns(Promoted, {{{names}}}),
        Typed = Table.TransformColumnTypes(Selected, {{{types}}}, "en-US"){extra}
    in
        Result
    """


# ----------------------------------------------------------------------------- measures
MEASURES = []   # (table, name, expr, fmt, folder, desc)

def M(name, expr, fmt=None, folder=None, desc=None, table="Key Measures"):
    MEASURES.append((table, name, dedent(expr).strip("\n"), fmt, folder, desc))

CUR = '₹#,0'
CUR1 = '₹#,0.0'
PCT = "0.0%"
INT = "#,0"
DEC1 = "#,0.0"
DEC2 = "#,0.00"

# ---- Demand
F = "1. Demand"
M("Total Requests", "COUNTROWS ( Trips )", INT, F, "All ride requests, any outcome")
M("Completed Rides", 'CALCULATE ( COUNTROWS ( Trips ), Trips[TripStatus] = "Completed" )', INT, F)
M("Unfulfilled Requests", 'CALCULATE ( COUNTROWS ( Trips ), Trips[TripStatus] = "No Driver Found" )', INT, F,
  "Requests where no driver could be matched (pure supply gap)")
M("Rider Cancellations", 'CALCULATE ( COUNTROWS ( Trips ), Trips[TripStatus] = "Cancelled by Rider" )', INT, F)
M("Driver Cancellations", 'CALCULATE ( COUNTROWS ( Trips ), Trips[TripStatus] = "Cancelled by Driver" )', INT, F)
M("Total Cancellations", "[Rider Cancellations] + [Driver Cancellations]", INT, F)
M("Completion Rate", "DIVIDE ( [Completed Rides], [Total Requests] )", PCT, F)
M("Fulfilment Gap %", "DIVIDE ( [Unfulfilled Requests], [Total Requests] )", PCT, F,
  "Share of requests lost because no driver was available")
M("Cancellation Rate", "DIVIDE ( [Total Cancellations], [Total Requests] )", PCT, F)
M("Days in Period", "DISTINCTCOUNT ( Trips[RequestDate] )", INT, F)
M("Avg Daily Requests", "DIVIDE ( [Total Requests], [Days in Period] )", INT, F)
M("Unique Riders", "DISTINCTCOUNT ( Trips[RiderID] )", INT, F)
M("Rides per Rider", "DIVIDE ( [Completed Rides], [Unique Riders] )", DEC2, F)
M("Peak Hour", """
    MAXX (
        TOPN ( 1, VALUES ( 'Hour'[HourLabel] ), [Total Requests], DESC ),
        'Hour'[HourLabel]
    )""", None, F)
M("Peak Hour Share", """
    VAR _top = TOPN ( 1, VALUES ( 'Hour'[Hour] ), [Total Requests], DESC )
    RETURN DIVIDE ( CALCULATE ( [Total Requests], _top ), [Total Requests] )""", PCT, F)
M("Weekend Share", "DIVIDE ( CALCULATE ( [Total Requests], 'Date'[DayType] = \"Weekend\" ), [Total Requests] )", PCT, F)
M("Avg Requests per City-Day", "AVERAGEX ( VALUES ( Weather[CityDateKey] ), [Total Requests] )", INT, F,
  "Average requests per city per day (used for weather comparisons)")
M("Rain Demand Uplift", """
    VAR _rainy = AVERAGEX ( CALCULATETABLE ( VALUES ( Weather[CityDateKey] ), Weather[IsRainy] = "Rainy" ), [Total Requests] )
    VAR _dry = AVERAGEX ( CALCULATETABLE ( VALUES ( Weather[CityDateKey] ), Weather[IsRainy] = "Dry" ), [Total Requests] )
    RETURN DIVIDE ( _rainy, _dry ) - 1""", "+0.0%;-0.0%;0.0%", F)
M("Avg Hourly Requests", "DIVIDE ( [Total Requests], [Supply Days] )", DEC1, F,
  "Requests per day in the hour/zone context (pairs with Avg Drivers Online)")

# ---- Revenue
F = "2. Revenue"
M("Gross Fare", "SUM ( Trips[GrossFare] )", CUR, F)
M("Total Discounts", "SUM ( Trips[Discount] )", CUR, F)
M("Net GMV", "SUM ( Trips[NetFare] )", CUR, F, "Fare paid by riders after discounts")
M("Platform Revenue", "SUM ( Trips[PlatformCommission] )", CUR, F)
M("Driver Earnings", "[Net GMV] - [Platform Revenue]", CUR, F)
M("Take Rate", "DIVIDE ( [Platform Revenue], [Net GMV] )", PCT, F)
M("Avg Fare per Ride", "DIVIDE ( [Net GMV], [Completed Rides] )", CUR1, F)
M("Fare per Km", "DIVIDE ( [Net GMV], SUM ( Trips[DistanceKm] ) )", '₹#,0.00', F)
M("Discount Burn %", "DIVIDE ( [Total Discounts], [Gross Fare] )", PCT, F)
M("Surge Ride Share", "DIVIDE ( CALCULATE ( [Completed Rides], Trips[SurgeMultiplier] > 1 ), [Completed Rides] )", PCT, F)
M("Avg Surge", 'CALCULATE ( AVERAGE ( Trips[SurgeMultiplier] ), Trips[TripStatus] = "Completed" )', "0.00", F)
M("Revenue Lost (Unfulfilled)", "[Unfulfilled Requests] * [Avg Fare per Ride]", CUR, F,
  "Unfulfilled requests valued at the average fare")

def money_text(m):
    return f"""
    VAR _v = [{m}]
    RETURN
        SWITCH (
            TRUE (),
            ISBLANK ( _v ), "–",
            ABS ( _v ) >= 10000000, FORMAT ( _v / 10000000, "₹#,0.00" ) & " Cr",
            ABS ( _v ) >= 100000, FORMAT ( _v / 100000, "₹#,0.0" ) & " L",
            FORMAT ( _v, "₹#,0" )
        )"""
for m in ["Net GMV", "Platform Revenue", "Driver Earnings", "Revenue Lost (Unfulfilled)", "Total Discounts",
          "Gross Fare"]:
    M(f"{m} (Text)", money_text(m), None, "2. Revenue\\Display")

# ---- Experience
F = "3. Experience"
M("Avg Pickup ETA", "AVERAGE ( Trips[PickupETAMin] )", r'0.0 \m\i\n', F)
M("Avg Trip Distance", 'CALCULATE ( AVERAGE ( Trips[DistanceKm] ), Trips[TripStatus] = "Completed" )', r'0.0 \k\m', F)
M("Avg Trip Duration", 'CALCULATE ( AVERAGE ( Trips[DurationMin] ), Trips[TripStatus] = "Completed" )', r'0.0 \m\i\n', F)
M("Total Distance Km", "SUM ( Trips[DistanceKm] )", INT, F)
M("Avg Rider Rating", "AVERAGE ( Trips[RiderRating] )", "0.00", F)
M("Avg Driver Rating", "AVERAGE ( Driver[ProfileRating] )", "0.00", F)

# ---- Supply & fleet
F = "4. Supply & Fleet"
M("Driver Online Hours", "DIVIDE ( SUM ( Supply[OnlineMinutes] ), 60 )", INT, F)
M("Driver Busy Hours", "DIVIDE ( SUM ( Supply[BusyMinutes] ), 60 )", INT, F)
M("Driver Idle Hours", "DIVIDE ( SUM ( Supply[IdleMinutes] ), 60 )", INT, F)
M("Fleet Utilization", "DIVIDE ( [Driver Busy Hours], [Driver Online Hours] )", PCT, F,
  "Share of online driver time spent on pickups and rides")
M("Idle Time %", "DIVIDE ( [Driver Idle Hours], [Driver Online Hours] )", PCT, F)
M("Supply Days", "DISTINCTCOUNT ( Supply[SupplyDate] )", INT, F)
M("Avg Drivers Online", "DIVIDE ( [Driver Online Hours], [Supply Days] * DISTINCTCOUNT ( Supply[SupplyHour] ) )", DEC1, F,
  "Average concurrent drivers online")
M("Avg Driver Hours per Day", "DIVIDE ( [Driver Online Hours], [Supply Days] )", DEC1, F)
M("Rides per Driver Hour", "DIVIDE ( [Completed Rides], [Driver Online Hours] )", DEC2, F)
M("Supply Coverage", "DIVIDE ( [Driver Online Hours] * 0.80, [Total Requests] * 34 / 60 )", "0%", F,
  "Driver hours available vs hours needed at 80% target utilisation. Under 100% = under-supplied")
M("Active Drivers", 'CALCULATE ( DISTINCTCOUNT ( Trips[DriverID] ), Trips[TripStatus] = "Completed" )', INT, F)
M("Rides per Active Driver", "DIVIDE ( [Completed Rides], [Active Drivers] )", DEC1, F)
M("Driver Earnings per Online Hour", "DIVIDE ( [Driver Earnings], [Driver Online Hours] )", CUR, F)
M("Lowest Utilization Hour", """
    MAXX (
        TOPN ( 1, FILTER ( VALUES ( 'Hour'[HourLabel] ), NOT ISBLANK ( [Fleet Utilization] ) ), [Fleet Utilization], ASC ),
        'Hour'[HourLabel]
    )""", None, F)

# ---- Zones
F = "5. Zones"
M("Gap Color", """
    VAR _g = [Fulfilment Gap %]
    RETURN
        SWITCH ( TRUE (), ISBLANK ( _g ), "#5B6170", _g >= 0.07, "#FF5C7A", _g >= 0.04, "#FFB020", "#2DD4BF" )""", None, F)
M("Zone Status", """
    VAR _g = [Fulfilment Gap %]
    RETURN
        SWITCH ( TRUE (), ISBLANK ( _g ), BLANK (), _g >= 0.07, "● Critical", _g >= 0.04, "● Watch", "● Healthy" )""", None, F)
M("Zones Monitored", "DISTINCTCOUNT ( Zone[ZoneID] )", INT, F)
M("Critical Zones", "COUNTROWS ( FILTER ( VALUES ( Zone[ZoneID] ), [Fulfilment Gap %] >= 0.07 ) )", "0", F)
M("Critical Zones Label", """
    VAR _n = [Critical Zones]
    VAR _all = [Zones Monitored]
    RETURN FORMAT ( COALESCE ( _n, 0 ), "0" ) & " of " & _all & " zones ≥ 7% unfulfilled\"""", None, F)
M("Highest-Gap Zone", """
    MAXX (
        TOPN ( 1, FILTER ( VALUES ( Zone[Zone] ), [Total Requests] >= 200 ), [Fulfilment Gap %], DESC ),
        Zone[Zone]
    )""", None, F)
M("Highest-Gap Zone Label", """
    VAR _t = TOPN ( 1, FILTER ( VALUES ( Zone[Zone] ), [Total Requests] >= 200 ), [Fulfilment Gap %], DESC )
    RETURN FORMAT ( MAXX ( _t, [Fulfilment Gap %] ), "0.0%" ) & " of requests unfulfilled\"""", None, F)
M("Zone Longitude", "AVERAGE ( Zone[Longitude] )", "0.000", F)
M("Zone Latitude", "AVERAGE ( Zone[Latitude] )", "0.000", F)
M("Coverage Color", """
    VAR _c = [Supply Coverage]
    RETURN SWITCH ( TRUE (), ISBLANK ( _c ), "#8A91A3", _c < 0.95, "#FF5C7A", _c < 1.10, "#FFB020", "#2DD4BF" )""", None, F)

# ---- Heatmap colours (9-step ramp, dark -> Rapido yellow)
RAMP = ["#161A23", "#1F2129", "#2E2A1F", "#4A3B17", "#6B5014", "#8F6711", "#B8820E", "#E0A40B", "#FFC72C"]
ramp_switch = ",\n        ".join(f"_r < {(i+1)/len(RAMP):.3f}, \"{c}\"" for i, c in enumerate(RAMP[:-1]))
M("Heatmap Color", f"""
    VAR _v = [Total Requests]
    VAR _max =
        CALCULATE (
            MAXX ( SUMMARIZE ( Trips, 'Hour'[Hour], 'Date'[DayOfWeekNo] ), [Total Requests] ),
            ALLSELECTED ( 'Hour' ),
            ALLSELECTED ( 'Date'[DayShort], 'Date'[DayOfWeekNo] )
        )
    VAR _r = DIVIDE ( _v, _max )
    RETURN
        SWITCH (
            TRUE (),
            ISBLANK ( _v ), "#12151C",
            {ramp_switch},
            "{RAMP[-1]}"
        )""", None, "5. Zones")
M("Heatmap Font Color", """
    VAR _max =
        CALCULATE (
            MAXX ( SUMMARIZE ( Trips, 'Hour'[Hour], 'Date'[DayOfWeekNo] ), [Total Requests] ),
            ALLSELECTED ( 'Hour' ),
            ALLSELECTED ( 'Date'[DayShort], 'Date'[DayOfWeekNo] )
        )
    RETURN IF ( DIVIDE ( [Total Requests], _max ) >= 0.62, "#111318", "#C9CED8" )""", None, "5. Zones")

# ---- KPI deltas, labels, colours and sparklines (generated)
F = "8. KPI Helpers"
KPI_SPECS = {
    # measure: (kind, up_is_good)
    "Total Requests": ("abs", True), "Completed Rides": ("abs", True), "Completion Rate": ("pp", True),
    "Net GMV": ("abs", True), "Fleet Utilization": ("pp", True), "Avg Pickup ETA": ("abs", False),
    "Avg Daily Requests": ("abs", True), "Unique Riders": ("abs", True), "Rides per Rider": ("abs", True),
    "Fulfilment Gap %": ("pp", False), "Idle Time %": ("pp", False), "Driver Online Hours": ("abs", True),
    "Rides per Driver Hour": ("abs", True), "Active Drivers": ("abs", True),
    "Driver Earnings per Online Hour": ("abs", True), "Platform Revenue": ("abs", True), "Take Rate": ("pp", True),
    "Avg Fare per Ride": ("abs", True), "Discount Burn %": ("pp", False), "Avg Rider Rating": ("abs", True),
    "Revenue Lost (Unfulfilled)": ("abs", False), "Avg Surge": ("abs", False), "Supply Coverage": ("pp", True),
    "Unfulfilled Requests": ("abs", False),
}
for m, (kind, up_good) in KPI_SPECS.items():
    diff = "_cur - _prev" if kind == "pp" else "DIVIDE ( _cur - _prev, _prev )"
    M(f"{m} Delta", f"""
    VAR _end = MAX ( Trips[RequestDate] )
    VAR _cur = CALCULATE ( [{m}], DATESBETWEEN ( 'Date'[Date], _end - 27, _end ) )
    VAR _prev = CALCULATE ( [{m}], DATESBETWEEN ( 'Date'[Date], _end - 55, _end - 28 ) )
    RETURN IF ( NOT ISBLANK ( _cur ) && NOT ISBLANK ( _prev ), {diff} )""",
      "+0.0%;-0.0%;0.0%", F)
    fmt_delta = 'FORMAT ( ABS ( _d ) * 100, "0.0" ) & " pp"' if kind == "pp" else 'FORMAT ( ABS ( _d ), "0.0%" )'
    M(f"{m} Delta Label", f"""
    VAR _d = [{m} Delta]
    RETURN
        IF (
            ISBLANK ( _d ),
            "no prior period",
            IF ( _d >= 0, "▲ ", "▼ " ) & {fmt_delta} & "  vs prior 28d"
        )""", None, F)
    good = "_d >= 0" if up_good else "_d <= 0"
    M(f"{m} Delta Color", f"""
    VAR _d = [{m} Delta]
    RETURN SWITCH ( TRUE (), ISBLANK ( _d ), "#8A91A3", ABS ( _d ) < 0.0005, "#8A91A3", {good}, "#34D399", "#FF5C7A" )""",
      None, F)
    M(f"{m} Spark", f"""
    VAR _end = CALCULATE ( MAX ( Trips[RequestDate] ), ALLSELECTED ( 'Date' ) )
    VAR _wk = MAX ( 'Date'[WeekStart] )
    RETURN IF ( _wk >= _end - 7 * 16 && _wk + 6 <= _end, [{m}] )""",
      None, F)

# ---- Header / narrative
F = "9. Narrative"
M("Data Through", '"Data through " & FORMAT ( CALCULATE ( MAX ( Trips[RequestDate] ), REMOVEFILTERS () ), "d mmm yyyy" )',
  None, F)
M("Header Subtitle", """
    VAR _cities =
        IF (
            ISFILTERED ( City[City] ),
            CONCATENATEX ( VALUES ( City[City] ), City[City], ", ", City[City], ASC ),
            "All 8 cities"
        )
    VAR _veh = IF ( ISFILTERED ( Trips[VehicleType] ), CONCATENATEX ( VALUES ( Trips[VehicleType] ), Trips[VehicleType], ", " ), "all vehicle types" )
    VAR _from = CALCULATE ( MIN ( Trips[RequestDate] ) )
    VAR _to = CALCULATE ( MAX ( Trips[RequestDate] ) )
    RETURN _cities & "  ·  " & _veh & "  ·  " & FORMAT ( _from, "d mmm yyyy" ) & " – " & FORMAT ( _to, "d mmm yyyy" )""",
  None, F)
M("Insight Demand", """
    VAR _zone = MAXX ( TOPN ( 1, VALUES ( Zone[Zone] ), [Total Requests], DESC ), Zone[Zone] )
    VAR _share = DIVIDE ( CALCULATE ( [Total Requests], Zone[Zone] = _zone ), [Total Requests] )
    RETURN
        "Demand peaks at " & [Peak Hour] & " (" & FORMAT ( [Peak Hour Share], "0.0%" ) & " of daily requests). "
            & _zone & " is the busiest zone with " & FORMAT ( _share, "0.0%" ) & " of all requests, and rainy days lift demand by "
            & FORMAT ( [Rain Demand Uplift], "0%" ) & "."
    """, None, F)
M("Insight Supply", """
    VAR _t = TOPN ( 1, FILTER ( VALUES ( Zone[Zone] ), [Total Requests] >= 200 ), [Fulfilment Gap %], DESC )
    VAR _z = MAXX ( _t, Zone[Zone] )
    VAR _g = MAXX ( _t, [Fulfilment Gap %] )
    RETURN
        _z & " has the widest rider–driver imbalance: " & FORMAT ( _g, "0.0%" ) & " of requests found no driver vs "
            & FORMAT ( [Fulfilment Gap %], "0.0%" ) & " network-wide. " & FORMAT ( [Critical Zones], "0" )
            & " zones are in the critical band (≥ 7%)."
    """, None, F)
M("Insight Utilization", """
    "Fleet utilisation is " & FORMAT ( [Fleet Utilization], "0.0%" ) & ", so drivers sit idle "
        & FORMAT ( [Idle Time %], "0.0%" ) & " of their online time. Idle time is worst around "
        & [Lowest Utilization Hour] & ", when supply is high but demand is thin."
    """, None, F)
M("Insight Efficiency", """
    "Moving idle drivers from over-supplied zones into the gap zones at "
        & FORMAT ( [Reallocation %], "0%" ) & " intensity recovers ≈"
        & FORMAT ( [Recovered Rides], "#,0" ) & " rides and " & [GMV Uplift (Text)]
        & " of GMV, lifting completion by " & FORMAT ( ( [Projected Completion Rate] - [Completion Rate] ) * 100, "0.0" ) & " pp."
    """, None, F)

# ---- Forecast
F = "6. Forecast"
M("Forecast Demand", "SUM ( Forecast[Forecast] )", INT, F)
M("Forecast Lower", "SUM ( Forecast[ForecastLower] )", INT, F)
M("Forecast Upper", "SUM ( Forecast[ForecastUpper] )", INT, F)
M("Actual Requests (Backtest)", "SUM ( Forecast[ActualRequests] )", INT, F)
M("Forecast Accuracy", """
    1
        - AVERAGEX (
            FILTER ( Forecast, Forecast[ForecastType] = "Backtest" && NOT ISBLANK ( Forecast[ActualRequests] ) ),
            DIVIDE ( ABS ( Forecast[ActualRequests] - Forecast[Forecast] ), Forecast[ActualRequests] )
        )""", PCT, F, "1 - MAPE over the 8-week backtest (city x day)")
M("Forecast Bias", """
    DIVIDE (
        CALCULATE ( [Forecast Demand], Forecast[ForecastType] = "Backtest" ),
        CALCULATE ( [Actual Requests (Backtest)], Forecast[ForecastType] = "Backtest" )
    ) - 1""", "+0.0%;-0.0%;0.0%", F)
M("Next 7 Days Forecast", """
    VAR _first = CALCULATE ( MIN ( Forecast[ForecastDate] ), Forecast[ForecastType] = "Future" )
    RETURN
        CALCULATE (
            [Forecast Demand],
            Forecast[ForecastType] = "Future",
            Forecast[ForecastDate] <= _first + 6
        )""", INT, F)
M("Last 7 Days Actual", """
    VAR _end = CALCULATE ( MAX ( Trips[RequestDate] ), REMOVEFILTERS ( 'Date' ) )
    RETURN CALCULATE ( [Total Requests], DATESBETWEEN ( 'Date'[Date], _end - 6, _end ) )""", INT, F)
M("Forecast Growth vs Last 7 Days", "DIVIDE ( [Next 7 Days Forecast], [Last 7 Days Actual] ) - 1", "+0.0%;-0.0%;0.0%", F)
M("Forecast Growth Label", """
    VAR _g = [Forecast Growth vs Last 7 Days]
    RETURN IF ( _g >= 0, "▲ ", "▼ " ) & FORMAT ( ABS ( _g ), "0.0%" ) & " vs last 7 days\"""", None, F)
M("Forecast Growth Color", 'IF ( [Forecast Growth vs Last 7 Days] >= 0, "#34D399", "#FF5C7A" )', None, F)
M("Peak Forecast Day", """
    VAR _t =
        TOPN (
            1,
            CALCULATETABLE ( VALUES ( Forecast[ForecastDate] ), Forecast[ForecastType] = "Future" ),
            [Forecast Demand], DESC
        )
    RETURN FORMAT ( MAXX ( _t, Forecast[ForecastDate] ), "ddd, d mmm" )""", None, F)
M("Peak Forecast Day Label", """
    VAR _t =
        TOPN (
            1,
            CALCULATETABLE ( VALUES ( Forecast[ForecastDate] ), Forecast[ForecastType] = "Future" ),
            [Forecast Demand], DESC
        )
    RETURN FORMAT ( SUMX ( _t, [Forecast Demand] ), "#,0" ) & " requests expected\"""", None, F)
M("Forecast Accuracy Label", '"MAPE " & FORMAT ( 1 - [Forecast Accuracy], "0.0%" ) & " · bias " & FORMAT ( [Forecast Bias], "+0.0%;-0.0%" )',
  None, F)

# ---- Allocation
F = "7. Allocation"
M("Current Drivers", "SUM ( Allocation[CurrentDriversAvg] )", DEC1, F)
M("Required Drivers", "SUM ( Allocation[RequiredDrivers] )", DEC1, F)
M("Driver Gap", "SUM ( Allocation[DriverGap] )", "+#,0.0;-#,0.0;0.0", F)
M("Driver Gap %", "DIVIDE ( [Driver Gap], [Required Drivers] )", "+0%;-0%;0%", F)
M("Drivers to Add", 'CALCULATE ( SUM ( Allocation[DriverGap] ), Allocation[Action] = "Add drivers" )', DEC1, F,
  "Extra concurrent drivers needed across zone x time-band slots")
M("Drivers to Release", '- CALCULATE ( SUM ( Allocation[DriverGap] ), Allocation[Action] = "Release / reposition" )', DEC1, F)
M("Drivers to Add Label", '"in " & FORMAT ( CALCULATE ( DISTINCTCOUNT ( Allocation[ZoneID] ), Allocation[Action] = "Add drivers" ), "0" ) & " zones · " & FORMAT ( [Drivers to Release], "#,0" ) & " to release"',
  None, F)
M("Weekly Revenue at Stake", "SUM ( Allocation[WeeklyRevenueAtStake] )", CUR, F)
M("Weekly Revenue at Stake (Text)", money_text("Weekly Revenue at Stake"), None, F)
M("Action Color", """
    SWITCH (
        SELECTEDVALUE ( Allocation[Action] ),
        "Add drivers", "#FF5C7A",
        "Release / reposition", "#2DD4BF",
        "#FFB020"
    )""", None, F)
M("Unfulfilled Rate (Alloc)", "DIVIDE ( SUM ( Allocation[Unfulfilled] ), SUM ( Allocation[Requests] ) )", PCT, F)

# ---- Funnel / selectors
F = "1. Demand"
M("Funnel Value", """
    SWITCH (
        SELECTEDVALUE ( 'Funnel Stage'[StageOrder] ),
        1, [Total Requests],
        2, [Total Requests] - [Unfulfilled Requests],
        3, [Total Requests] - [Unfulfilled Requests] - [Rider Cancellations],
        4, [Completed Rides]
    )""", INT, F)
M("Trend Value", """
    SWITCH (
        SELECTEDVALUE ( 'Trend Metric'[Metric], "Requests" ),
        "Requests", [Total Requests],
        "Completed", [Completed Rides],
        "GMV", [Net GMV],
        "Unfulfilled", [Unfulfilled Requests]
    )""", INT, F)
M("Trend 7D Avg", """
    AVERAGEX ( DATESINPERIOD ( 'Date'[Date], MAX ( 'Date'[Date] ), -7, DAY ), [Trend Value] )""", INT, F)
M("Trend Title", '"Daily " & LOWER ( SELECTEDVALUE ( \'Trend Metric\'[Metric], "Requests" ) ) & " · with 7-day moving average"',
  None, F)

# ---- Impact simulator
F = "7. Impact Simulator"
M("Reallocation %", "SELECTEDVALUE ( 'Reallocation Intensity'[Intensity], 0.6 )", "0%", F)
M("Recovered Rides", "[Unfulfilled Requests] * [Reallocation %] * 0.8 + [Rider Cancellations] * [Reallocation %] * 0.3", INT, F,
  "80% of unfulfilled + 30% of ETA-driven rider cancellations are recoverable at full intensity")
M("Projected Completion Rate", "DIVIDE ( [Completed Rides] + [Recovered Rides], [Total Requests] )", PCT, F)
M("Completion Uplift", "DIVIDE ( [Projected Completion Rate], [Completion Rate] ) - 1", "+0.0%;-0.0%;0.0%", F)
M("Projected Utilization", """
    DIVIDE (
        [Driver Busy Hours] + [Recovered Rides] * 34 / 60,
        [Driver Online Hours] - [Reallocation %] * 0.15 * [Driver Idle Hours]
    )""", PCT, F)
M("Utilization Uplift", "DIVIDE ( [Projected Utilization], [Fleet Utilization] ) - 1", "+0.0%;-0.0%;0.0%", F)
M("Projected Idle Time %", "1 - [Projected Utilization]", PCT, F)
M("Idle Time Reduction", "DIVIDE ( [Projected Idle Time %], [Idle Time %] ) - 1", "+0.0%;-0.0%;0.0%", F)
M("GMV Uplift", "[Recovered Rides] * [Avg Fare per Ride]", CUR, F)
M("GMV Uplift (Text)", money_text("GMV Uplift"), None, F)
M("Impact Current", """
    SWITCH (
        SELECTEDVALUE ( 'Impact Metric'[Order] ),
        1, [Completion Rate],
        2, [Fleet Utilization],
        3, [Idle Time %],
        4, [Fulfilment Gap %]
    )""", PCT, F)
M("Impact Projected", """
    SWITCH (
        SELECTEDVALUE ( 'Impact Metric'[Order] ),
        1, [Projected Completion Rate],
        2, [Projected Utilization],
        3, [Projected Idle Time %],
        4, DIVIDE ( [Unfulfilled Requests] * ( 1 - [Reallocation %] * 0.8 ), [Total Requests] )
    )""", PCT, F)
M("Completion Uplift Label", '"from " & FORMAT ( [Completion Rate], "0.0%" ) & " → " & FORMAT ( [Projected Completion Rate], "0.0%" )', None, F)
M("Utilization Uplift Label", '"from " & FORMAT ( [Fleet Utilization], "0.0%" ) & " → " & FORMAT ( [Projected Utilization], "0.0%" )', None, F)
M("Idle Reduction Label", '"idle " & FORMAT ( [Idle Time %], "0.0%" ) & " → " & FORMAT ( [Projected Idle Time %], "0.0%" )', None, F)
M("Recovered Rides Label", '"at " & FORMAT ( [Reallocation %], "0%" ) & " reallocation intensity"', None, F)
M("GMV Uplift Label", '"≈ " & FORMAT ( DIVIDE ( [GMV Uplift], [Days in Period] ) * 7, "₹#,0" ) & " per week"', None, F)
M("Static Muted", '"#8A91A3"', None, F)
M("Static Good", '"#34D399"', None, F)
M("Static Yellow", '"#FFC72C"', None, F)
M("Peak Share Label", 'FORMAT ( [Peak Hour Share], "0.0%" ) & " of requests in this hour"', None, "1. Demand")
M("Rain Uplift Label", '"rainy vs dry city-days"', None, "1. Demand")
M("Avg Surge Label", 'FORMAT ( [Surge Ride Share], "0%" ) & " of rides surge-priced"', None, "2. Revenue")
M("Coverage Label", '"driver hours vs need at 80% util."', None, "4. Supply & Fleet")

# ---- Report helpers (tiles, tooltip, grids)
F = "9. Narrative"
M("Label Revenue Stake", '"recoverable each week"', None, F)
M("Label Last7", '"requests in the last 7 days"', None, F)
M("Label Relative Lift", '"relative lift in completion rate"', None, F)
M("Insight D1", """
    VAR _zone = MAXX ( TOPN ( 1, VALUES ( Zone[Zone] ), [Total Requests], DESC ), Zone[Zone] )
    RETURN "Busiest zone: " & _zone & " · " & FORMAT ( [Peak Hour Share], "0.0%" ) & " of requests at peak\"""", None, F)
M("Insight D2", '"Rain lifts demand " & FORMAT ( [Rain Demand Uplift], "+0%;-0%" ) & " · weekends " & FORMAT ( [Weekend Share], "0%" )',
  None, F)
M("Insight U1", '"Drivers idle " & FORMAT ( [Idle Time %], "0.0%" ) & " of online time"', None, F)
M("Insight U2", '"Most idle at " & [Lowest Utilization Hour] & " · " & FORMAT ( [Rides per Driver Hour], "0.00" ) & " rides/driver-hr"',
  None, F)
M("Insight E1", '"≈ " & FORMAT ( [Recovered Rides], "#,0" ) & " rides recovered by re-allocation"', None, F)
M("Insight E2", '"Completion +" & FORMAT ( ( [Projected Completion Rate] - [Completion Rate] ) * 100, "0.0" ) & " pp · idle time " & FORMAT ( [Idle Time Reduction], "+0%;-0%" )',
  None, F)
M("Tooltip Zone Name", 'IF ( HASONEVALUE ( Zone[Zone] ), VALUES ( Zone[Zone] ) & " · " & VALUES ( Zone[City] ), "Multiple zones" )',
  None, F)
M("Hour Bar Color", """
    VAR _peak = CALCULATE ( [Peak Hour], ALLSELECTED ( 'Hour' ) )
    RETURN IF ( SELECTEDVALUE ( 'Hour'[HourLabel] ) = _peak, "#FFC72C", "#3A4256" )""", None, F)
M("Forecast Next 7 Grid", """
    VAR _first =
        CALCULATE (
            MIN ( Forecast[ForecastDate] ),
            Forecast[ForecastType] = "Future",
            REMOVEFILTERS ( Forecast[ForecastDay] ),
            REMOVEFILTERS ( Forecast[ForecastDate] )
        )
    VAR _d = MAX ( Forecast[ForecastDate] )
    RETURN
        IF ( _d >= _first && _d <= _first + 6, CALCULATE ( [Forecast Demand], Forecast[ForecastType] = "Future" ) )""",
  INT, "6. Forecast")
M("Forecast Grid Color", f"""
    VAR _v = [Forecast Next 7 Grid]
    VAR _max = CALCULATE ( MAXX ( SUMMARIZE ( Forecast, City[City], Forecast[ForecastDate] ), [Forecast Next 7 Grid] ), ALLSELECTED ( City ), ALLSELECTED ( Forecast[ForecastDay], Forecast[ForecastDate] ) )
    VAR _r = DIVIDE ( _v, _max )
    RETURN
        SWITCH (
            TRUE (),
            ISBLANK ( _v ), "#12161E",
            {ramp_switch},
            "{RAMP[-1]}"
        )""", None, "6. Forecast")
M("Forecast Grid Font", """
    VAR _max = CALCULATE ( MAXX ( SUMMARIZE ( Forecast, City[City], Forecast[ForecastDate] ), [Forecast Next 7 Grid] ), ALLSELECTED ( City ), ALLSELECTED ( Forecast[ForecastDay], Forecast[ForecastDate] ) )
    RETURN IF ( DIVIDE ( [Forecast Next 7 Grid], _max ) >= 0.62, "#111318", "#C9CED8" )""", None, "6. Forecast")


# ----------------------------------------------------------------------------- tables
tables = {}

tables["Trips"] = (
    [("RequestDate", "dateTime", dict(fmt="Short Date", hidden=True)),
     ("RequestHour", "int64", dict(hidden=True)),
     ("PickupZoneID", "int64", dict(hidden=True)),
     ("DropZoneID", "int64", dict(hidden=True)),
     ("CityDateKey", "string", dict(hidden=True)),
     ("VehicleType", "string", dict(desc="Bike Taxi, Auto, Cab Economy, Cab Premium, Bike Parcel")),
     ("TripStatus", "string", {}),
     ("CancellationReason", "string", {}),
     ("DriverID", "int64", dict(hidden=True)),
     ("RiderID", "int64", dict(hidden=True)),
     ("PickupETAMin", "double", dict(hidden=True, summarize="sum")),
     ("DistanceKm", "double", dict(hidden=True, summarize="sum")),
     ("DurationMin", "double", dict(hidden=True, summarize="sum")),
     ("SurgeMultiplier", "double", dict(fmt="0.00", summarize="none")),
     ("GrossFare", "double", dict(hidden=True, summarize="sum")),
     ("Discount", "double", dict(hidden=True, summarize="sum")),
     ("NetFare", "double", dict(hidden=True, summarize="sum")),
     ("PlatformCommission", "double", dict(hidden=True, summarize="sum")),
     ("PaymentMethod", "string", {}),
     ("RiderRating", "double", dict(hidden=True, summarize="none"))],
    csv_m("fact_trips.csv", [
        ("RequestDate", "type date"), ("RequestHour", "Int64.Type"), ("PickupZoneID", "Int64.Type"),
        ("DropZoneID", "Int64.Type"), ("CityDateKey", "type text"), ("VehicleType", "type text"),
        ("TripStatus", "type text"), ("CancellationReason", "type text"), ("DriverID", "Int64.Type"),
        ("RiderID", "Int64.Type"), ("PickupETAMin", "type number"), ("DistanceKm", "type number"),
        ("DurationMin", "type number"), ("SurgeMultiplier", "type number"), ("GrossFare", "type number"),
        ("Discount", "type number"), ("NetFare", "type number"), ("PlatformCommission", "type number"),
        ("PaymentMethod", "type text"), ("RiderRating", "type number")],
        ",\n        Result = Typed"),
    "Fact: one row per ride request (Dec 2025 – Nov 2026)")

tables["Supply"] = (
    [("SupplyDate", "dateTime", dict(fmt="Short Date", hidden=True)),
     ("SupplyHour", "int64", dict(hidden=True)),
     ("ZoneID", "int64", dict(hidden=True)),
     ("OnlineMinutes", "double", dict(hidden=True, summarize="sum")),
     ("BusyMinutes", "double", dict(hidden=True, summarize="sum")),
     ("IdleMinutes", "double", dict(hidden=True, summarize="sum")),
     ("CityDateKey", "string", dict(hidden=True))],
    csv_m("fact_supply.csv", [
        ("SupplyDate", "type date"), ("SupplyHour", "Int64.Type"), ("ZoneID", "Int64.Type"),
        ("OnlineMinutes", "type number"), ("BusyMinutes", "type number"), ("IdleMinutes", "type number"),
        ("CityDateKey", "type text")], ",\n        Result = Typed"),
    "Fact: driver supply minutes per zone x day x hour")

tables["Zone"] = (
    [("ZoneID", "int64", dict(hidden=True)),
     ("City", "string", dict(hidden=True)),
     ("Zone", "string", {}),
     ("ZoneType", "string", {}),
     ("Latitude", "double", dict(category="Latitude", hidden=True)),
     ("Longitude", "double", dict(category="Longitude", hidden=True)),
     ("Region", "string", dict(hidden=True)),
     ("Zone & City", "string", {})],
    csv_m("dim_zone.csv", [
        ("ZoneID", "Int64.Type"), ("City", "type text"), ("Zone", "type text"), ("ZoneType", "type text"),
        ("Latitude", "type number"), ("Longitude", "type number"), ("Region", "type text")],
        ',\n        Result = Table.AddColumn(Typed, "Zone & City", each [Zone] & " · " & [City], type text)'),
    "Dimension: 48 operating zones across 8 cities")

tables["City"] = (
    [("City", "string", {}),
     ("Region", "string", {}),
     ("CityTier", "string", {})],
    """
    let
        Source = Csv.Document(File.Contents(DataFolder & "dim_zone.csv"), [Delimiter = ",", Encoding = 65001, QuoteStyle = QuoteStyle.Csv]),
        Promoted = Table.PromoteHeaders(Source, [PromoteAllScalars = true]),
        Cities = Table.Distinct(Table.SelectColumns(Promoted, {"City", "Region"})),
        Typed = Table.TransformColumnTypes(Cities, {{"City", type text}, {"Region", type text}}),
        Result = Table.AddColumn(Typed, "CityTier", each if List.Contains({"Bengaluru", "Delhi NCR", "Mumbai", "Hyderabad", "Chennai"}, [City]) then "Metro" else "Tier 1", type text)
    in
        Result
    """, "Dimension: city")

tables["Driver"] = (
    [("DriverID", "int64", dict(hidden=True)),
     ("DriverName", "string", {}),
     ("City", "string", dict(hidden=True)),
     ("VehicleType", "string", dict(hidden=True)),
     ("JoinDate", "dateTime", dict(fmt="Short Date")),
     ("ProfileRating", "double", dict(fmt="0.00", summarize="none")),
     ("TenureDays", "int64", dict(hidden=True)),
     ("TenureBand", "string", dict(sort_by="TenureBandSort")),
     ("TenureBandSort", "int64", dict(hidden=True)),
     ("DriverTier", "string", {})],
    csv_m("dim_driver.csv", [
        ("DriverID", "Int64.Type"), ("DriverName", "type text"), ("City", "type text"), ("VehicleType", "type text"),
        ("JoinDate", "type date"), ("ProfileRating", "type number"), ("TenureDays", "Int64.Type"),
        ("TenureBand", "type text"), ("TenureBandSort", "Int64.Type"), ("DriverTier", "type text")],
        ",\n        Result = Typed"),
    "Dimension: driver partners")

tables["Weather"] = (
    [("CityDateKey", "string", dict(hidden=True)),
     ("City", "string", dict(hidden=True)),
     ("Date", "dateTime", dict(fmt="Short Date", hidden=True)),
     ("WeatherCondition", "string", dict(sort_by="WeatherSort")),
     ("AvgTempC", "double", dict(fmt="0.0", summarize="none")),
     ("RainfallMM", "double", dict(fmt="0.0", summarize="none")),
     ("WeatherSort", "int64", dict(hidden=True)),
     ("IsRainy", "string", {})],
    csv_m("dim_weather.csv", [
        ("CityDateKey", "type text"), ("City", "type text"), ("Date", "type date"), ("WeatherCondition", "type text"),
        ("AvgTempC", "type number"), ("RainfallMM", "type number"), ("WeatherSort", "Int64.Type"),
        ("IsRainy", "type text")], ",\n        Result = Typed"),
    "Dimension: daily weather per city")

tables["Forecast"] = (
    [("City", "string", dict(hidden=True)),
     ("ForecastDate", "dateTime", dict(fmt="d mmm")),
     ("ForecastType", "string", {}),
     ("WeatherCondition", "string", {}),
     ("ActualRequests", "double", dict(hidden=True, summarize="sum")),
     ("Forecast", "double", dict(hidden=True, summarize="sum")),
     ("ForecastLower", "double", dict(hidden=True, summarize="sum")),
     ("ForecastUpper", "double", dict(hidden=True, summarize="sum")),
     ("ForecastDay", "string", dict(sort_by="ForecastDate"))],
    csv_m("fact_forecast.csv", [
        ("City", "type text"), ("ForecastDate", "type date"), ("ForecastType", "type text"),
        ("WeatherCondition", "type text"), ("ActualRequests", "type number"), ("Forecast", "type number"),
        ("ForecastLower", "type number"), ("ForecastUpper", "type number")],
        ',\n        Result = Table.AddColumn(Typed, "ForecastDay", each Date.ToText([ForecastDate], "ddd dd MMM", "en-US"), type text)'),
    "Fact: gradient-boosting daily demand forecast per city (8-week backtest + 14-day horizon)")

tables["Allocation"] = (
    [("ZoneID", "int64", dict(hidden=True)),
     ("TimeBand", "string", dict(sort_by="BandSort")),
     ("BandSort", "int64", dict(hidden=True)),
     ("Requests", "int64", dict(hidden=True, summarize="sum")),
     ("Completed", "int64", dict(hidden=True, summarize="sum")),
     ("Unfulfilled", "int64", dict(hidden=True, summarize="sum")),
     ("UnfulfilledRate", "double", dict(hidden=True, fmt="0.0%")),
     ("CurrentDriversAvg", "double", dict(hidden=True, summarize="sum")),
     ("ForecastRequestsPerHr", "double", dict(hidden=True, summarize="sum")),
     ("RequiredDrivers", "double", dict(hidden=True, summarize="sum")),
     ("DriverGap", "double", dict(hidden=True, summarize="sum")),
     ("GapPct", "double", dict(hidden=True, fmt="0%")),
     ("Action", "string", {}),
     ("AvgFare", "double", dict(hidden=True)),
     ("WeeklyRevenueAtStake", "double", dict(hidden=True, summarize="sum"))],
    csv_m("fact_allocation.csv", [
        ("ZoneID", "Int64.Type"), ("TimeBand", "type text"), ("BandSort", "Int64.Type"), ("Requests", "Int64.Type"),
        ("Completed", "Int64.Type"), ("Unfulfilled", "Int64.Type"), ("UnfulfilledRate", "type number"),
        ("CurrentDriversAvg", "type number"), ("ForecastRequestsPerHr", "type number"),
        ("RequiredDrivers", "type number"), ("DriverGap", "type number"), ("GapPct", "type number"),
        ("Action", "type text"), ("AvgFare", "type number"), ("WeeklyRevenueAtStake", "type number")],
        ",\n        Result = Typed"),
    "Fact: driver re-allocation recommendations per zone x time band (based on last 28 days + forecast)")

tables["Date"] = (
    [("Date", "dateTime", dict(fmt="d mmm yyyy", key=True)),
     ("Year", "int64", {}),
     ("Quarter", "string", {}),
     ("MonthNo", "int64", dict(hidden=True)),
     ("Month", "string", dict(sort_by="MonthNo")),
     ("MonthYear", "string", dict(sort_by="MonthYearKey")),
     ("MonthYearKey", "int64", dict(hidden=True)),
     ("WeekStart", "dateTime", dict(fmt="d mmm")),
     ("DayOfWeekNo", "int64", dict(hidden=True)),
     ("DayName", "string", dict(sort_by="DayOfWeekNo")),
     ("DayShort", "string", dict(sort_by="DayOfWeekNo")),
     ("DayType", "string", {})],
    """
    let
        StartDate = #date(2025, 12, 1),
        EndDate = #date(2026, 11, 30),
        Dates = List.Dates(StartDate, Duration.Days(EndDate - StartDate) + 1, #duration(1, 0, 0, 0)),
        Base = Table.FromList(Dates, Splitter.SplitByNothing(), {"Date"}),
        Typed = Table.TransformColumnTypes(Base, {{"Date", type date}}),
        AddYear = Table.AddColumn(Typed, "Year", each Date.Year([Date]), Int64.Type),
        AddQuarter = Table.AddColumn(AddYear, "Quarter", each "Q" & Text.From(Date.QuarterOfYear([Date])), type text),
        AddMonthNo = Table.AddColumn(AddQuarter, "MonthNo", each Date.Month([Date]), Int64.Type),
        AddMonth = Table.AddColumn(AddMonthNo, "Month", each Date.ToText([Date], "MMM", "en-US"), type text),
        AddMonthYear = Table.AddColumn(AddMonth, "MonthYear", each Date.ToText([Date], "MMM yyyy", "en-US"), type text),
        AddMonthYearKey = Table.AddColumn(AddMonthYear, "MonthYearKey", each Date.Year([Date]) * 100 + Date.Month([Date]), Int64.Type),
        AddWeekStart = Table.AddColumn(AddMonthYearKey, "WeekStart", each Date.StartOfWeek([Date], Day.Monday), type date),
        AddDowNo = Table.AddColumn(AddWeekStart, "DayOfWeekNo", each Date.DayOfWeek([Date], Day.Monday) + 1, Int64.Type),
        AddDayName = Table.AddColumn(AddDowNo, "DayName", each Date.ToText([Date], "dddd", "en-US"), type text),
        AddDayShort = Table.AddColumn(AddDayName, "DayShort", each Date.ToText([Date], "ddd", "en-US"), type text),
        Result = Table.AddColumn(AddDayShort, "DayType", each if [DayOfWeekNo] >= 6 then "Weekend" else "Weekday", type text)
    in
        Result
    """, "Dimension: calendar (marked as date table)")

tables["Hour"] = (
    [("Hour", "int64", dict(hidden=False)),
     ("HourLabel", "string", dict(sort_by="Hour")),
     ("Hour24", "string", dict(sort_by="Hour")),
     ("TimeBand", "string", dict(sort_by="BandSort")),
     ("BandSort", "int64", dict(hidden=True))],
    """
    let
        Source = Table.FromList({0..23}, Splitter.SplitByNothing(), {"Hour"}),
        Typed = Table.TransformColumnTypes(Source, {{"Hour", Int64.Type}}),
        AddLabel = Table.AddColumn(Typed, "HourLabel", each
            if [Hour] = 0 then "12 AM" else if [Hour] < 12 then Text.From([Hour]) & " AM"
            else if [Hour] = 12 then "12 PM" else Text.From([Hour] - 12) & " PM", type text),
        Add24 = Table.AddColumn(AddLabel, "Hour24", each Text.PadStart(Text.From([Hour]), 2, "0") & ":00", type text),
        AddBand = Table.AddColumn(Add24, "TimeBand", each
            if [Hour] < 5 then "Late Night" else if [Hour] < 8 then "Early Morning" else if [Hour] < 11 then "Morning Peak"
            else if [Hour] < 16 then "Midday" else if [Hour] < 21 then "Evening Peak" else "Night", type text),
        Result = Table.AddColumn(AddBand, "BandSort", each
            if [Hour] < 5 then 0 else if [Hour] < 8 then 1 else if [Hour] < 11 then 2
            else if [Hour] < 16 then 3 else if [Hour] < 21 then 4 else 5, Int64.Type)
    in
        Result
    """, "Dimension: hour of day and time bands")

# calculated (DAX) helper tables
calc_tables = {
    "Funnel Stage": ([("Stage", "string", dict(sort_by="StageOrder")), ("StageOrder", "int64", dict(hidden=True))],
                     'DATATABLE ( "Stage", STRING, "StageOrder", INTEGER, { { "Ride requested", 1 }, { "Driver matched", 2 }, { "Rider waited", 3 }, { "Ride completed", 4 } } )'),
    "Trend Metric": ([("Metric", "string", dict(sort_by="Order")), ("Order", "int64", dict(hidden=True))],
                     'DATATABLE ( "Metric", STRING, "Order", INTEGER, { { "Requests", 1 }, { "Completed", 2 }, { "GMV", 3 }, { "Unfulfilled", 4 } } )'),
    "Impact Metric": ([("Metric", "string", dict(sort_by="Order")), ("Order", "int64", dict(hidden=True))],
                      'DATATABLE ( "Metric", STRING, "Order", INTEGER, { { "Completion rate", 1 }, { "Fleet utilisation", 2 }, { "Idle time", 3 }, { "Unfulfilled rate", 4 } } )'),
    "Reallocation Intensity": ([("Intensity", "double", dict(fmt="0%", hidden=True)), ("Level", "string", dict(sort_by="Intensity"))],
                               'SELECTCOLUMNS ( GENERATESERIES ( 0, 10, 1 ), "Intensity", [Value] / 10, "Level", FORMAT ( [Value] * 10, "0" ) & "%" )'),
}

# ----------------------------------------------------------------------------- write TMDL
def write(path, text):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8", newline="\n")

import shutil
if SM.exists():
    shutil.rmtree(SM)

table_files = {}
for tname, (cols, m_code, desc) in tables.items():
    parts = [f"/// {desc}", f"table {q(tname)}", f"{T}lineageTag: {tag(tname)}"]
    if tname == "Date":
        parts.append(f"{T}dataCategory: Time")
    parts.append("")
    body = []
    for name, dtype, opts in cols:
        body.append(col(tname, name, dtype, **opts))
    body.append(m_partition(tname, m_code))
    body.append(f"{T}annotation PBI_ResultType = Table\n")
    table_files[tname] = "\n".join(parts) + "\n" + "\n".join(body)

for tname, (cols, dax) in calc_tables.items():
    parts = [f"table {q(tname)}", f"{T}lineageTag: {tag(tname)}", ""]
    body = [col(tname, n, d, calc=True, **o) for n, d, o in cols]
    body.append(calc_partition(tname, dax))
    table_files[tname] = "\n".join(parts) + "\n" + "\n".join(body)

# measures table
mt = ["/// Central home for every DAX measure, organised in display folders",
      "table 'Key Measures'", f"{T}lineageTag: {tag('Key Measures')}", ""]
for (table, name, expr, fmt, folder, desc) in MEASURES:
    lines = []
    if desc:
        lines.append(f"{T}/// {desc}")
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
mt.append(col("Key Measures", "_", "string", hidden=True, calc=True, source="_"))
mt.append(calc_partition("Key Measures", 'ROW ( "_", BLANK () )'))
table_files["Key Measures"] = "\n".join(mt)

for tname, text in table_files.items():
    write(DEF / "tables" / f"{tname}.tmdl", text)

RELS = [
    ("Trips", "PickupZoneID", "Zone", "ZoneID"),
    ("Trips", "RequestDate", "Date", "Date"),
    ("Trips", "RequestHour", "Hour", "Hour"),
    ("Trips", "DriverID", "Driver", "DriverID"),
    ("Trips", "CityDateKey", "Weather", "CityDateKey"),
    ("Supply", "ZoneID", "Zone", "ZoneID"),
    ("Supply", "SupplyDate", "Date", "Date"),
    ("Supply", "SupplyHour", "Hour", "Hour"),
    ("Supply", "CityDateKey", "Weather", "CityDateKey"),
    ("Zone", "City", "City", "City"),
    ("Forecast", "City", "City", "City"),
    ("Allocation", "ZoneID", "Zone", "ZoneID"),
]
rel_txt = []
for ft, fc, tt, tc in RELS:
    rel_txt.append(f"relationship {tag('rel', ft, fc, tt, tc)}\n{T}fromColumn: {q(ft)}.{q(fc)}\n{T}toColumn: {q(tt)}.{q(tc)}\n")
write(DEF / "relationships.tmdl", "\n".join(rel_txt))

write(DEF / "expressions.tmdl",
      f'expression DataFolder = "{DATA_FOLDER}" meta [IsParameterQuery = true, Type = "Text", IsParameterQueryRequired = true]\n'
      f"{T}lineageTag: {tag('expr', 'DataFolder')}\n\n{T}annotation PBI_ResultType = Text\n")

order = ["DataFolder"] + list(tables.keys())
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
    """) + "\n" + "\n".join(f"ref table {q(t)}" for t in ["Key Measures"] + list(tables) + list(calc_tables)) + "\n")

write(DEF / "database.tmdl", "database\n\tcompatibilityLevel: 1600\n")

write(SM / "definition.pbism", json.dumps({
    "$schema": "https://developer.microsoft.com/json-schemas/fabric/item/semanticModel/definitionProperties/1.0.0/schema.json",
    "version": "4.0",
    "settings": {}
}, indent=2))
write(SM / ".platform", json.dumps({
    "$schema": "https://developer.microsoft.com/json-schemas/fabric/gitIntegration/platformProperties/2.0.0/schema.json",
    "metadata": {"type": "SemanticModel", "displayName": NAME},
    "config": {"version": "2.0", "logicalId": tag("logical", "sm")}
}, indent=2))

print(f"tables: {len(table_files)}  measures: {len(MEASURES)}  relationships: {len(RELS)}")
