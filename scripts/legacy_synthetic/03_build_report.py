"""
Builds the PBIR report (pages, visuals, theme, designed page backgrounds) for
Rapido Ride Intelligence.  Output: <root>/Rapido Ride Intelligence.Report/
"""
import hashlib
import json
import math
import shutil
from pathlib import Path

import pandas as pd
from PIL import Image, ImageDraw, ImageFilter, ImageFont

ROOT = Path(__file__).resolve().parents[1]
NAME = "Rapido Ride Intelligence"
RP = ROOT / f"{NAME}.Report"
DEFN = RP / "definition"
RES = RP / "StaticResources" / "RegisteredResources"

W, H = 1280, 720
SC = 2  # background render scale

# ----------------------------------------------------------------------------- palette
BG = "#0B0D12"
PANEL = "#12161E"
PANEL2 = "#171C26"
BORDER = "#232937"
TEXT = "#E8EAF0"
MUTED = "#8A91A3"
DIM = "#5B6170"
YELLOW = "#FFC72C"
TEAL = "#2DD4BF"
CORAL = "#FF5C7A"
VIOLET = "#8B8CFF"
SKY = "#38BDF8"
AMBER = "#FFB020"
GREEN = "#34D399"

FONT = {
    "reg": r"C:\Windows\Fonts\segoeui.ttf",
    "semi": r"C:\Windows\Fonts\seguisb.ttf",
    "bold": r"C:\Windows\Fonts\segoeuib.ttf",
    "light": r"C:\Windows\Fonts\segoeuil.ttf",
    "bi": r"C:\Windows\Fonts\segoeuiz.ttf",
    "black": r"C:\Windows\Fonts\seguibl.ttf",
    "icon": r"C:\Windows\Fonts\SegoeIcons.ttf",
}

def uid(*parts):
    return hashlib.md5("|".join(map(str, parts)).encode()).hexdigest()[:20]

# ----------------------------------------------------------------------------- expression helpers
def lit(v):
    return {"expr": {"Literal": {"Value": v}}}

def s(v):
    return lit("'" + str(v).replace("'", "''") + "'")

def n(v):
    return lit(f"{v}D")

def i(v):
    return lit(f"{v}L")

def b(v):
    return lit("true" if v else "false")

def c(hexv):
    return {"solid": {"color": s(hexv)}}

def mexpr(m, t="Key Measures"):
    return {"Measure": {"Expression": {"SourceRef": {"Entity": t}}, "Property": m}}

def cexpr(t, col):
    return {"Column": {"Expression": {"SourceRef": {"Entity": t}}, "Property": col}}

def mc(m):
    """colour from a measure (field-value conditional formatting)"""
    return {"solid": {"color": {"expr": mexpr(m)}}}

def mtext(m):
    return {"expr": mexpr(m)}

def M(name):
    return ("m", name)

def C(table, col):
    return ("c", table, col)

def qref(f):
    return f"Key Measures.{f[1]}" if f[0] == "m" else f"{f[1]}.{f[2]}"

def proj(f, display=None):
    if f[0] == "m":
        p = {"field": mexpr(f[1]), "queryRef": qref(f), "nativeQueryRef": f[1]}
    else:
        p = {"field": cexpr(f[1], f[2]), "queryRef": qref(f), "nativeQueryRef": f[2]}
    if display:
        p["displayName"] = display
    return p

def fexpr(f):
    return mexpr(f[1]) if f[0] == "m" else cexpr(f[1], f[2])

def scope(table, col, value):
    return {"data": [{"scopeId": {"Comparison": {"ComparisonKind": 0, "Left": cexpr(table, col),
                                                 "Right": {"Literal": {"Value": "'" + value + "'"}}}}}]}

WILD = {"data": [{"dataViewWildcard": {"matchingOption": 1}}]}

def wild_meta(f):
    return {"data": [{"dataViewWildcard": {"matchingOption": 1}}], "metadata": qref(f)}

def obj(props, selector=None):
    o = {"properties": props}
    if selector is not None:
        o["selector"] = selector
    return o

# ----------------------------------------------------------------------------- page / visual model
class Page:
    def __init__(self, key, display, title=None, slicers=("date", "city", "vehicle"), kind="normal",
                 width=W, height=H):
        self.key = key
        self.name = uid("page", key)
        self.display = display
        self.title = title
        self.slicers = slicers
        self.kind = kind
        self.width, self.height = width, height
        self.visuals = []
        self.panels = []          # (x, y, w, h, style)
        self.art = []             # callables(draw, img) for extra background art
        self.z = 0

    def add(self, vtype, x, y, w, h, roles=None, objects=None, vco=None, sort=None, title=None,
            subtitle=None, sync=None, header=False, extra=None, name_hint=None, tooltip_page=None):
        self.z += 1
        visual = {"visualType": vtype}
        if roles:
            visual["query"] = {"queryState": {r: {"projections": [f if isinstance(f, dict) else proj(f) for f in fs]}
                                              for r, fs in roles.items()}}
            if sort:
                visual["query"]["sortDefinition"] = {
                    "sort": [{"field": fexpr(f), "direction": d} for f, d in sort], "isDefaultSort": False}
        if objects:
            visual["objects"] = objects
        cont = {
            "background": [obj({"show": b(False)})],
            "border": [obj({"show": b(False)})],
            "dropShadow": [obj({"show": b(False)})],
            "visualHeader": [obj({"show": b(header)})],
        }
        if title is None:
            cont["title"] = [obj({"show": b(False)})]
        else:
            t = {"show": b(True), "fontColor": c(TEXT), "fontSize": n(11), "fontFamily": s("Segoe UI Semibold"),
                 "alignment": s("left")}
            t["text"] = mtext(title[1]) if isinstance(title, tuple) else s(title)
            cont["title"] = [obj(t)]
        if subtitle:
            st = {"show": b(True), "fontColor": c(MUTED), "fontSize": n(8), "fontFamily": s("Segoe UI")}
            st["text"] = mtext(subtitle[1]) if isinstance(subtitle, tuple) else s(subtitle)
            cont["subTitle"] = [obj(st)]
        if tooltip_page:
            cont["visualTooltip"] = [obj({"show": b(True), "type": s("ReportPage"), "section": s(tooltip_page)})]
        if vco:
            cont.update(vco)
        visual["visualContainerObjects"] = cont
        visual["drillFilterOtherVisuals"] = True
        if sync:
            visual["syncGroup"] = {"groupName": sync, "fieldChanges": True, "filterChanges": True}
        if extra:
            visual.update(extra)
        v = {
            "$schema": "https://developer.microsoft.com/json-schemas/fabric/item/report/definition/visualContainer/2.4.0/schema.json",
            "name": uid(self.key, name_hint or "", self.z, vtype),
            "position": {"x": round(x, 2), "y": round(y, 2), "z": self.z * 100, "height": round(h, 2),
                         "width": round(w, 2), "tabOrder": self.z * 100},
            "visual": visual,
        }
        self.visuals.append(v)
        return v

    def panel(self, x, y, w, h, style="panel"):
        self.panels.append((x, y, w, h, style))


# ----------------------------------------------------------------------------- reusable visual builders
CARD_VALUE = lambda size=21, color=None, measure_color=None: {
    "labels": [obj({"color": mc(measure_color) if measure_color else c(color or "#FFFFFF"),
                    "fontSize": n(size), "fontFamily": s("Segoe UI Semibold"), "labelDisplayUnits": n(0)})],
    "categoryLabels": [obj({"show": b(False)})],
    "wordWrap": [obj({"show": b(True)})],
}

def card(page, x, y, w, h, measure, size=21, color=None, measure_color=None, label=None, label_size=9):
    vco = {}
    title = None
    if label:
        title = label
    v = page.add("card", x, y, w, h, roles={"Values": [M(measure)]},
                 objects=CARD_VALUE(size, color, measure_color), title=title, name_hint=f"card-{measure}")
    if label:
        v["visual"]["visualContainerObjects"]["title"] = [obj({
            "show": b(True), "text": s(label), "fontColor": c(MUTED), "fontSize": n(label_size),
            "fontFamily": s("Segoe UI"), "alignment": s("center")})]
    v["visual"]["visualContainerObjects"]["padding"] = [obj({"top": n(4), "bottom": n(0), "left": n(6), "right": n(6)})]
    return v


def sparkline(page, x, y, w, h, measure, color=YELLOW):
    return page.add("areaChart", x, y, w, h,
                    roles={"Category": [C("Date", "WeekStart")], "Y": [M(measure)]},
                    objects={
                        "categoryAxis": [obj({"show": b(False)})],
                        "valueAxis": [obj({"show": b(False), "gridlineShow": b(False)})],
                        "legend": [obj({"show": b(False)})],
                        "lineStyles": [obj({"strokeWidth": n(1.5), "showMarker": b(False)})],
                        "dataPoint": [obj({"fill": c(color)})],
                    },
                    vco={"padding": [obj({"top": n(0), "bottom": n(0), "left": n(0), "right": n(0)})]},
                    name_hint=f"spark-{measure}")


def kpi(page, x, y, w, h, label, value, delta_label=None, delta_color=None, spark=None, value_size=21,
        mini=None, sub_color=MUTED):
    """KPI tile: panel (background art) + value card + delta/sub-label card + sparkline or mini chart."""
    page.panel(x, y, w, h, "kpi")
    card(page, x, y + 6, w, 62, value, size=value_size, label=label)
    if delta_label:
        card(page, x, y + 62, w, 22, delta_label, size=8.5,
             measure_color=delta_color, color=sub_color if not delta_color else None)
    if spark:
        sparkline(page, x + 12, y + 84, w - 24, h - 90, spark)
    if mini:
        mini(page, x + 12, y + 84, w - 24, h - 90)


def kpi_std(page, x, y, w, h, label, measure, value=None, spark=True, **kw):
    kpi(page, x, y, w, h, label, value or measure, f"{measure} Delta Label", f"{measure} Delta Color",
        f"{measure} Spark" if spark else None, **kw)


AXIS_OFF = {"categoryAxis": [obj({"show": b(False)})], "valueAxis": [obj({"show": b(False)})],
            "legend": [obj({"show": b(False)})]}


def chart_common(legend=False, labels=False, legend_pos="Top", cat_axis=True, val_axis=True, gridlines=True):
    o = {
        "legend": [obj({"show": b(legend), "position": s(legend_pos), "labelColor": c("#AEB4C2"), "fontSize": n(8),
                          "showTitle": b(False)})],
        "categoryAxis": [obj({"show": b(cat_axis), "labelColor": c(MUTED), "fontSize": n(8),
                              "showAxisTitle": b(False), "gridlineShow": b(False)})],
        "valueAxis": [obj({"show": b(val_axis), "labelColor": c(MUTED), "fontSize": n(8), "showAxisTitle": b(False),
                           "gridlineShow": b(gridlines), "gridlineColor": c("#222836"),
                           "gridlineStyle": s("dotted")})],
    }
    if labels:
        o["labels"] = [obj({"show": b(True), "color": c(TEXT), "fontSize": n(8)})]
    return o


def series_colors(pairs):
    return [obj({"fill": c(col)}, {"metadata": qref(f)}) for f, col in pairs]


def bar(page, x, y, w, h, cat, val, title, subtitle=None, color=YELLOW, horizontal=True, color_measure=None,
        tooltips=None, sort_desc=True, labels=True):
    o = chart_common(labels=labels, val_axis=not horizontal, gridlines=not horizontal)
    if horizontal:
        o["valueAxis"] = [obj({"show": b(False), "gridlineShow": b(False)})]
    o["dataPoint"] = [obj({"fill": c(color)})]
    if color_measure:
        o["dataPoint"].append(obj({"fill": mc(color_measure)}, WILD))
    roles = {"Category": [cat], "Y": [val]}
    if tooltips:
        roles["Tooltips"] = tooltips
    sort = [(val, "Descending")] if sort_desc else [(cat, "Ascending")]
    return page.add("clusteredBarChart" if horizontal else "clusteredColumnChart", x, y, w, h, roles=roles,
                    objects=o, title=title, subtitle=subtitle, sort=sort, header=True)


def nav_buttons(page):
    for idx, (key, label, _icon) in enumerate(NAV):
        y = NAV_Y0 + idx * NAV_STEP
        target = PAGES[key].name
        page.add("actionButton", 12, y, 172, NAV_H,
                 objects={
                     "icon": [obj({"show": b(False)}, {"id": "default"})],
                     "text": [obj({"show": b(False)}, {"id": "default"})],
                     "fill": [obj({"show": b(True), "fillColor": c("#FFFFFF"), "transparency": n(100)}, {"id": "default"}),
                              obj({"show": b(True), "fillColor": c("#FFFFFF"), "transparency": n(94)}, {"id": "hover"})],
                     "outline": BTN_OUTLINE_OFF, "border": [obj({"show": b(False)})], "background": [obj({"show": b(False)})],
                     "glow": [obj({"show": b(False)})],
                 },
                 vco={"visualLink": [obj({"show": b(True), "type": s("PageNavigation"), "navigationSection": s(target),
                                          "tooltip": s(f"Go to {label}")})]},
                 name_hint=f"nav-{key}")


def link_button(page, x, y, w, h, target_key, tip):
    page.add("actionButton", x, y, w, h,
             objects={
                 "icon": [obj({"show": b(False)}, {"id": "default"})],
                 "text": [obj({"show": b(False)}, {"id": "default"})],
                 "fill": [obj({"show": b(True), "fillColor": c("#FFFFFF"), "transparency": n(100)}, {"id": "default"}),
                          obj({"show": b(True), "fillColor": c(YELLOW), "transparency": n(90)}, {"id": "hover"})],
                 "outline": BTN_OUTLINE_OFF, "border": [obj({"show": b(False)})], "background": [obj({"show": b(False)})],
                     "glow": [obj({"show": b(False)})],
             },
             vco={"visualLink": [obj({"show": b(True), "type": s("PageNavigation"),
                                      "navigationSection": s(PAGES[target_key].name), "tooltip": s(tip)})]},
             name_hint=f"link-{target_key}-{x}-{y}")


BTN_OUTLINE_OFF = [obj({"show": b(False)})] + [obj({"show": b(False)}, {"id": st}) for st in ("default", "hover", "press", "selected")]

SLICER_ITEMS = {"items": [obj({"fontColor": c(TEXT), "background": c(PANEL), "textSize": n(9),
                               "fontFamily": s("Segoe UI")})]}

def slicer_header(text):
    return [obj({"show": b(True), "fontColor": c(MUTED), "textSize": n(8), "fontFamily": s("Segoe UI Semibold"),
                 "outlineStyle": i(0), "text": s(text)})]


def header(page):
    """Title, dynamic subtitle and synced slicers."""
    page.add("textbox", 206, 4, 560, 46, objects={"general": [obj({"paragraphs": [
        {"textRuns": [{"value": page.title, "textStyle": {"fontFamily": "Segoe UI Semibold", "fontSize": "18pt",
                                                           "color": "#FFFFFF"}}]}]})]},
        name_hint="title")
    page.add("multiRowCard", 206, 44, 600, 24, roles={"Values": [M("Header Subtitle")]},
             objects={"card": [obj({"barShow": b(False), "outlineStyle": i(0), "cardPadding": n(0),
                                     "cardBackground": c(BG)})],
                      "dataLabels": [obj({"color": c(MUTED), "fontSize": n(9), "fontFamily": s("Segoe UI")})],
                      "cardTitle": [obj({"color": c(MUTED), "fontSize": n(9), "fontFamily": s("Segoe UI"), "bold": b(False)})],
                      "categoryLabels": [obj({"show": b(False)})]},
             vco={"padding": [obj({"top": n(0), "bottom": n(0), "left": n(4), "right": n(0)})]},
             name_hint="subtitle")
    slots = {"date": (780, 200), "city": (990, 130), "vehicle": (1128, 140)}
    if page.slicers == ("city",):
        slots = {"city": (1098, 170)}
    for key in page.slicers:
        x, w = slots[key]
        page.panel(x, 8, w, 56, "slicer")
        if key == "date":
            page.add("slicer", x + 4, 10, w - 8, 52, roles={"Values": [proj(C("Date", "Date"), "Date range")]},
                     objects={"data": [obj({"mode": s("Between")})], "header": slicer_header("Date range"),
                              "date": [obj({"fontColor": c(TEXT), "textSize": n(8), "background": c(PANEL)})],
                              "slider": [obj({"show": b(True), "color": c(YELLOW)})], **SLICER_ITEMS},
                     sync="DateRange", name_hint="slicer-date")
        elif key == "city":
            page.add("slicer", x + 4, 10, w - 8, 52, roles={"Values": [proj(C("City", "City"), "City")]},
                     objects={"data": [obj({"mode": s("Dropdown")})], "header": slicer_header("City"),
                              "selection": [obj({"selectAllCheckboxEnabled": b(True), "singleSelect": b(False)})],
                              **SLICER_ITEMS},
                     sync="City", name_hint="slicer-city")
        elif key == "vehicle":
            page.add("slicer", x + 4, 10, w - 8, 52,
                     roles={"Values": [proj(C("Trips", "VehicleType"), "Vehicle")]},
                     objects={"data": [obj({"mode": s("Dropdown")})], "header": slicer_header("Vehicle"),
                              "selection": [obj({"selectAllCheckboxEnabled": b(True), "singleSelect": b(False)})],
                              **SLICER_ITEMS},
                     sync="Vehicle", name_hint="slicer-vehicle")


def row6(y, h=112):
    w = (1056 - 5 * 12) / 6
    return [(212 + k * (w + 12), y, w, h) for k in range(6)]


# ----------------------------------------------------------------------------- pages
NAV = [("home", "Home", "E80F"), ("overview", "Overview", "ECA5"), ("demand", "Demand", "E9D2"),
       ("fleet", "Fleet & Supply", "E804"), ("zones", "Zones & Gaps", "E707"), ("forecast", "AI Forecast", "F133"),
       ("revenue", "Revenue & CX", "E8C7"), ("impact", "Impact & Insights", "EA80")]
NAV_Y0, NAV_STEP, NAV_H = 138, 46, 38

PAGES = {
    "home": Page("home", "Home", slicers=()),
    "overview": Page("overview", "Executive Overview", "Executive Overview"),
    "demand": Page("demand", "Demand Intelligence", "Demand Intelligence"),
    "fleet": Page("fleet", "Fleet & Supply", "Fleet & Supply Performance"),
    "zones": Page("zones", "Zones & Supply Gaps", "Zones & Supply Gaps"),
    "forecast": Page("forecast", "AI Demand Forecast", "AI Demand Forecast & Driver Allocation", slicers=("city",)),
    "revenue": Page("revenue", "Revenue & Rider Experience", "Revenue & Rider Experience"),
    "impact": Page("impact", "Impact Simulator & Insights", "Impact Simulator & Key Insights"),
    "tooltip": Page("tooltip", "Zone Tooltip", slicers=(), kind="tooltip", width=320, height=240),
}
TOOLTIP = PAGES["tooltip"].name

# ---------------- HOME
p = PAGES["home"]
p.panel(212, 12, 1056, 300, "hero")
for k, (label, m, spark_m, val) in enumerate([
        ("Total requests", "Total Requests", "Total Requests Spark", None),
        ("Completion rate", "Completion Rate", "Completion Rate Spark", None),
        ("Net GMV", "Net GMV", "Net GMV Spark", "Net GMV (Text)"),
        ("Fleet utilisation", "Fleet Utilization", "Fleet Utilization Spark", None)]):
    w = (1056 - 3 * 12) / 4
    kpi(p, 212 + k * (w + 12), 324, w, 120, label, val or m, f"{m} Delta Label", f"{m} Delta Color", spark_m,
        value_size=24)
p.panel(212, 456, 520, 252, "panel")
p.panel(744, 456, 524, 252, "panel")
for k, target in enumerate(["forecast", "zones", "fleet"]):
    link_button(p, 232 + k * 164, 560, 152, 128, target, f"Open {PAGES[target].display}")
link_button(p, 764, 650, 236, 40, "overview", "Open the executive overview")

# ---------------- OVERVIEW
p = PAGES["overview"]
tiles = row6(76)
kpi_std(p, *tiles[0], "Total requests", "Total Requests")
kpi_std(p, *tiles[1], "Completed rides", "Completed Rides")
kpi_std(p, *tiles[2], "Completion rate", "Completion Rate")
kpi_std(p, *tiles[3], "Net GMV", "Net GMV", value="Net GMV (Text)")
kpi_std(p, *tiles[4], "Fleet utilisation", "Fleet Utilization")
kpi_std(p, *tiles[5], "Avg pickup ETA", "Avg Pickup ETA")

p.panel(212, 200, 690, 300)
p.add("slicer", 584, 206, 312, 30, roles={"Values": [C("Trend Metric", "Metric")]},
      objects={"data": [obj({"mode": s("HorizontalList")})], "general": [obj({"orientation": i(1)})],
               "header": [obj({"show": b(False)})],
               "selection": [obj({"singleSelect": b(True), "strictSingleSelect": b(True)})],
               "items": [obj({"fontColor": c(TEXT), "background": c(PANEL2), "textSize": n(8),
                              "outlineStyle": i(0)})]},
      name_hint="trend-metric")
p.add("lineChart", 212, 200, 690, 300,
      roles={"Category": [C("Date", "Date")], "Y": [proj(M("Trend Value"), "Daily"), proj(M("Trend 7D Avg"), "7-day average")]},
      objects={**chart_common(legend=True, legend_pos="Bottom"),
               "dataPoint": series_colors([(M("Trend Value"), "#6B5A2A"), (M("Trend 7D Avg"), YELLOW)]),
               "lineStyles": [obj({"strokeWidth": n(1)}, {"metadata": qref(M("Trend Value"))}),
                              obj({"strokeWidth": n(3)}, {"metadata": qref(M("Trend 7D Avg"))}),
                              obj({"showMarker": b(False)})]},
      title=("m", "Trend Title"), subtitle="Pick a metric on the right · hover for daily detail", header=True)
p.panel(914, 200, 354, 300)
bar(p, 914, 200, 354, 300, C("City", "City"), M("Total Requests"), "Requests by city",
    subtitle="Bar colour = unfulfilled-rate band", color_measure="Gap Color",
    tooltips=[M("Completion Rate"), M("Fulfilment Gap %"), M("Net GMV")])
p.panel(212, 512, 300, 196)
p.add("donutChart", 212, 512, 300, 196, roles={"Category": [C("Trips", "TripStatus")], "Y": [M("Total Requests")]},
      objects={"legend": [obj({"show": b(True), "position": s("Right"), "labelColor": c("#AEB4C2"), "fontSize": n(7), "showTitle": b(False)})],
               "labels": [obj({"show": b(False)})],
               "slices": [obj({"innerRadiusRatio": n(68)})],
               "dataPoint": [obj({"fill": c(YELLOW)}, scope("Trips", "TripStatus", "Completed")),
                             obj({"fill": c(CORAL)}, scope("Trips", "TripStatus", "No Driver Found")),
                             obj({"fill": c(VIOLET)}, scope("Trips", "TripStatus", "Cancelled by Rider")),
                             obj({"fill": c(SKY)}, scope("Trips", "TripStatus", "Cancelled by Driver"))]},
      title="Trip outcomes", header=True)
p.panel(524, 512, 300, 196)
bar(p, 524, 512, 300, 196, C("Trips", "VehicleType"), M("Completed Rides"), "Completed rides by vehicle",
    color=TEAL, tooltips=[M("Avg Fare per Ride"), M("Completion Rate")])
p.panel(836, 512, 432, 196)
p.add("lineClusteredColumnComboChart", 836, 512, 432, 196,
      roles={"Category": [proj(C("Hour", "Hour"), "Hour of day")], "Y": [M("Total Requests")], "Y2": [M("Fulfilment Gap %")]},
      objects={**chart_common(legend=True, legend_pos="TopRight"),
               "dataPoint": series_colors([(M("Total Requests"), "#3A4256"), (M("Fulfilment Gap %"), CORAL)]),
               "lineStyles": [obj({"strokeWidth": n(2.5), "showMarker": b(False)})],
               "valueAxis": [obj({"show": b(False), "gridlineShow": b(False), "secShow": b(True),
                                  "secLabelColor": c(MUTED), "secFontSize": n(8)})]},
      title="Hourly demand vs unfulfilled rate", subtitle="Hour of day (0–23) · peaks are where supply breaks", header=True,
      sort=[(C("Hour", "Hour"), "Ascending")])

# ---------------- DEMAND
p = PAGES["demand"]
tiles = row6(76)
kpi_std(p, *tiles[0], "Avg daily requests", "Avg Daily Requests")
kpi_std(p, *tiles[1], "Unique riders", "Unique Riders")
kpi_std(p, *tiles[2], "Rides per rider", "Rides per Rider")

def mini_hours(page, x, y, w, h):
    page.add("clusteredColumnChart", x, y, w, h, roles={"Category": [C("Hour", "Hour")], "Y": [M("Total Requests")]},
             objects={**AXIS_OFF, "dataPoint": [obj({"fill": c(YELLOW)})]},
             vco={"padding": [obj({"top": n(0), "bottom": n(0), "left": n(0), "right": n(0)})]},
             sort=[(C("Hour", "Hour"), "Ascending")], name_hint="mini-hours")

def mini_rain(page, x, y, w, h):
    page.add("clusteredColumnChart", x, y, w, h,
             roles={"Category": [C("Weather", "IsRainy")], "Y": [M("Avg Requests per City-Day")]},
             objects={**AXIS_OFF, "dataPoint": [obj({"fill": c(SKY)}, scope("Weather", "IsRainy", "Rainy")),
                                                obj({"fill": c("#3A4256")}, scope("Weather", "IsRainy", "Dry"))]},
             vco={"padding": [obj({"top": n(0), "bottom": n(0), "left": n(0), "right": n(0)})]},
             name_hint="mini-rain")

kpi(p, *tiles[3], "Peak demand hour", "Peak Hour", "Peak Share Label", None, None, mini=mini_hours)
kpi(p, *tiles[4], "Rain demand uplift", "Rain Demand Uplift", "Rain Uplift Label", None, None, mini=mini_rain)
kpi_std(p, *tiles[5], "Unfulfilled rate", "Fulfilment Gap %")

p.panel(212, 200, 470, 508)
p.add("pivotTable", 212, 200, 470, 508,
      roles={"Rows": [C("Hour", "HourLabel")], "Columns": [C("Date", "DayShort")], "Values": [M("Total Requests")]},
      objects={
          "values": [obj({"fontSize": n(7.5), "fontColorPrimary": c(TEXT), "backColorPrimary": c(PANEL),
                          "backColorSecondary": c(PANEL)}),
                     obj({"backColor": mc("Heatmap Color"), "fontColor": mc("Heatmap Font Color")},
                         wild_meta(M("Total Requests")))],
          "columnHeaders": [obj({"fontColor": c(MUTED), "backColor": c(PANEL), "fontSize": n(8),
                                 "alignment": s("Center"), "outlineStyle": i(0)})],
          "rowHeaders": [obj({"fontColor": c(MUTED), "backColor": c(PANEL), "fontSize": n(7.5), "outlineStyle": i(0)})],
          "subTotals": [obj({"rowSubtotals": b(False), "columnSubtotals": b(False)})],
          "grid": [obj({"gridVertical": b(True), "gridVerticalColor": c(PANEL), "gridVerticalWeight": n(2),
                        "gridHorizontal": b(True), "gridHorizontalColor": c(PANEL), "gridHorizontalWeight": n(2),
                        "rowPadding": n(1), "outlineColor": c(PANEL)})],
      },
      title="Demand heatmap · hour × weekday", subtitle="Darker → brighter = more ride requests", header=True)

p.panel(694, 200, 574, 250)
p.add("lineChart", 694, 200, 574, 250,
      roles={"Category": [C("Hour", "HourLabel")], "Series": [C("Date", "DayType")], "Y": [M("Avg Hourly Requests")]},
      objects={**chart_common(legend=True, legend_pos="TopRight"),
               "dataPoint": [obj({"fill": c(YELLOW)}, scope("Date", "DayType", "Weekday")),
                             obj({"fill": c(VIOLET)}, scope("Date", "DayType", "Weekend"))],
               "lineStyles": [obj({"strokeWidth": n(3), "showMarker": b(False)})]},
      title="Average requests per hour · weekday vs weekend",
      subtitle="Weekday double-peak (office commute) vs weekend leisure curve", header=True,
      sort=[(C("Hour", "HourLabel"), "Ascending")])
p.panel(694, 462, 281, 246)
p.add("clusteredColumnChart", 694, 462, 281, 246,
      roles={"Category": [C("Weather", "WeatherCondition")], "Y": [M("Avg Requests per City-Day")],
             "Tooltips": [M("Fulfilment Gap %"), M("Avg Pickup ETA")]},
      objects={**chart_common(labels=True, val_axis=False, gridlines=False),
               "dataPoint": [obj({"fill": c(SKY)})]},
      title="Weather impact", subtitle="Avg requests per city-day", header=True,
      sort=[(C("Weather", "WeatherCondition"), "Ascending")])
p.panel(987, 462, 281, 246)
bar(p, 987, 462, 281, 246, C("Zone", "ZoneType"), M("Total Requests"), "Demand by zone type", color=VIOLET,
    tooltips=[M("Fulfilment Gap %"), M("Avg Surge")])

# ---------------- FLEET
p = PAGES["fleet"]
tiles = row6(76)
kpi_std(p, *tiles[0], "Fleet utilisation", "Fleet Utilization")
kpi_std(p, *tiles[1], "Driver idle time", "Idle Time %")
kpi_std(p, *tiles[2], "Driver online hours", "Driver Online Hours")
kpi_std(p, *tiles[3], "Rides per driver-hour", "Rides per Driver Hour")
kpi_std(p, *tiles[4], "Active drivers", "Active Drivers")
kpi_std(p, *tiles[5], "Earnings / online hr", "Driver Earnings per Online Hour")

p.panel(212, 200, 640, 290)
p.add("lineClusteredColumnComboChart", 212, 200, 640, 290,
      roles={"Category": [C("Hour", "HourLabel")], "Y": [M("Avg Hourly Requests")], "Y2": [M("Avg Driver Hours per Day")]},
      objects={**chart_common(legend=True, legend_pos="TopRight"),
               "dataPoint": series_colors([(M("Avg Hourly Requests"), "#3A4256"), (M("Avg Driver Hours per Day"), YELLOW)]),
               "lineStyles": [obj({"strokeWidth": n(3), "showMarker": b(True)})],
               "valueAxis": [obj({"show": b(True), "labelColor": c(MUTED), "fontSize": n(8), "gridlineShow": b(True),
                                  "gridlineColor": c("#222836"), "gridlineStyle": s("dotted"), "showAxisTitle": b(False),
                                  "secShow": b(True), "secLabelColor": c(MUTED), "secFontSize": n(8)})]},
      title="Demand vs driver supply by hour",
      subtitle="Columns = avg requests/day · line = driver-hours online/day. Supply lags the evening peak",
      header=True, sort=[(C("Hour", "HourLabel"), "Ascending")])
p.panel(864, 200, 404, 290)
p.add("lineChart", 864, 200, 404, 290,
      roles={"Category": [C("Date", "WeekStart")], "Y": [M("Fleet Utilization"), M("Idle Time %")]},
      objects={**chart_common(legend=True, legend_pos="TopRight"),
               "dataPoint": series_colors([(M("Fleet Utilization"), YELLOW), (M("Idle Time %"), DIM)]),
               "lineStyles": [obj({"strokeWidth": n(2.5), "showMarker": b(False)})]},
      title="Weekly utilisation vs idle time", subtitle="Busy share of online driver time", header=True)
p.panel(212, 502, 520, 206)
p.add("tableEx", 212, 502, 520, 206,
      roles={"Values": [proj(C("Trips", "VehicleType"), "Vehicle"), proj(M("Total Requests"), "Requests"),
                        proj(M("Completion Rate"), "Completion"), proj(M("Avg Fare per Ride"), "Avg fare"),
                        proj(M("Avg Pickup ETA"), "ETA"), proj(M("Rides per Active Driver"), "Rides/driver"),
                        proj(M("Avg Rider Rating"), "Rating")]},
      objects={"values": [obj({"fontSize": n(8.5)}),
                          obj({"fontColor": c(YELLOW)}, wild_meta(M("Completion Rate")))],
               "columnHeaders": [obj({"fontSize": n(8), "fontColor": c(MUTED), "backColor": c(PANEL)})],
               "total": [obj({"totals": b(True), "fontColor": c(TEXT), "backColor": c(PANEL2)})]},
      title="Vehicle-type performance", header=True, sort=[(M("Total Requests"), "Descending")])
p.panel(744, 502, 256, 206)
bar(p, 744, 502, 256, 206, C("Driver", "TenureBand"), M("Rides per Active Driver"), "Productivity by tenure",
    subtitle="Rides per active driver", color=TEAL, horizontal=False, sort_desc=False)
p.panel(1012, 502, 256, 206)
p.add("donutChart", 1012, 502, 256, 206, roles={"Category": [C("Driver", "DriverTier")], "Y": [M("Completed Rides")]},
      objects={"legend": [obj({"show": b(True), "position": s("Bottom"), "labelColor": c("#AEB4C2"), "fontSize": n(8), "showTitle": b(False)})],
               "labels": [obj({"show": b(True), "labelStyle": s("Percent of total"), "color": c(TEXT), "fontSize": n(8)})],
               "slices": [obj({"innerRadiusRatio": n(68)})],
               "dataPoint": [obj({"fill": c("#E5E4E2")}, scope("Driver", "DriverTier", "Platinum")),
                             obj({"fill": c(YELLOW)}, scope("Driver", "DriverTier", "Gold")),
                             obj({"fill": c("#94A3B8")}, scope("Driver", "DriverTier", "Silver")),
                             obj({"fill": c("#B87333")}, scope("Driver", "DriverTier", "Bronze"))]},
      title="Rides by driver tier", header=True)

# ---------------- ZONES
p = PAGES["zones"]
tiles = row6(76)
kpi(p, *tiles[0], "Critical zones", "Critical Zones", "Critical Zones Label", None, None)
kpi(p, *tiles[1], "Widest supply gap", "Highest-Gap Zone", "Highest-Gap Zone Label", None, None, value_size=15,
    sub_color=CORAL)
kpi_std(p, *tiles[2], "Supply coverage", "Supply Coverage")
kpi_std(p, *tiles[3], "Unfulfilled requests", "Unfulfilled Requests")
kpi_std(p, *tiles[4], "Revenue lost (no driver)", "Revenue Lost (Unfulfilled)", value="Revenue Lost (Unfulfilled) (Text)")
kpi_std(p, *tiles[5], "Avg surge multiplier", "Avg Surge")

scatter_common = {
    "dataPoint": [obj({"fill": c(TEAL)}), obj({"fill": mc("Gap Color")}, WILD)],
    "legend": [obj({"show": b(False)})],
    "bubbles": [obj({"bubbleSize": n(-12)})],
}
p.panel(212, 200, 440, 300)
p.add("scatterChart", 212, 200, 440, 300,
      roles={"Category": [C("Zone", "Zone & City")], "X": [M("Zone Longitude")], "Y": [M("Zone Latitude")],
             "Size": [M("Total Requests")]},
      objects={**scatter_common,
               "categoryAxis": [obj({"show": b(False), "gridlineShow": b(False)})],
               "valueAxis": [obj({"show": b(False), "gridlineShow": b(False)})],
               "categoryLabels": [obj({"show": b(False)})]},
      title="Zone constellation map", subtitle="Bubbles at zone lat/long · size = demand · colour = gap band",
      header=True, tooltip_page=TOOLTIP)
p.panel(664, 200, 604, 300)
p.add("scatterChart", 664, 200, 604, 300,
      roles={"Category": [C("Zone", "Zone & City")], "X": [M("Supply Coverage")], "Y": [M("Fulfilment Gap %")],
             "Size": [M("Total Requests")]},
      objects={**scatter_common,
               "categoryAxis": [obj({"show": b(True), "labelColor": c(MUTED), "fontSize": n(8), "showAxisTitle": b(True),
                                     "titleColor": c(MUTED), "gridlineShow": b(True), "gridlineColor": c("#222836"),
                                     "gridlineStyle": s("dotted")})],
               "valueAxis": [obj({"show": b(True), "labelColor": c(MUTED), "fontSize": n(8), "showAxisTitle": b(True),
                                  "titleColor": c(MUTED), "gridlineShow": b(True), "gridlineColor": c("#222836"),
                                  "gridlineStyle": s("dotted")})],
               "categoryLabels": [obj({"show": b(False)})]},
      title="Supply coverage vs unfulfilled rate",
      subtitle="Bottom-right = healthy · top-left = under-supplied zones that need drivers", header=True,
      tooltip_page=TOOLTIP)
p.panel(212, 512, 1056, 196)
zone_cols = [proj(C("Zone", "Zone"), "Zone"), proj(C("City", "City"), "City"), proj(C("Zone", "ZoneType"), "Type"),
             proj(M("Zone Status"), "Status"), proj(M("Total Requests"), "Requests"),
             proj(M("Completion Rate"), "Completion"), proj(M("Fulfilment Gap %"), "Unfulfilled"),
             proj(M("Avg Pickup ETA"), "Pickup ETA"), proj(M("Avg Surge"), "Surge"),
             proj(M("Supply Coverage"), "Coverage"), proj(M("Revenue Lost (Unfulfilled)"), "Revenue lost")]
p.add("tableEx", 212, 512, 1056, 196, roles={"Values": zone_cols},
      objects={"values": [obj({"fontSize": n(8.5)}),
                          obj({"fontColor": mc("Gap Color")}, wild_meta(M("Zone Status"))),
                          obj({"fontColor": mc("Gap Color")}, wild_meta(M("Fulfilment Gap %"))),
                          obj({"fontColor": mc("Coverage Color")}, wild_meta(M("Supply Coverage")))],
               "columnHeaders": [obj({"fontSize": n(8), "fontColor": c(MUTED), "backColor": c(PANEL)})],
               "total": [obj({"totals": b(False)})]},
      title="Zone leaderboard · sorted by supply gap", header=True,
      sort=[(M("Fulfilment Gap %"), "Descending")])

# ---------------- FORECAST
p = PAGES["forecast"]
tiles = row6(76)
kpi(p, *tiles[0], "Next 7-day demand", "Next 7 Days Forecast", "Forecast Growth Label", "Forecast Growth Color", None)
kpi(p, *tiles[1], "Forecast accuracy", "Forecast Accuracy", "Forecast Accuracy Label", None, None)
kpi(p, *tiles[2], "Peak forecast day", "Peak Forecast Day", "Peak Forecast Day Label", None, None, value_size=18)
kpi(p, *tiles[3], "Driver slots to add", "Drivers to Add", "Drivers to Add Label", None, None, sub_color=CORAL)
kpi(p, *tiles[4], "Weekly revenue at stake", "Weekly Revenue at Stake (Text)", "Label Revenue Stake", None, None)
kpi(p, *tiles[5], "Last 7 days (actual)", "Last 7 Days Actual", "Label Last7", None, None)
p.panel(212, 200, 1056, 240)
p.add("lineChart", 212, 200, 1056, 240,
      roles={"Category": [C("Forecast", "ForecastDate")],
             "Y": [proj(M("Actual Requests (Backtest)"), "Actual"), proj(M("Forecast Demand"), "Forecast"),
                   proj(M("Forecast Upper"), "Upper 90%"), proj(M("Forecast Lower"), "Lower 90%")]},
      objects={**chart_common(legend=True, legend_pos="TopRight"),
               "dataPoint": series_colors([(M("Actual Requests (Backtest)"), "#FFFFFF"), (M("Forecast Demand"), YELLOW),
                                           (M("Forecast Upper"), "#4B5368"), (M("Forecast Lower"), "#4B5368")]),
               "lineStyles": [obj({"strokeWidth": n(2), "showMarker": b(False)}),
                              obj({"strokeWidth": n(3)}, {"metadata": qref(M("Forecast Demand"))}),
                              obj({"lineStyle": s("dashed"), "strokeWidth": n(1)}, {"metadata": qref(M("Forecast Upper"))}),
                              obj({"lineStyle": s("dashed"), "strokeWidth": n(1)}, {"metadata": qref(M("Forecast Lower"))})]},
      title="Actual vs AI forecast · daily ride requests",
      subtitle="Gradient-boosting model (lags, weekday, weather, festivals) · 8-week backtest + 14-day horizon with 90% band",
      header=True)
p.panel(212, 452, 520, 256)
p.add("pivotTable", 212, 452, 520, 256,
      roles={"Rows": [C("City", "City")], "Columns": [C("Forecast", "ForecastDay")], "Values": [M("Forecast Next 7 Grid")]},
      objects={
          "values": [obj({"fontSize": n(8), "fontColorPrimary": c(TEXT), "backColorPrimary": c(PANEL),
                          "backColorSecondary": c(PANEL)}),
                     obj({"backColor": mc("Forecast Grid Color"), "fontColor": mc("Forecast Grid Font")},
                         wild_meta(M("Forecast Next 7 Grid")))],
          "columnHeaders": [obj({"fontColor": c(MUTED), "backColor": c(PANEL), "fontSize": n(7.5),
                                 "alignment": s("Center"), "outlineStyle": i(0), "wordWrap": b(True)})],
          "rowHeaders": [obj({"fontColor": c(TEXT), "backColor": c(PANEL), "fontSize": n(8), "outlineStyle": i(0)})],
          "subTotals": [obj({"rowSubtotals": b(False), "columnSubtotals": b(False)})],
          "grid": [obj({"gridVertical": b(True), "gridVerticalColor": c(PANEL), "gridVerticalWeight": n(2),
                        "gridHorizontal": b(True), "gridHorizontalColor": c(PANEL), "gridHorizontalWeight": n(2),
                        "rowPadding": n(1)})],
      },
      title="Next 7 days · forecast requests by city", header=True)
p.panel(744, 452, 524, 256)
p.add("tableEx", 744, 452, 524, 256,
      roles={"Values": [proj(C("Zone", "Zone & City"), "Zone"), proj(C("Allocation", "TimeBand"), "Time band"),
                        proj(M("Current Drivers"), "Now"), proj(M("Required Drivers"), "Needed"),
                        proj(M("Driver Gap"), "Gap"), proj(C("Allocation", "Action"), "Action"),
                        proj(M("Weekly Revenue at Stake"), "₹ at stake/wk")]},
      objects={"values": [obj({"fontSize": n(8)}),
                          obj({"fontColor": mc("Action Color")}, wild_meta(C("Allocation", "Action"))),
                          obj({"fontColor": mc("Action Color")}, wild_meta(M("Driver Gap")))],
               "columnHeaders": [obj({"fontSize": n(8), "fontColor": c(MUTED), "backColor": c(PANEL)})],
               "total": [obj({"totals": b(False)})]},
      title="Driver re-allocation plan · zone × time band", subtitle="Concurrent drivers now vs needed at 80% utilisation",
      header=True, sort=[(M("Driver Gap"), "Descending")])

# ---------------- REVENUE
p = PAGES["revenue"]
tiles = row6(76)
kpi_std(p, *tiles[0], "Net GMV", "Net GMV", value="Net GMV (Text)")
kpi_std(p, *tiles[1], "Platform revenue", "Platform Revenue", value="Platform Revenue (Text)")
kpi_std(p, *tiles[2], "Take rate", "Take Rate")
kpi_std(p, *tiles[3], "Avg fare per ride", "Avg Fare per Ride")
kpi_std(p, *tiles[4], "Discount burn", "Discount Burn %")
kpi_std(p, *tiles[5], "Avg rider rating", "Avg Rider Rating")
p.panel(212, 200, 640, 290)
p.add("lineClusteredColumnComboChart", 212, 200, 640, 290,
      roles={"Category": [C("Date", "MonthYear")], "Y": [M("Net GMV")], "Y2": [M("Avg Fare per Ride")]},
      objects={**chart_common(legend=True, legend_pos="TopRight"),
               "dataPoint": series_colors([(M("Net GMV"), YELLOW), (M("Avg Fare per Ride"), TEAL)]),
               "lineStyles": [obj({"strokeWidth": n(3), "showMarker": b(True)})],
               "valueAxis": [obj({"show": b(True), "labelColor": c(MUTED), "fontSize": n(8), "gridlineShow": b(True),
                                  "gridlineColor": c("#222836"), "gridlineStyle": s("dotted"), "showAxisTitle": b(False),
                                  "secShow": b(True), "secLabelColor": c(MUTED), "secFontSize": n(8)})]},
      title="Monthly GMV & average fare", subtitle="Festive season (Oct–Nov) and monsoon lift both volume and fares",
      header=True, sort=[(C("Date", "MonthYear"), "Ascending")])
p.panel(864, 200, 404, 290)
p.add("donutChart", 864, 200, 404, 290, roles={"Category": [C("Trips", "PaymentMethod")], "Y": [M("Completed Rides")]},
      objects={"legend": [obj({"show": b(True), "position": s("Right"), "labelColor": c("#AEB4C2"), "fontSize": n(9), "showTitle": b(False)})],
               "labels": [obj({"show": b(True), "labelStyle": s("Percent of total"), "color": c(TEXT), "fontSize": n(9)})],
               "slices": [obj({"innerRadiusRatio": n(70)})],
               "dataPoint": [obj({"fill": c(YELLOW)}, scope("Trips", "PaymentMethod", "UPI")),
                             obj({"fill": c(TEAL)}, scope("Trips", "PaymentMethod", "Cash")),
                             obj({"fill": c(VIOLET)}, scope("Trips", "PaymentMethod", "Rapido Wallet")),
                             obj({"fill": c(SKY)}, scope("Trips", "PaymentMethod", "Card"))]},
      title="Payment mix", subtitle="Share of completed rides", header=True)
p.panel(212, 502, 300, 206)
p.add("funnel", 212, 502, 300, 206, roles={"Category": [C("Funnel Stage", "Stage")], "Y": [M("Funnel Value")]},
      objects={"dataPoint": [obj({"fill": c(YELLOW)})],
               "labels": [obj({"show": b(True), "color": c("#111318"), "fontSize": n(8)})],
               "categoryAxis": [obj({"show": b(True), "color": c(MUTED), "fontSize": n(8)})],
               "percentBarLabel": [obj({"show": b(True), "color": c(MUTED), "fontSize": n(8)})]},
      title="Ride conversion funnel", header=True, sort=[(C("Funnel Stage", "Stage"), "Ascending")])
p.panel(524, 502, 412, 206)
bar(p, 524, 502, 412, 206, C("Trips", "CancellationReason"), M("Total Cancellations"), "Why rides get cancelled",
    color=CORAL)
p.panel(948, 502, 320, 206)
p.add("clusteredColumnChart", 948, 502, 320, 206,
      roles={"Category": [C("Trips", "SurgeMultiplier")], "Y": [M("Completed Rides")], "Tooltips": [M("Avg Fare per Ride")]},
      objects={**chart_common(labels=False), "dataPoint": [obj({"fill": c(AMBER)})],
               "categoryAxis": [obj({"show": b(True), "axisType": s("Categorical"), "labelColor": c(MUTED),
                                     "fontSize": n(8), "showAxisTitle": b(False)})]},
      title="Rides by surge multiplier", subtitle="Surge kicks in where supply coverage drops", header=True,
      sort=[(C("Trips", "SurgeMultiplier"), "Ascending")])

# ---------------- IMPACT
p = PAGES["impact"]
p.panel(212, 76, 1056, 60, "accent")
p.add("slicer", 520, 84, 740, 44, roles={"Values": [proj(C("Reallocation Intensity", "Level"), "Intensity")]},
      objects={"data": [obj({"mode": s("HorizontalList")})], "general": [obj({"orientation": i(1)})],
               "header": [obj({"show": b(False)})],
               "selection": [obj({"singleSelect": b(True)})],
               "items": [obj({"fontColor": c(TEXT), "background": c(PANEL2), "textSize": n(9),
                              "outlineStyle": i(0)})]},
      name_hint="intensity")
tiles = row6(148)
kpi(p, *tiles[0], "Rides recovered", "Recovered Rides", "Recovered Rides Label", None, None)
kpi(p, *tiles[1], "Projected completion", "Projected Completion Rate", "Completion Uplift Label", "Static Good", None)
kpi(p, *tiles[2], "Completion uplift", "Completion Uplift", "Label Relative Lift", None, None)
kpi(p, *tiles[3], "Projected utilisation", "Projected Utilization", "Utilization Uplift Label", "Static Good", None)
kpi(p, *tiles[4], "Idle-time change", "Idle Time Reduction", "Idle Reduction Label", "Static Good", None)
kpi(p, *tiles[5], "GMV uplift", "GMV Uplift (Text)", "GMV Uplift Label", None, None)
p.panel(212, 272, 420, 436)
p.add("clusteredBarChart", 212, 272, 420, 436,
      roles={"Category": [C("Impact Metric", "Metric")], "Y": [proj(M("Impact Current"), "Current"),
                                                              proj(M("Impact Projected"), "Projected")]},
      objects={**chart_common(legend=True, labels=True, val_axis=False, gridlines=False, legend_pos="TopRight"),
               "dataPoint": series_colors([(M("Impact Current"), "#4B5368"), (M("Impact Projected"), YELLOW)])},
      title="Current vs projected operations", subtitle="Moves with the intensity selector above", header=True,
      sort=[(C("Impact Metric", "Metric"), "Ascending")])
INSIGHTS = [
    ("Demand trends", "E9D2", "Peak Hour", "Insight D1", "Insight D2"),
    ("Supply gaps", "E707", "Highest-Gap Zone", "Highest-Gap Zone Label", "Critical Zones Label"),
    ("Utilisation", "EC4A", "Fleet Utilization", "Insight U1", "Insight U2"),
    ("Operational efficiency", "E945", "GMV Uplift (Text)", "Insight E1", "Insight E2"),
]
for k, (title, icon, big, l1, l2) in enumerate(INSIGHTS):
    x = 644 + (k % 2) * 318
    y = 272 + (k // 2) * 224
    p.panel(x, y, 306, 212, ("insight", title, icon))
    card(p, x + 8, y + 62, 290, 56, big, size=20, color=YELLOW)
    card(p, x + 8, y + 120, 290, 40, l1, size=9, color=TEXT)
    card(p, x + 8, y + 158, 290, 40, l2, size=9, color=MUTED)

# ---------------- ZONE TOOLTIP
p = PAGES["tooltip"]
p.add("card", 8, 6, 304, 40, roles={"Values": [M("Tooltip Zone Name")]},
      objects=CARD_VALUE(13, YELLOW), name_hint="tt-name")
for k, (label, m) in enumerate([("Requests", "Total Requests"), ("Unfulfilled", "Fulfilment Gap %"),
                                ("Pickup ETA", "Avg Pickup ETA"), ("Coverage", "Supply Coverage")]):
    card(p, 8 + k * 76, 46, 74, 58, m, size=12, label=label, label_size=7.5)
p.add("clusteredColumnChart", 8, 108, 304, 126,
      roles={"Category": [C("Hour", "HourLabel")], "Y": [M("Total Requests")]},
      objects={**chart_common(val_axis=False, gridlines=False), "dataPoint": [obj({"fill": c(YELLOW)})]},
      title="Requests by hour", sort=[(C("Hour", "HourLabel"), "Ascending")], name_hint="tt-hours")

# ----------------------------------------------------------------------------- common chrome
for key, pg in PAGES.items():
    if pg.kind == "tooltip":
        continue
    nav_buttons(pg)
    if pg.title:
        header(pg)


# ============================================================================= BACKGROUND ART
def F(kind, size):
    return ImageFont.truetype(FONT[kind], int(size * SC))

def rgba(hexv, a=255):
    hexv = hexv.lstrip("#")
    return tuple(int(hexv[k:k + 2], 16) for k in (0, 2, 4)) + (a,)

def S(*v):
    return [int(round(x * SC)) for x in v]

def glow(img, cx, cy, r, color, alpha, blur):
    layer = Image.new("RGBA", img.size, (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    d.ellipse(S(cx - r, cy - r, cx + r, cy + r), fill=rgba(color, alpha))
    layer = layer.filter(ImageFilter.GaussianBlur(blur * SC))
    img.alpha_composite(layer)

def spaced(d, xy, text, font, fill, spacing):
    x, y = xy
    for ch in text:
        d.text((x, y), ch, font=font, fill=fill)
        x += d.textlength(ch, font=font) + spacing * SC

def rounded(img, x, y, w, h, r=14, fill=PANEL, alpha=235, outline=BORDER, highlight=True):
    layer = Image.new("RGBA", img.size, (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    d.rounded_rectangle(S(x, y, x + w, y + h), radius=r * SC, fill=rgba(fill, alpha),
                        outline=rgba(outline, 255), width=max(1, int(1 * SC)))
    if highlight:
        d.line(S(x + r, y + 1, x + w - r, y + 1), fill=(255, 255, 255, 14), width=SC)
    img.alpha_composite(layer)

def tint_box(img, x0, y0, x1, y1, r, color, alpha):
    layer = Image.new("RGBA", img.size, (0, 0, 0, 0))
    ImageDraw.Draw(layer).rounded_rectangle(S(x0, y0, x1, y1), radius=r * SC, fill=rgba(color, alpha))
    img.alpha_composite(layer)
    return ImageDraw.Draw(img)


def draw_icon(d, x, y, code, size, fill):
    d.text(S(x, y), chr(int(code, 16)), font=F("icon", size), fill=fill)

def base_canvas(page):
    img = Image.new("RGBA", S(page.width, page.height), rgba(BG))
    d = ImageDraw.Draw(img)
    # vertical gradient
    for yy in range(img.size[1]):
        t = yy / img.size[1]
        col = tuple(int(a + (b_ - a) * t) for a, b_ in zip((13, 15, 21), (9, 10, 14)))
        d.line([(0, yy), (img.size[0], yy)], fill=col + (255,))
    glow(img, 1150, -60, 380, YELLOW, 34, 120)
    glow(img, 520, 820, 420, TEAL, 16, 140)
    glow(img, 120, 80, 200, YELLOW, 14, 90)
    return img

def sidebar(img, page):
    d = ImageDraw.Draw(img)
    layer = Image.new("RGBA", img.size, (0, 0, 0, 0))
    ld = ImageDraw.Draw(layer)
    ld.rectangle(S(0, 0, 196, H), fill=rgba("#0D1016", 238))
    ld.line(S(196, 0, 196, H), fill=rgba("#1C2130"), width=SC)
    img.alpha_composite(layer)
    d = ImageDraw.Draw(img)
    # wordmark
    d.text(S(24, 18), "rapido", font=F("bi", 30), fill=rgba("#FFFFFF"))
    tw = d.textlength("rapido", font=F("bi", 30)) / SC
    d.ellipse(S(24 + tw + 2, 30, 24 + tw + 10, 38), fill=rgba(YELLOW))
    spaced(d, S(26, 64), "RIDE INTELLIGENCE", F("semi", 8.5), rgba(YELLOW), 1.6)
    d.line(S(24, 96, 172, 96), fill=rgba("#1E2433"), width=SC)
    spaced(d, S(26, 112), "DASHBOARD", F("semi", 7.5), rgba(DIM), 1.4)
    for idx, (key, label, icon) in enumerate(NAV):
        y = NAV_Y0 + idx * NAV_STEP
        active = key == page.key
        if active:
            layer = Image.new("RGBA", img.size, (0, 0, 0, 0))
            ld = ImageDraw.Draw(layer)
            ld.rounded_rectangle(S(12, y, 184, y + NAV_H), radius=10 * SC, fill=rgba(YELLOW, 30))
            ld.rounded_rectangle(S(12, y + 9, 15, y + NAV_H - 9), radius=2 * SC, fill=rgba(YELLOW))
            img.alpha_composite(layer)
            d = ImageDraw.Draw(img)
        col = rgba(YELLOW) if active else rgba("#9AA1B0")
        draw_icon(d, 28, y + 10, icon, 15, rgba(YELLOW) if active else rgba("#6E7586"))
        d.text(S(54, y + 8), label, font=F("semi" if active else "reg", 11.5), fill=col)
    # footer card
    rounded(img, 12, 584, 172, 122, r=12, fill="#11151C", alpha=255, outline="#1E2433")
    d = ImageDraw.Draw(img)
    draw_icon(d, 24, 598, "E9D9", 13, rgba(YELLOW))
    d.text(S(44, 596), "Data story", font=F("semi", 10), fill=rgba(TEXT))
    lines = [STATS["through"], f"{STATS['requests']} requests", "8 cities · 48 zones", "Python · scikit-learn · DAX"]
    for k, line in enumerate(lines):
        d.text(S(24, 620 + k * 19), line, font=F("reg", 8.5), fill=rgba(MUTED))

def panels(img, page):
    for (x, y, w, h, style) in page.panels:
        if style == "kpi":
            rounded(img, x, y, w, h, r=14, fill="#131822")
            d = ImageDraw.Draw(img)
            d.rounded_rectangle(S(x + 14, y + 1, x + 40, y + 3), radius=SC, fill=rgba(YELLOW))
        elif style == "slicer":
            rounded(img, x, y, w, h, r=10, fill="#11151D", highlight=False)
        elif style == "hero":
            hero(img, x, y, w, h)
        elif style == "accent":
            rounded(img, x, y, w, h, r=14, fill="#151A16")
            layer = Image.new("RGBA", img.size, (0, 0, 0, 0))
            ld = ImageDraw.Draw(layer)
            ld.rounded_rectangle(S(x, y, x + w, y + h), radius=14 * SC, outline=rgba(YELLOW, 90), width=SC)
            img.alpha_composite(layer)
            d = ImageDraw.Draw(img)
            draw_icon(d, x + 18, y + 19, "E8AB", 18, rgba(YELLOW))
            d.text(S(x + 48, y + 11), "Driver re-allocation intensity", font=F("semi", 12.5), fill=rgba("#FFFFFF"))
            d.text(S(x + 48, y + 31), "Idle drivers moved into gap zones · default 60%", font=F("reg", 9),
                   fill=rgba(MUTED))
        elif isinstance(style, tuple) and style[0] == "insight":
            _, title, icon = style
            rounded(img, x, y, w, h, r=14, fill="#131822")
            d = ImageDraw.Draw(img)
            d = tint_box(img, x + 18, y + 18, x + 50, y + 50, 9, YELLOW, 38)
            draw_icon(d, x + 25, y + 25, icon, 17, rgba(YELLOW))
            d.text(S(x + 62, y + 18), title, font=F("semi", 13), fill=rgba("#FFFFFF"))
            d.text(S(x + 62, y + 37), "Key insight", font=F("reg", 8.5), fill=rgba(MUTED))
        else:
            rounded(img, x, y, w, h, r=14)

def hero(img, x, y, w, h):
    rounded(img, x, y, w, h, r=18, fill="#12151D", alpha=245)
    glow(img, x + w - 220, y + 140, 190, YELLOW, 40, 70)
    d = ImageDraw.Draw(img)
    spaced(d, S(x + 32, y + 30), "DATA  +  AI  PROJECT", F("semi", 9.5), rgba(YELLOW), 2.2)
    d.text(S(x + 28, y + 50), "Rapido", font=F("bold", 50), fill=rgba("#FFFFFF"))
    d.text(S(x + 29, y + 112), "Ride Intelligence", font=F("light", 38), fill=rgba("#E8EAF0"))
    d.rounded_rectangle(S(x + 32, y + 172, x + 72, y + 176), radius=2 * SC, fill=rgba(YELLOW))
    for k, line in enumerate(["Forecast ride demand, close rider–driver supply gaps and lift fleet",
                              f"utilisation across 8 cities, 48 zones and {STATS['requests']} ride requests."]):
        d.text(S(x + 32, y + 190 + k * 20), line, font=F("reg", 12), fill=rgba("#AEB4C2"))
    cx = x + 32
    for chip in ["Python", "scikit-learn", "Power Query", "DAX", "Power BI"]:
        tw = d.textlength(chip, font=F("semi", 9)) / SC
        d.rounded_rectangle(S(cx, y + 246, cx + tw + 22, y + 270), radius=12 * SC, outline=rgba("#353C4D"),
                            width=SC, fill=rgba("#171B24"))
        d.text(S(cx + 11, y + 250), chip, font=F("semi", 9), fill=rgba("#C9CED8"))
        cx += tw + 30
    # constellation art from zone coordinates
    z = ZONES
    bx0, by0, bx1, by1 = x + 600, y + 26, x + w - 30, y + h - 26
    lon0, lon1 = z.Longitude.min() - 1, z.Longitude.max() + 1
    lat0, lat1 = z.Latitude.min() - 1, z.Latitude.max() + 1
    def pos(lon, lat):
        return (bx0 + (lon - lon0) / (lon1 - lon0) * (bx1 - bx0), by1 - (lat - lat0) / (lat1 - lat0) * (by1 - by0))
    layer = Image.new("RGBA", img.size, (0, 0, 0, 0))
    ld = ImageDraw.Draw(layer)
    cities = z.groupby("City")[["Longitude", "Latitude"]].mean()
    # spread zones of a city around its centroid so they are visible at country scale
    pts = {}
    for city, g in z.groupby("City"):
        cxl, cyl = pos(*cities.loc[city])
        k = 0
        for _, r in g.iterrows():
            ang = k / len(g) * 2 * math.pi + (hash(city) % 7)
            rad = 11 + (k % 2) * 7
            pts[r.Zone] = (cxl + math.cos(ang) * rad, cyl + math.sin(ang) * rad, r.Popularity, city)
            k += 1
    names = list(cities.index)
    for a in range(len(names)):
        for bb in range(a + 1, len(names)):
            p1, p2 = pos(*cities.loc[names[a]]), pos(*cities.loc[names[bb]])
            dist = math.dist(p1, p2)
            if dist < 260:
                ld.line(S(*p1, *p2), fill=rgba(YELLOW, 40), width=SC)
    for zn, (px, py, pop, city) in pts.items():
        cxl, cyl = pos(*cities.loc[city])
        ld.line(S(px, py, cxl, cyl), fill=rgba(YELLOW, 70), width=SC)
    img.alpha_composite(layer)
    glow_layer = Image.new("RGBA", img.size, (0, 0, 0, 0))
    gd = ImageDraw.Draw(glow_layer)
    for zn, (px, py, pop, city) in pts.items():
        r_ = 2.5 + pop * 2.2
        gd.ellipse(S(px - r_ * 2.4, py - r_ * 2.4, px + r_ * 2.4, py + r_ * 2.4), fill=rgba(YELLOW, 70))
    glow_layer = glow_layer.filter(ImageFilter.GaussianBlur(6 * SC))
    img.alpha_composite(glow_layer)
    d = ImageDraw.Draw(img)
    for zn, (px, py, pop, city) in pts.items():
        r_ = 2.0 + pop * 1.8
        d.ellipse(S(px - r_, py - r_, px + r_, py + r_), fill=rgba("#FFE08A"))
    for city in names:
        cxl, cyl = pos(*cities.loc[city])
        d.ellipse(S(cxl - 3, cyl - 3, cxl + 3, cyl + 3), fill=rgba("#FFFFFF"))
        dx, dy = LABEL_OFF.get(city, (26, -8))
        f9 = F("semi", 9)
        if dx < 0:
            dx = dx - d.textlength(city, font=f9) / SC
        d.text(S(cxl + dx, cyl + dy), city, font=f9, fill=rgba("#C9CED8"))

LABEL_OFF = {"Delhi NCR": (24, -14), "Jaipur": (-24, -4), "Mumbai": (-24, -14), "Pune": (-22, 10),
             "Hyderabad": (24, -8), "Bengaluru": (-24, 6), "Chennai": (24, -8), "Kolkata": (-24, 14)}


def home_extras(img):
    d = ImageDraw.Draw(img)
    # problem statement
    x, y = 212, 456
    d.text(S(x + 22, y + 18), "Problem statement", font=F("semi", 15), fill=rgba("#FFFFFF"))
    d.rounded_rectangle(S(x + 24, y + 44, x + 52, y + 47), radius=SC, fill=rgba(YELLOW))
    for k, line in enumerate(["Build an AI-powered analytics solution to improve Rapido's ride demand",
                              "forecasting, supply allocation and operational efficiency."]):
        d.text(S(x + 22, y + 58 + k * 17), line, font=F("reg", 10.5), fill=rgba("#AEB4C2"))
    for k, (icon, l1, l2) in enumerate([("F133", "Forecast", "ride demand"), ("E8AB", "Optimise driver", "allocation"),
                                        ("EC4A", "Improve fleet", "utilisation")]):
        bx = x + 20 + k * 164
        rounded(img, bx, 560, 152, 128, r=12, fill="#181D27", outline="#2A3142")
        d = ImageDraw.Draw(img)
        d = tint_box(img, bx + 14, 574, bx + 44, 604, 8, YELLOW, 38)
        draw_icon(d, bx + 21, 581, icon, 16, rgba(YELLOW))
        d.text(S(bx + 14, 614), l1, font=F("semi", 11.5), fill=rgba("#FFFFFF"))
        d.text(S(bx + 14, 632), l2, font=F("semi", 11.5), fill=rgba("#FFFFFF"))
        d.text(S(bx + 14, 660), "Open page  →", font=F("reg", 9), fill=rgba(YELLOW))
    # approach & workflow
    x = 744
    d.text(S(x + 22, y + 18), "Approach & workflow", font=F("semi", 15), fill=rgba("#FFFFFF"))
    d.rounded_rectangle(S(x + 24, y + 44, x + 52, y + 47), radius=SC, fill=rgba(YELLOW))
    steps = [("E81E", "Data", "preparation"), ("F133", "AI modelling", "& forecasting"),
             ("E8AB", "Operational", "optimisation"), ("ECA5", "Interactive", "dashboard")]
    for k, (icon, l1, l2) in enumerate(steps):
        bx = x + 20 + k * 124
        rounded(img, bx, 516, 108, 112, r=12, fill="#181D27", outline="#2A3142")
        d = ImageDraw.Draw(img)
        d.text(S(bx + 12, 524), f"0{k + 1}", font=F("semi", 8.5), fill=rgba(DIM))
        draw_icon(d, bx + 12, 544, icon, 20, rgba(YELLOW))
        d.text(S(bx + 12, 576), l1, font=F("semi", 10.5), fill=rgba("#FFFFFF"))
        d.text(S(bx + 12, 593), l2, font=F("reg", 10), fill=rgba("#AEB4C2"))
        if k < 3:
            d.text(S(bx + 110, 560), "›", font=F("semi", 14), fill=rgba(DIM))
    d.rounded_rectangle(S(764, 650, 1000, 690), radius=20 * SC, fill=rgba(YELLOW))
    d.text(S(786, 659), "Open executive overview  →", font=F("semi", 11), fill=rgba("#111318"))
    d.text(S(1016, 654), "Synthetic data modelled on", font=F("reg", 8.5), fill=rgba(DIM))
    d.text(S(1016, 670), "Indian ride-hailing patterns", font=F("reg", 8.5), fill=rgba(DIM))


def tooltip_bg(page):
    img = Image.new("RGBA", S(page.width, page.height), rgba("#151A23"))
    d = ImageDraw.Draw(img)
    d.rounded_rectangle(S(0, 0, page.width - 1, page.height - 1), radius=10 * SC, outline=rgba(YELLOW, 120), width=SC)
    return img


def render_backgrounds():
    files = {}
    for key, pg in PAGES.items():
        if pg.kind == "tooltip":
            img = tooltip_bg(pg)
        else:
            img = base_canvas(pg)
            sidebar(img, pg)
            panels(img, pg)
            if key == "home":
                home_extras(img)
        fname = f"bg_{key}_{uid('bg', key, STATS['requests'])[:8]}.png"
        img.convert("RGB").save(RES / fname, optimize=True)
        files[key] = fname
    return files


# ============================================================================= THEME
def theme():
    sol = lambda h: {"solid": {"color": h}}
    return {
        "name": "Rapido Night",
        "dataColors": [YELLOW, TEAL, VIOLET, CORAL, SKY, AMBER, "#A3E635", "#F472B6", "#94A3B8", "#FB923C",
                       "#22D3EE", "#C084FC"],
        "foreground": TEXT, "foregroundNeutralSecondary": "#AEB4C2", "foregroundNeutralTertiary": DIM,
        "background": PANEL, "backgroundLight": PANEL2, "backgroundNeutral": BORDER,
        "tableAccent": YELLOW, "good": GREEN, "neutral": AMBER, "bad": CORAL,
        "maximum": YELLOW, "center": "#8F6711", "minimum": "#161A23",
        "hyperlink": YELLOW, "visitedHyperlink": "#E0A40B",
        "textClasses": {
            "callout": {"fontSize": 22, "fontFace": "Segoe UI Semibold", "color": "#FFFFFF"},
            "title": {"fontSize": 11, "fontFace": "Segoe UI Semibold", "color": TEXT},
            "header": {"fontSize": 11, "fontFace": "Segoe UI Semibold", "color": TEXT},
            "label": {"fontSize": 9, "fontFace": "Segoe UI", "color": "#AEB4C2"},
        },
        "visualStyles": {
            "*": {"*": {
                "background": [{"show": False}],
                "border": [{"show": False}],
                "dropShadow": [{"show": False}],
                "title": [{"show": True, "fontColor": sol(TEXT), "fontSize": 11, "fontFamily": "Segoe UI Semibold",
                           "alignment": "left"}],
                "subTitle": [{"fontColor": sol(MUTED), "fontSize": 8}],
                "visualHeader": [{"background": sol(PANEL), "foreground": sol(MUTED), "border": sol(PANEL),
                                  "transparency": 0}],
                "visualTooltip": [{"background": sol("#1A1F2A"), "titleFontColor": sol(MUTED),
                                   "valueFontColor": sol("#FFFFFF")}],
                "padding": [{"top": 8, "bottom": 8, "left": 12, "right": 12}],
                "categoryAxis": [{"labelColor": sol(MUTED), "fontSize": 8, "showAxisTitle": False,
                                  "gridlineShow": False}],
                "valueAxis": [{"labelColor": sol(MUTED), "fontSize": 8, "showAxisTitle": False,
                               "gridlineColor": sol("#222836"), "gridlineStyle": "dotted"}],
                "legend": [{"labelColor": sol("#AEB4C2"), "fontSize": 8, "showTitle": False}],
                "labels": [{"color": sol(TEXT), "fontSize": 8}],
            }},
            "page": {"*": {
                "background": [{"color": sol(BG), "transparency": 0}],
                "outspace": [{"color": sol("#07080B"), "transparency": 0}],
                "outspacePane": [{"backgroundColor": sol(PANEL), "foregroundColor": sol(TEXT), "transparency": 0,
                                  "borderColor": sol(BORDER), "checkboxAndApplyColor": sol(YELLOW),
                                  "inputBoxColor": sol(PANEL2)}],
                "filterCard": [{"$id": "Available", "backgroundColor": sol(PANEL2), "foregroundColor": sol(TEXT),
                                "transparency": 0, "border": True, "borderColor": sol(BORDER)},
                               {"$id": "Applied", "backgroundColor": sol("#2A2414"), "foregroundColor": sol(TEXT),
                                "transparency": 0, "border": True, "borderColor": sol(YELLOW)}],
            }},
            "slicer": {"*": {
                "items": [{"fontColor": sol(TEXT), "background": sol(PANEL), "textSize": 9}],
                "header": [{"fontColor": sol(MUTED), "textSize": 8}],
            }},
            "tableEx": {"*": {
                "columnHeaders": [{"fontColor": sol(MUTED), "backColor": sol(PANEL), "fontSize": 8,
                                   "fontFamily": "Segoe UI Semibold"}],
                "values": [{"fontColorPrimary": sol(TEXT), "backColorPrimary": sol(PANEL),
                            "fontColorSecondary": sol(TEXT), "backColorSecondary": sol("#151A23"), "fontSize": 8.5}],
                "grid": [{"gridVertical": False, "gridHorizontal": True, "gridHorizontalColor": sol("#1E2330"),
                          "rowPadding": 4, "outlineColor": sol(BORDER)}],
                "total": [{"fontColor": sol(TEXT), "backColor": sol(PANEL2)}],
            }},
            "pivotTable": {"*": {
                "columnHeaders": [{"fontColor": sol(MUTED), "backColor": sol(PANEL), "fontSize": 8}],
                "rowHeaders": [{"fontColor": sol(TEXT), "backColor": sol(PANEL), "fontSize": 8}],
                "values": [{"fontColorPrimary": sol(TEXT), "backColorPrimary": sol(PANEL),
                            "fontColorSecondary": sol(TEXT), "backColorSecondary": sol(PANEL), "fontSize": 8}],
                "grid": [{"outlineColor": sol(BORDER)}],
            }},
            "card": {"*": {
                "labels": [{"color": sol("#FFFFFF"), "fontSize": 21, "fontFamily": "Segoe UI Semibold"}],
                "categoryLabels": [{"show": False}],
            }},
            "lineChart": {"*": {"lineStyles": [{"strokeWidth": 2.5, "showMarker": False}]}},
            "actionButton": {"*": {"outline": [{"show": False}], "border": [{"show": False}],
                                   "glow": [{"show": False}], "background": [{"show": False}]}},
            "multiRowCard": {"*": {"card": [{"barShow": False, "outlineStyle": 0}]}},
        },
    }


# ============================================================================= WRITE
def write_json(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8", newline="\n")


def main():
    if RP.exists():
        shutil.rmtree(RP)
    RES.mkdir(parents=True)
    bg = render_backgrounds()
    theme_name = "RapidoNight.json"
    write_json(RES / theme_name, theme())

    write_json(RP / "definition.pbir", {
        "$schema": "https://developer.microsoft.com/json-schemas/fabric/item/report/definitionProperties/2.0.0/schema.json",
        "version": "4.0",
        "datasetReference": {"byPath": {"path": f"../{NAME}.SemanticModel"}},
    })
    write_json(RP / ".platform", {
        "$schema": "https://developer.microsoft.com/json-schemas/fabric/gitIntegration/platformProperties/2.0.0/schema.json",
        "metadata": {"type": "Report", "displayName": NAME},
        "config": {"version": "2.0", "logicalId": "6a8e9f1c-2b3d-4e5f-8a9b-0c1d2e3f4a5b"},
    })
    write_json(DEFN / "version.json", {
        "$schema": "https://developer.microsoft.com/json-schemas/fabric/item/report/definition/versionMetadata/1.0.0/schema.json",
        "version": "2.0.0"})
    items = [{"name": theme_name, "path": theme_name, "type": "CustomTheme"}]
    items += [{"name": f, "path": f, "type": "Image"} for f in bg.values()]
    write_json(DEFN / "report.json", {
        "$schema": "https://developer.microsoft.com/json-schemas/fabric/item/report/definition/report/3.0.0/schema.json",
        "themeCollection": {"customTheme": {"name": theme_name, "reportVersionAtImport": {"visual": "1.8.0",
                                                                                           "report": "2.0.0",
                                                                                           "page": "1.3.0"},
                                            "type": "RegisteredResources"}},
        "objects": {"outspacePane": [obj({"expanded": b(False), "visible": b(True)})]},
        "resourcePackages": [{"name": "RegisteredResources", "type": "RegisteredResources", "items": items}],
        "settings": {"useStylableVisualContainerHeader": True, "exportDataMode": "AllowSummarized",
                     "defaultDrillFilterOtherVisuals": True, "allowChangeFilterTypes": True,
                     "useEnhancedTooltips": True, "useDefaultAggregateDisplayName": True},
    })
    order = [pg.name for pg in PAGES.values()]
    write_json(DEFN / "pages" / "pages.json", {
        "$schema": "https://developer.microsoft.com/json-schemas/fabric/item/report/definition/pagesMetadata/1.0.0/schema.json",
        "pageOrder": order, "activePageName": PAGES["home"].name})
    for key, pg in PAGES.items():
        page = {
            "$schema": "https://developer.microsoft.com/json-schemas/fabric/item/report/definition/page/2.0.0/schema.json",
            "name": pg.name, "displayName": pg.display, "displayOption": "FitToPage",
            "height": pg.height, "width": pg.width,
            "objects": {
                "background": [obj({
                    "image": {"image": {"name": s(bg[key]),
                                        "url": {"expr": {"ResourcePackageItem": {"PackageName": "RegisteredResources",
                                                                                  "PackageType": 1,
                                                                                  "ItemName": bg[key]}}},
                                        "scaling": s("Fit")}},
                    "transparency": n(0)})],
                "outspace": [obj({"color": c("#07080B"), "transparency": n(0)})],
            },
        }
        if pg.kind == "tooltip":
            page["type"] = "Tooltip"
            page["visibility"] = "HiddenInViewMode"
            page["pageBinding"] = {"name": uid("binding", key), "type": "Tooltip"}
            page["objects"]["pageSize"] = [obj({"pageSizeTypes": s("Tooltip")})]
            page["objects"]["pageInformation"] = [obj({"pageInformationType": s("Tooltip")})]
        pdir = DEFN / "pages" / pg.name
        write_json(pdir / "page.json", page)
        for v in pg.visuals:
            write_json(pdir / "visuals" / v["name"] / "visual.json", v)
    write_json(ROOT / f"{NAME}.pbip", {
        "$schema": "https://developer.microsoft.com/json-schemas/fabric/pbip/pbipProperties/1.0.0/schema.json",
        "version": "1.0",
        "artifacts": [{"report": {"path": f"{NAME}.Report"}}],
        "settings": {"enableAutoRecovery": True},
    })
    (ROOT / ".gitignore").write_text("**/.pbi/localSettings.json\n**/.pbi/cache.abf\n", encoding="utf-8")
    total = sum(len(pg.visuals) for pg in PAGES.values())
    print(f"pages: {len(PAGES)}  visuals: {total}  backgrounds: {len(bg)}")


# ----------------------------------------------------------------------------- data stats for the art
ZONES = pd.read_csv(ROOT / "Data" / "dim_zone.csv")
_trips_dates = pd.read_csv(ROOT / "Data" / "fact_trips.csv", usecols=["RequestDate"])
STATS = {
    "requests": f"{len(_trips_dates) / 1000:,.0f}K",
    "through": "Data through " + pd.to_datetime(_trips_dates.RequestDate.max()).strftime("%d %b %Y").lstrip("0"),
}

if __name__ == "__main__":
    main()
