"""
Builds the PBIR report for "Ride Intelligence" on real NYC Uber/Lyft data:
designed page backgrounds (incl. a real NYC zone map), theme, 9 story pages, a zone drillthrough page,
a tooltip page, phone layouts, alt text and a clear-all-slicers button.
Output: <root>/Rapido Ride Intelligence.Report/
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
DATA = ROOT / "Data"
W, H = 1280, 720
SC = 2

BG, PANEL, PANEL2, BORDER = "#0B0D12", "#12161E", "#171C26", "#232937"
TEXT, MUTED, DIM = "#E8EAF0", "#A3AAB8", "#6B7280"
YELLOW, TEAL, CORAL, VIOLET, SKY, AMBER, GREEN = "#FFC72C", "#2DD4BF", "#FF5C7A", "#8B8CFF", "#38BDF8", "#FFB020", "#34D399"
FONT = {k: rf"C:\Windows\Fonts\{v}" for k, v in {
    "reg": "segoeui.ttf", "semi": "seguisb.ttf", "bold": "segoeuib.ttf", "light": "segoeuil.ttf",
    "bi": "segoeuiz.ttf", "icon": "SegoeIcons.ttf"}.items()}

SCHEMA_VC = "https://developer.microsoft.com/json-schemas/fabric/item/report/definition/visualContainer/2.4.0/schema.json"
SCHEMA_MOBILE = "https://developer.microsoft.com/json-schemas/fabric/item/report/definition/visualContainerMobileState/1.0.0/schema.json"


def uid(*parts):
    return hashlib.md5("|".join(map(str, parts)).encode()).hexdigest()[:20]

# ----------------------------------------------------------------------------- expression helpers
def lit(v): return {"expr": {"Literal": {"Value": v}}}
def s(v): return lit("'" + str(v).replace("'", "''") + "'")
def n(v): return lit(f"{v}D")
def i(v): return lit(f"{v}L")
def b(v): return lit("true" if v else "false")
def c(h): return {"solid": {"color": s(h)}}
def mexpr(m, t="Key Measures"): return {"Measure": {"Expression": {"SourceRef": {"Entity": t}}, "Property": m}}
def cexpr(t, col): return {"Column": {"Expression": {"SourceRef": {"Entity": t}}, "Property": col}}
def mc(m): return {"solid": {"color": {"expr": mexpr(m)}}}
def mtext(m): return {"expr": mexpr(m)}
def M(name): return ("m", name)
def C(table, col): return ("c", table, col)
def qref(f): return f"Key Measures.{f[1]}" if f[0] == "m" else f"{f[1]}.{f[2]}"
def fexpr(f): return mexpr(f[1]) if f[0] == "m" else cexpr(f[1], f[2])


def proj(f, display=None):
    p = {"field": fexpr(f), "queryRef": qref(f), "nativeQueryRef": f[1] if f[0] == "m" else f[2]}
    if display:
        p["displayName"] = display
    return p


def scope(table, col, value):
    return {"data": [{"scopeId": {"Comparison": {"ComparisonKind": 0, "Left": cexpr(table, col),
                                                 "Right": {"Literal": {"Value": "'" + value + "'"}}}}}]}


WILD = {"data": [{"dataViewWildcard": {"matchingOption": 1}}]}
def wild_meta(f): return {"data": [{"dataViewWildcard": {"matchingOption": 1}}], "metadata": qref(f)}


def obj(props, selector=None):
    o = {"properties": props}
    if selector is not None:
        o["selector"] = selector
    return o


PAD0 = {"padding": [obj({"top": n(0), "bottom": n(0), "left": n(0), "right": n(0)})]}

# ----------------------------------------------------------------------------- page model
class Page:
    def __init__(self, key, display, title=None, slicers=("date", "borough", "company"), kind="normal",
                 width=W, height=H, nav=True):
        self.key, self.name, self.display, self.title = key, uid("page", key), display, title
        self.slicers, self.kind, self.width, self.height, self.nav = slicers, kind, width, height, nav
        self.visuals, self.panels, self.z = [], [], 0

    def add(self, vtype, x, y, w, h, roles=None, objects=None, vco=None, sort=None, title=None, subtitle=None,
            sync=None, header=False, name_hint=None, tooltip_page=None, alt=None, mobile=None, filters=None):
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
        cont = {"background": [obj({"show": b(False)})], "border": [obj({"show": b(False)})],
                "dropShadow": [obj({"show": b(False)})], "visualHeader": [obj({"show": b(header)})]}
        if title is None:
            cont["title"] = [obj({"show": b(False)})]
        else:
            t = {"show": b(True), "fontColor": c(TEXT), "fontSize": n(11), "fontFamily": s("Segoe UI Semibold"),
                 "alignment": s("left"), "text": mtext(title[1]) if isinstance(title, tuple) else s(title)}
            cont["title"] = [obj(t)]
        if subtitle:
            cont["subTitle"] = [obj({"show": b(True), "fontColor": c(MUTED), "fontSize": n(9), "fontFamily": s("Segoe UI"),
                                     "text": mtext(subtitle[1]) if isinstance(subtitle, tuple) else s(subtitle)})]
        alt_text = alt or (title if isinstance(title, str) else None)
        if alt_text:
            cont["general"] = [obj({"altText": s(alt_text)})]
        if tooltip_page:
            cont["visualTooltip"] = [obj({"show": b(True), "type": s("ReportPage"), "section": s(tooltip_page)})]
        if vco:
            cont.update(vco)
        visual["visualContainerObjects"] = cont
        visual["drillFilterOtherVisuals"] = True
        if sync:
            visual["syncGroup"] = {"groupName": sync, "fieldChanges": True, "filterChanges": True}
        v = {"$schema": SCHEMA_VC, "name": uid(self.key, name_hint or "", self.z, vtype),
             "position": {"x": round(x, 2), "y": round(y, 2), "z": self.z * 100, "height": round(h, 2),
                          "width": round(w, 2), "tabOrder": self.z * 100},
             "visual": visual}
        if filters:
            v["filterConfig"] = {"filters": filters}
        if mobile:
            v["_mobile"] = mobile
        self.visuals.append(v)
        return v

    def panel(self, x, y, w, h, style="panel"):
        self.panels.append((x, y, w, h, style))


# ----------------------------------------------------------------------------- visual builders
def card_objects(size, color=None, measure_color=None):
    return {"labels": [obj({"color": mc(measure_color) if measure_color else c(color or "#FFFFFF"), "fontSize": n(size),
                            "fontFamily": s("Segoe UI Semibold"), "labelDisplayUnits": n(0)})],
            "categoryLabels": [obj({"show": b(False)})], "wordWrap": [obj({"show": b(True)})]}


def cg_filter(item):
    """Visual-level filter on the 'Compare' calculation group."""
    return [{"name": uid("cg", item), "field": cexpr("Compare", "Comparison"), "type": "Categorical",
             "filter": {"Version": 2, "From": [{"Name": "c", "Entity": "Compare", "Type": 0}],
                        "Where": [{"Condition": {"In": {"Expressions": [{"Column": {"Expression": {"SourceRef": {"Source": "c"}},
                                                                                     "Property": "Comparison"}}],
                                                        "Values": [[{"Literal": {"Value": "'" + item + "'"}}]]}}}]},
             "howCreated": "User", "isHiddenInViewMode": True}]


def card(page, x, y, w, h, measure, size=21, color=None, measure_color=None, label=None, label_size=9, mobile=None,
         filters=None, hint=""):
    v = page.add("card", x, y, w, h, roles={"Values": [M(measure)]}, objects=card_objects(size, color, measure_color),
                 name_hint=f"card-{measure}-{x}-{y}-{hint}", alt=label or measure, mobile=mobile, filters=filters)
    if label:
        v["visual"]["visualContainerObjects"]["title"] = [obj({
            "show": b(True), "text": s(label), "fontColor": c(MUTED), "fontSize": n(label_size),
            "fontFamily": s("Segoe UI"), "alignment": s("center")})]
    v["visual"]["visualContainerObjects"]["padding"] = [obj({"top": n(4), "bottom": n(0), "left": n(6), "right": n(6)})]
    return v


def sparkline(page, x, y, w, h, measure):
    page.add("areaChart", x, y, w, h, roles={"Category": [C("Date", "WeekStart")], "Y": [M(measure)]},
             objects={"categoryAxis": [obj({"show": b(False)})],
                      "valueAxis": [obj({"show": b(False), "gridlineShow": b(False)})],
                      "legend": [obj({"show": b(False)})],
                      "lineStyles": [obj({"strokeWidth": n(1.5), "showMarker": b(False)})],
                      "dataPoint": [obj({"fill": c(YELLOW)})]},
             vco=PAD0, name_hint=f"spark-{measure}-{x}", alt=f"Weekly trend of {measure}",
             filters=cg_filter("Weekly (complete weeks)"))


def kpi(page, x, y, w, h, label, value, sub=None, sub_color_measure=None, delta=None, spark=None, mini=None, size=22,
        sub_color=MUTED, mobile=None):
    """KPI tile. delta=<measure>: neutral-grey change vs prior 4 weeks via the calculation group.
    spark=<measure>: weekly sparkline (complete weeks only)."""
    page.panel(x, y, w, h, "kpi")
    card(page, x, y + 6, w, 62, value, size=size, label=label, mobile=mobile)
    if delta:
        card(page, x, y + 62, w, 22, delta, size=9, color=MUTED, filters=cg_filter("Change vs prior 4 wks"), hint="delta")
    elif sub:
        card(page, x, y + 62, w, 22, sub, size=9, measure_color=sub_color_measure,
             color=None if sub_color_measure else sub_color)
    if spark:
        sparkline(page, x + 14, y + 86, w - 28, h - 92, spark)
    if mini:
        mini(page, x + 14, y + 86, w - 28, h - 92)


def kpi_std(page, x, y, w, h, label, m, value=None, spark=False, sub=None, **kw):
    kpi(page, x, y, w, h, label, value or m, sub, spark=m if spark else None, **kw)


def row4(y, h=112):
    w = (1056 - 3 * 12) / 4
    return [(212 + k * (w + 12), y, w, h) for k in range(4)]


def chart_common(legend=False, labels=False, legend_pos="TopRight", cat_axis=True, val_axis=True, gridlines=True):
    o = {"legend": [obj({"show": b(legend), "position": s(legend_pos), "labelColor": c(MUTED), "fontSize": n(9),
                         "showTitle": b(False)})],
         "categoryAxis": [obj({"show": b(cat_axis), "labelColor": c(MUTED), "fontSize": n(9), "showAxisTitle": b(False),
                               "gridlineShow": b(False)})],
         "valueAxis": [obj({"show": b(val_axis), "labelColor": c(MUTED), "fontSize": n(9), "showAxisTitle": b(False),
                            "gridlineShow": b(gridlines), "gridlineColor": c("#222836"), "gridlineStyle": s("dotted")})]}
    if labels:
        o["labels"] = [obj({"show": b(True), "color": c(TEXT), "fontSize": n(9)})]
    return o


def series_colors(pairs):
    return [obj({"fill": c(col)}, {"metadata": qref(f)}) for f, col in pairs]


def combo_axis(sec=True):
    return [obj({"show": b(True), "labelColor": c(MUTED), "fontSize": n(9), "gridlineShow": b(True),
                 "gridlineColor": c("#222836"), "gridlineStyle": s("dotted"), "showAxisTitle": b(False),
                 "secShow": b(sec), "secLabelColor": c(MUTED), "secFontSize": n(9)})]


def bar(page, x, y, w, h, cat, val, title, subtitle=None, color=YELLOW, horizontal=True, color_measure=None,
        tooltips=None, sort_desc=True, alt=None, mobile=None):
    o = chart_common(labels=True, val_axis=not horizontal, gridlines=False)
    if horizontal:
        o["valueAxis"] = [obj({"show": b(False), "gridlineShow": b(False)})]
    o["dataPoint"] = [obj({"fill": c(color)})]
    if color_measure:
        o["dataPoint"].append(obj({"fill": mc(color_measure)}, WILD))
    roles = {"Category": [cat], "Y": [val]}
    if tooltips:
        roles["Tooltips"] = tooltips
    sort = [(val if isinstance(val, tuple) else ("m", val["nativeQueryRef"]), "Descending")] if sort_desc else \
        [(cat if isinstance(cat, tuple) else None, "Ascending")]
    return page.add("clusteredBarChart" if horizontal else "clusteredColumnChart", x, y, w, h, roles=roles, objects=o,
                    title=title, subtitle=subtitle, sort=sort, header=True, alt=alt, mobile=mobile)


BTN_OFF = [obj({"show": b(False)})] + [obj({"show": b(False)}, {"id": st}) for st in ("default", "hover", "press", "selected")]


def button(page, x, y, w, h, link, tip, hover=YELLOW, name_hint="btn", text=None, fill=None, text_color="#111318"):
    objects = {"icon": [obj({"show": b(False)}, {"id": "default"})],
               "outline": BTN_OFF, "border": [obj({"show": b(False)})], "background": [obj({"show": b(False)})],
               "glow": [obj({"show": b(False)})]}
    if text:
        objects["text"] = [obj({"show": b(True), "text": s(text), "fontColor": c(text_color), "fontSize": n(9),
                                "fontFamily": s("Segoe UI Semibold")}, {"id": "default"})]
        objects["fill"] = [obj({"show": b(True), "fillColor": c(fill or PANEL2), "transparency": n(0)}, {"id": "default"}),
                           obj({"show": b(True), "fillColor": c(hover), "transparency": n(0)}, {"id": "hover"})]
        objects["shape"] = [obj({"roundEdge": n(8)})]
    else:
        objects["text"] = [obj({"show": b(False)}, {"id": "default"})]
        objects["fill"] = [obj({"show": b(True), "fillColor": c("#FFFFFF"), "transparency": n(100)}, {"id": "default"}),
                           obj({"show": b(True), "fillColor": c(hover), "transparency": n(92)}, {"id": "hover"})]
    page.add("actionButton", x, y, w, h, objects=objects, vco={"visualLink": [obj({"show": b(True), **link, "tooltip": s(tip)})]},
             name_hint=name_hint, alt=tip)


def nav_link(key): return {"type": s("PageNavigation"), "navigationSection": s(PAGES[key].name)}


SLICER_ITEMS = {"items": [obj({"fontColor": c(TEXT), "background": c("#1A2030"), "textSize": n(8.5), "fontFamily": s("Segoe UI"),
                               "outlineColor": c("#2A3142")})]}
def slicer_header(text):
    return [obj({"show": b(True), "fontColor": c(MUTED), "textSize": n(9), "fontFamily": s("Segoe UI Semibold"),
                 "outlineStyle": i(0), "text": s(text)})]


def tiles(page, x, y, w, h, field, display, single=True, name_hint="tiles", size=9, sync=None):
    page.add("slicer", x, y, w, h, roles={"Values": [proj(field, display)]},
             objects={"data": [obj({"mode": s("HorizontalList")})], "general": [obj({"orientation": i(1)})],
                      "header": [obj({"show": b(False)})], "selection": [obj({"singleSelect": b(single)})],
                      "items": [obj({"fontColor": c(TEXT), "background": c(PANEL2), "textSize": n(size),
                                     "outlineStyle": i(0)})]},
             name_hint=name_hint, alt=f"{display} selector", sync=sync)


def headline(page, y, measure):
    page.panel(212, y, 1056, 40, "headline")
    page.add("multiRowCard", 232, y + 6, 1028, 30, roles={"Values": [M(measure)]},
             objects={"card": [obj({"barShow": b(False), "outlineStyle": i(0), "cardPadding": n(0), "cardBackground": c(PANEL)})],
                      "cardTitle": [obj({"color": c("#FFFFFF"), "fontSize": n(11), "fontFamily": s("Segoe UI Semibold"), "bold": b(False)})],
                      "dataLabels": [obj({"color": c("#FFFFFF"), "fontSize": n(11), "fontFamily": s("Segoe UI Semibold")})],
                      "categoryLabels": [obj({"show": b(False)})]},
             vco=PAD0, name_hint="headline", alt="Key takeaway for this page", mobile=(8, 70, 304, 60))


def header(page):
    page.add("textbox", 206, 4, 560, 44, objects={"general": [obj({"paragraphs": [
        {"textRuns": [{"value": page.title, "textStyle": {"fontFamily": "Segoe UI Semibold", "fontSize": "18pt",
                                                           "color": "#FFFFFF"}}]}]})]}, name_hint="title",
        alt=page.title, mobile=(8, 4, 304, 36))
    page.add("multiRowCard", 206, 44, 496, 24, roles={"Values": [M("Header Subtitle")]},
             objects={"card": [obj({"barShow": b(False), "outlineStyle": i(0), "cardPadding": n(0), "cardBackground": c(BG)})],
                      "cardTitle": [obj({"color": c(MUTED), "fontSize": n(9), "fontFamily": s("Segoe UI"), "bold": b(False)})],
                      "dataLabels": [obj({"color": c(MUTED), "fontSize": n(9), "fontFamily": s("Segoe UI")})],
                      "categoryLabels": [obj({"show": b(False)})]},
             vco={"padding": [obj({"top": n(0), "bottom": n(0), "left": n(4), "right": n(0)})]}, name_hint="subtitle",
             alt="Current filter selection", mobile=(8, 40, 304, 24))
    slots = hdr_layout(page)
    for key in page.slicers:
        x, w = slots[key]
        label = {"date": "Date range", "borough": "Borough", "company": "Company"}[key]
        page.panel(x, HDR_Y, w, HDR_H, "slicer:" + label)
        bx, by, bw, bh = x + HDR_PAD, HDR_BOX_Y, w - 2 * HDR_PAD, HDR_BOX_H
        if key == "date":
            page.add("slicer", bx, by, bw, bh, roles={"Values": [proj(C("Date", "Date"), "Date range")]},
                     objects={"data": [obj({"mode": s("Between")})], "header": [obj({"show": b(False)})],
                              "date": [obj({"fontColor": c(TEXT), "textSize": n(8.5), "fontFamily": s("Segoe UI"),
                                            "background": c(INPUT)})],
                              "slider": [obj({"show": b(False)})], **SLICER_ITEMS},
                     vco=PAD0, sync="DateRange", name_hint="slicer-date", alt="Date range filter")
        else:
            field = C("Borough", "Borough") if key == "borough" else C("ZoneHour", "Company")
            page.add("slicer", bx, by, bw, bh, roles={"Values": [proj(field, label)]},
                     objects={"data": [obj({"mode": s("Dropdown")})], "header": [obj({"show": b(False)})],
                              "selection": [obj({"selectAllCheckboxEnabled": b(True), "singleSelect": b(False)})],
                              **SLICER_ITEMS},
                     vco=PAD0, sync=label, name_hint=f"slicer-{key}", alt=f"{label} filter")
    if page.slicers:
        x, w = slots["reset"]
        page.panel(x, HDR_Y, w, HDR_H, "reset")
        button(page, x, HDR_Y, w, HDR_H, {"type": s("ClearAllSlicers")}, "Clear all slicers on this page",
               name_hint="reset", text="Reset", fill="#11151D", text_color=MUTED, hover="#2A2414")


def nav_buttons(page):
    """Transparent click targets with alt text for screen readers; icon, label and active pill are drawn in the background."""
    for idx, (key, label, _icon) in enumerate(NAV):
        active = key == page.key or (page.key == "zone" and key == "service")
        objects = {"icon": [obj({"show": b(False)}, {"id": "default"})], "outline": BTN_OFF,
                   "border": [obj({"show": b(False)})], "background": [obj({"show": b(False)})], "glow": [obj({"show": b(False)})],
                   "text": [obj({"show": b(False)}), obj({"show": b(False)}, {"id": "default"})],
                   "fill": [obj({"show": b(True), "fillColor": c("#FFFFFF"), "transparency": n(100)}, {"id": "default"}),
                            obj({"show": b(True), "fillColor": c("#FFFFFF"), "transparency": n(94)}, {"id": "hover"})]}
        page.add("actionButton", 12, NAV_Y0 + idx * NAV_STEP, 172, NAV_H, objects=objects,
                 vco={"visualLink": [obj({"show": b(True), **nav_link(key), "tooltip": s(f"Go to {label}")})]},
                 name_hint=f"nav-{key}", alt=f"Navigate to {label}")


# ============================================================================ DATA FOR LAYOUT / ART
ZONES = pd.read_parquet(DATA / "dim_zone.parquet")
POLYS = {int(k): v for k, v in json.loads((DATA / "map_polygons.json").read_text()).items()}
CARD = json.loads((DATA / "model_card.json").read_text())
_zh = pd.read_parquet(DATA / "fact_zone_hour.parquet", columns=["Date", "Trips"])
STATS = {"trips": int(_zh.Trips.sum()), "start": pd.to_datetime(_zh.Date.min()), "end": pd.to_datetime(_zh.Date.max())}
STATS["trips_txt"] = f"{STATS['trips'] / 1e6:.1f}M"
STATS["period"] = f"{STATS['start']:%d %b} – {STATS['end']:%d %b %Y}".lstrip("0").replace(" 0", " ")
TOT = CARD["totals"]
EXCL = (TOT["airport"] + TOT["scheduled"]) / TOT["kept"]
_all = [pt for rings in POLYS.values() for ring in rings for pt in ring]
MX0, MX1 = min(p[0] for p in _all), max(p[0] for p in _all)
MY0, MY1 = min(p[1] for p in _all), max(p[1] for p in _all)


_zl = pd.read_parquet(DATA / "fact_zone_hour.parquet", columns=["ZoneID", "CleanTrips"] + [f"WM{k}" for k in range(10, 30)])
_zl["Long"] = _zl[[f"WM{k}" for k in range(10, 30)]].sum(axis=1)
_zl = _zl.groupby("ZoneID")[["CleanTrips", "Long"]].sum()
_air = set(ZONES.loc[ZONES.IsAirport == "Airport", "ZoneID"].astype(int)) if "IsAirport" in ZONES else {1, 132, 138}
_net = _zl.drop(index=[z for z in _air if z in _zl.index]).pipe(lambda d: d.Long.sum() / d.CleanTrips.sum())
ZCOL = {}
for _z, _r in _zl.iterrows():
    if int(_z) in _air or _r.CleanTrips < 1000:
        continue
    _ratio = _r.Long / _r.CleanTrips / _net
    ZCOL[int(_z)] = (255, 92, 122, 150) if _ratio >= 2 else (255, 176, 32, 115) if _ratio >= 1.3 else (45, 212, 191, 45)


def map_ranges(pw, ph, pad=1.03):
    cx, cy = (MX0 + MX1) / 2, (MY0 + MY1) / 2
    xr, yr = (MX1 - MX0) * pad, (MY1 - MY0) * pad
    if xr / yr < pw / ph:
        xr = yr * pw / ph
    else:
        yr = xr * ph / pw
    return cx - xr / 2, cx + xr / 2, cy - yr / 2, cy + yr / 2


# ============================================================================ PAGES
NAV = [("home", "Home", "E80F"), ("overview", "Overview", "ECA5"), ("demand", "Demand", "E9D2"),
       ("service", "Service & Gaps", "E707"), ("drivers", "Pricing & Drivers", "E8C7"),
       ("forecast", "Forecast", "F133"), ("plan", "Driver Plan", "E8AB"), ("scenario", "Business Case", "EA80"),
       ("actions", "Recommendations", "E73E"), ("method", "Method & Data", "E946")]
NAV_Y0, NAV_STEP, NAV_H = 120, 41, 34
HDR_Y, HDR_H, HDR_PAD, HDR_BOX_Y, HDR_BOX_H = 6, 62, 10, 28, 30        # header filter grid
HDR_W = {"date": 176, "borough": 140, "company": 120, "reset": 64, "effect": 150}
HDR_GAP, HDR_RIGHT = 10, 1268


def hdr_layout(page):
    """Right-aligned header controls: [effect] [date] [borough] [company] [reset], equal gaps, whatever subset the page has."""
    keys = [k for k in ("effect", "date", "borough", "company") if k in page.slicers or (k == "effect" and page.key in ("plan", "scenario"))]
    keys += ["reset"] if page.slicers else []
    x, out = HDR_RIGHT, {}
    for k in reversed(keys):
        x -= HDR_W[k]
        out[k] = (x, HDR_W[k])
        x -= HDR_GAP
    return out
INPUT = "#1A2030"

PAGES = {
    "home": Page("home", "Home", slicers=()),
    "overview": Page("overview", "Executive Overview", "Executive Overview"),
    "demand": Page("demand", "Demand Patterns", "Demand Patterns"),
    "service": Page("service", "Service & Supply Gaps", "Service Levels & Supply Gaps"),
    "drivers": Page("drivers", "Pricing & Driver Economics", "Pricing & Driver Economics"),
    "forecast": Page("forecast", "Demand Forecast", "Demand Forecast · zone × time band", slicers=("borough",)),
    "plan": Page("plan", "Driver Plan", "Driver Pre-positioning Plan", slicers=("borough",)),
    "scenario": Page("scenario", "Business Case", "Business Case · does the plan pay?", slicers=("borough",)),
    "actions": Page("actions", "Recommendations", "Recommendations · what to do next", slicers=()),
    "method": Page("method", "Method & Data", "Method, Definitions & Limitations", slicers=()),
    "zone": Page("zone", "Zone Deep-dive", "Zone Deep-dive", kind="drill"),
    "tooltip": Page("tooltip", "Zone Tooltip", slicers=(), kind="tooltip", width=320, height=240, nav=False),
}
TOOLTIP = PAGES["tooltip"].name
HOUR_NUM = proj(C("Hour", "Hour"), "Hour of day")
MAP = (222, 290, 500, 380)
BUDGET_LABELS = {"plan": [(420, "Extra driver-hours per week (your decision)", YELLOW)],
                 "scenario": [(352, "Extra driver-hours / week (decision)", YELLOW),
                              (740, "Incentive / driver-hour (assumption)", AMBER),
                              (976, "Riders who churn after a 10+ min wait (assumption)", AMBER)]}


def textbox(page, x, y, w, h, runs, hint, alt=None, align="left"):
    page.add("textbox", x, y, w, h, objects={"general": [obj({"paragraphs": [
        {"textRuns": [{"value": t_, "textStyle": st_} for t_, st_ in para], "horizontalTextAlignment": align} for para in runs]})]},
        name_hint=hint, alt=alt or " ".join(t_ for para in runs for t_, _ in para))


def ts(size, color, font="Segoe UI"):
    return {"fontFamily": font, "fontSize": f"{size}pt", "color": color}


def budget_tiles(page, x, y, w, h, size=9):
    page.add("slicer", x, y, w, h, roles={"Values": [proj(C("Budget", "Driver-hours / week"), "Budget")]},
             objects={"data": [obj({"mode": s("HorizontalList")})], "general": [obj({"orientation": i(1)})],
                      "header": [obj({"show": b(False)})], "selection": [obj({"singleSelect": b(True)})],
                      "items": [obj({"fontColor": c(TEXT), "background": c(PANEL2), "textSize": n(size), "outlineStyle": i(0)})]},
             sync="Budget", name_hint=f"budget-{page.key}", alt="Weekly driver-hour budget selector")


# ---------------- HOME
p = PAGES["home"]
p.panel(212, 12, 1056, 300, "hero")
textbox(p, 236, 30, 600, 26, [[("DATA + AI PROJECT  ·  REAL DATA", ts(9, YELLOW, "Segoe UI Semibold"))]], "kicker")
textbox(p, 234, 42, 600, 80, [[("Ride Intelligence", ts(34, "#FFFFFF", "Segoe UI Bold"))]], "hero-title")
textbox(p, 236, 108, 600, 88, [[("Rapido's playbook, tested on ", ts(17, "#E8EAF0", "Segoe UI Light"))],
                               [(f"{STATS['trips_txt']} real Uber & Lyft trips", ts(17, YELLOW, "Segoe UI Light"))]], "hero-sub")
textbox(p, 236, 200, 600, 50, [[(f"Find where riders wait too long, measure what extra drivers really fix, and decide what to do. "
                                 f"NYC TLC trip records, {STATS['period']}.", ts(10.5, "#AEB4C2"))]], "hero-desc")
t4 = row4(324, 120)
kpi(p, *t4[0], "Trips analysed", "Trips (Text)", "Trips Context", spark="Trips", size=24)
kpi(p, *t4[1], "Median wait to pickup", "Median Wait", "Median Context", spark="Median Wait", size=24)
kpi(p, *t4[2], "1 in 10 riders waits over", "P90 Wait", "P90 Label", spark="P90 Wait", size=24)
kpi(p, *t4[3], "Clean trips waiting 10+ min", "Long Wait %", "Long Wait Context", spark="Long Wait %", size=24)
p.panel(212, 456, 520, 252, "problem")
p.panel(744, 456, 524, 252, "provenance")
for k, target in enumerate(["service", "plan", "actions"]):
    button(p, 232 + k * 164, 560, 152, 128, nav_link(target), f"Open {PAGES[target].display}", name_hint=f"home-{target}")
button(p, 764, 650, 236, 40, nav_link("overview"), "Open the executive overview", name_hint="home-cta")
button(p, 1012, 650, 236, 40, nav_link("method"), "Read the method and data notes", name_hint="home-method")

# ---------------- OVERVIEW
p = PAGES["overview"]
headline(p, 76, "Headline Overview")
t4 = row4(126)
kpi(p, *t4[0], "Trips", "Trips (Text)", "Trips Context", spark="Trips", mobile=(8, 136, 148, 62))
kpi(p, *t4[1], "Rider spend", "Rider Spend (Text)", "Spend Context", spark="Rider Spend", mobile=(164, 136, 148, 62))
kpi_std(p, *t4[2], "Median wait to pickup", "Median Wait", sub="Median Context", spark=True, mobile=(8, 204, 148, 62))
kpi_std(p, *t4[3], "Clean trips waiting 10+ min", "Long Wait %", sub="Long Wait Context", spark=True, mobile=(164, 204, 148, 62))
p.panel(212, 250, 640, 222)
tiles(p, 560, 256, 288, 34, C("Trend Metric", "Metric"), "Metric", name_hint="trend-metric", size=8)
p.add("lineChart", 212, 250, 640, 222,
      roles={"Category": [C("Date", "Date")], "Y": [proj(M("Trend Value"), "Daily"), proj(M("Trend 7D Avg"), "7-day average")]},
      objects={**chart_common(legend=True, legend_pos="Bottom"),
               "valueAxis": [obj({"show": b(True), "start": n(0), "labelColor": c(MUTED), "fontSize": n(9), "showAxisTitle": b(False),
                                  "gridlineShow": b(True), "gridlineColor": c("#222836"), "gridlineStyle": s("dotted")})],
               "dataPoint": series_colors([(M("Trend Value"), "#6B5A2A"), (M("Trend 7D Avg"), YELLOW)]),
               "lineStyles": [obj({"showMarker": b(False)}), obj({"strokeWidth": n(1)}, {"metadata": qref(M("Trend Value"))}),
                              obj({"strokeWidth": n(3)}, {"metadata": qref(M("Trend 7D Avg"))})]},
      title=("m", "Trend Title"), subtitle="Switch the metric with the tiles on the right", header=True,
      alt="Daily trend line with 7-day moving average", mobile=(8, 272, 304, 220))
p.panel(212, 484, 640, 224)
p.add("clusteredColumnChart", 212, 484, 640, 224,
      roles={"Category": [proj(C("Hour", "TimeBand"), "Time of day")], "Y": [proj(M("Long Wait %"), "Waits 10+ min")],
             "Tooltips": [M("Median Wait"), M("P90 Wait"), M("Avg Trips per Day")]},
      objects={**chart_common(labels=True, val_axis=False, gridlines=False),
               "dataPoint": [obj({"fill": c(TEAL)}), obj({"fill": mc("Hour Wait Color")}, WILD)]},
      title="Long waits by time of day", subtitle="Share of clean trips waiting 10+ min · red = 30%+ above the all-day rate, amber = 10%+",
      header=True, sort=[(C("Hour", "TimeBand"), "Ascending")], alt="Long-wait share by time band")
p.panel(864, 250, 404, 222)
bar(p, 864, 250, 404, 222, C("Borough", "Borough"), proj(M("Borough Long Wait %"), "Waits 10+ min"),
    "Clean trips waiting 10+ min, by borough", subtitle="Red = 2x+ network rate · amber = 1.3x+", color_measure="Gap Color",
    tooltips=[M("Trips (M)"), M("Median Wait"), M("P90 Wait")], mobile=(8, 498, 304, 200))
p.panel(864, 484, 404, 224)
p.add("clusteredColumnChart", 864, 484, 404, 224,
      roles={"Category": [HOUR_NUM], "Y": [proj(M("Avg Trips per Day"), "Trips per day")], "Tooltips": [M("Long Wait %"), M("Median Wait")]},
      objects={**chart_common(gridlines=True), "dataPoint": [obj({"fill": c(TEAL)}), obj({"fill": mc("Hour Wait Color")}, WILD)]},
      title="Demand by hour · colour = long-wait level", subtitle="One axis: trips per day · red/amber hours wait longer than the day average",
      header=True, sort=[(C("Hour", "Hour"), "Ascending")], alt="Trips per day by hour coloured by long-wait level")

# ---------------- DEMAND
p = PAGES["demand"]
headline(p, 76, "Headline Demand")
t4 = row4(126)
kpi_std(p, *t4[0], "Avg daily trips", "Avg Daily Trips", sub="Daily Trips Context", spark=True)


def mini_hours(page, x, y, w, h):
    page.add("clusteredColumnChart", x, y, w, h, roles={"Category": [C("Hour", "Hour")], "Y": [M("Trips")]},
             objects={"categoryAxis": [obj({"show": b(False)})], "valueAxis": [obj({"show": b(False)})],
                      "legend": [obj({"show": b(False)})], "dataPoint": [obj({"fill": c(YELLOW)})]},
             vco=PAD0, sort=[(C("Hour", "Hour"), "Ascending")], name_hint="mini-hours", alt="Trips by hour mini chart")


kpi(p, *t4[1], "Peak demand hour", "Peak Hour", "Peak Share Label", mini=mini_hours)
kpi(p, *t4[2], "Weekend share of trips", "Weekend Share", "Weekend Label")
kpi(p, *t4[3], "Airport pickups", "Airport Trip %", "Airport Label")
p.panel(212, 250, 470, 458, "heatlegend")
p.add("pivotTable", 212, 250, 470, 426,
      roles={"Rows": [proj(C("Hour", "HourLabel"), "Hour")], "Columns": [proj(C("Date", "DayShort"), "Day")],
             "Values": [proj(M("Avg Trips per Day"), "Avg trips/day")]},
      objects={"values": [obj({"fontSize": n(6), "backColorPrimary": c(PANEL), "backColorSecondary": c(PANEL)}),
                          obj({"backColor": mc("Heatmap Color"), "fontColor": mc("Heatmap Color")}, wild_meta(M("Avg Trips per Day")))],
               "columnHeaders": [obj({"fontColor": c(MUTED), "backColor": c(PANEL), "fontSize": n(9), "alignment": s("Center"), "outlineStyle": i(0)})],
               "rowHeaders": [obj({"fontColor": c(MUTED), "backColor": c(PANEL), "fontSize": n(7), "outlineStyle": i(0)})],
               "subTotals": [obj({"rowSubtotals": b(False), "columnSubtotals": b(False)})],
               "grid": [obj({"gridVertical": b(True), "gridVerticalColor": c(PANEL), "gridVerticalWeight": n(1),
                             "gridHorizontal": b(True), "gridHorizontalColor": c(PANEL), "gridHorizontalWeight": n(1),
                             "rowPadding": n(0), "outlineColor": c(PANEL)})]},
      title="When riders book · hour × weekday", subtitle="Brighter = more trips per day (scale below) · hover a cell for the number",
      header=True, alt="Heatmap of average trips per day by hour and weekday")
p.panel(694, 250, 574, 223)
p.add("lineChart", 694, 250, 574, 223,
      roles={"Category": [HOUR_NUM], "Series": [C("Date", "DayType")], "Y": [proj(M("Avg Trips per Day"), "Trips per day")]},
      objects={**chart_common(legend=True), "dataPoint": [obj({"fill": c(YELLOW)}, scope("Date", "DayType", "Weekday")),
                                                          obj({"fill": c(VIOLET)}, scope("Date", "DayType", "Weekend"))],
               "lineStyles": [obj({"strokeWidth": n(3), "showMarker": b(False)})],
               "valueAxis": [obj({"show": b(True), "start": n(0), "labelColor": c(MUTED), "fontSize": n(9), "showAxisTitle": b(False),
                                  "gridlineShow": b(True), "gridlineColor": c("#222836"), "gridlineStyle": s("dotted")})]},
      title="Weekday vs weekend demand curve", subtitle="Average trips per day at each hour", header=True,
      sort=[(C("Hour", "Hour"), "Ascending")])
p.panel(694, 485, 284, 223)
bar(p, 694, 485, 284, 223, C("Borough", "Borough"), proj(M("Rain Effect Waits"), "Wait change in rain"),
    "Waits when it rains", subtitle="Yellow = 90% CI excludes zero", color_measure="Rain Waits Color",
    tooltips=[proj(M("Rain Waits CI"), "90% CI")], alt="Rain effect on waits per borough with significance colouring")
p.visuals[-1]["visual"]["objects"]["categoryAxis"] = [obj({"show": b(True), "labelColor": c(MUTED), "fontSize": n(9),
                                                           "showAxisTitle": b(False), "maxMarginFactor": n(45)})]
p.panel(984, 485, 284, 223)
bar(p, 984, 485, 284, 223, C("Borough", "Borough"), proj(M("Rain Effect Trips"), "Trip change in rain"),
    "Trips when it rains", subtitle="Teal = significant · grey = not", color_measure="Rain Trips Color",
    tooltips=[proj(M("Rain Trips CI"), "90% CI")], alt="Rain effect on trips per borough with significance colouring")
p.visuals[-1]["visual"]["objects"]["categoryAxis"] = [obj({"show": b(True), "labelColor": c(MUTED), "fontSize": n(9),
                                                           "showAxisTitle": b(False), "maxMarginFactor": n(45)})]

# ---------------- SERVICE
p = PAGES["service"]
headline(p, 76, "Headline Service")
t4 = row4(126)
kpi_std(p, *t4[0], "Median wait to pickup", "Median Wait", sub="Median Context", spark=True, mobile=(8, 136, 148, 62))
kpi_std(p, *t4[1], "1 in 10 riders waits over", "P90 Wait", sub="P90 Label", spark=True, mobile=(164, 136, 148, 62))
kpi_std(p, *t4[2], "Clean trips waiting 10+ min", "Long Wait %", sub="Long Wait Context", spark=True)
kpi(p, *t4[3], "Red zones", "Red Zones", "Red Zones Label", sub_color=CORAL, mobile=(8, 204, 304, 62))
p.panel(212, 250, 520, 458, "maplegend")
mx0, mx1, my0, my1 = map_ranges(MAP[2], MAP[3])
p.add("scatterChart", *MAP,
      roles={"Category": [C("Zone", "ZoneLabel")], "X": [M("Map X")], "Y": [M("Map Y")],
             "Tooltips": [M("Clean Trips"), M("Long Wait %"), M("Median Wait"), M("P90 Wait")]},
      objects={"dataPoint": [obj({"fill": c(TEAL)}), obj({"fill": mc("Gap Color")}, WILD)],
               "legend": [obj({"show": b(False)})], "markers": [obj({"transparency": n(0)})],
               "categoryAxis": [obj({"show": b(False), "gridlineShow": b(False), "start": n(mx0), "end": n(mx1)})],
               "valueAxis": [obj({"show": b(False), "gridlineShow": b(False), "start": n(my0), "end": n(my1)})],
               "categoryLabels": [obj({"show": b(False)})]},
      vco=PAD0, header=True, tooltip_page=TOOLTIP, filters=None,
      alt="Filled map of NYC taxi zones coloured by long-wait level, with a dot per zone that reacts to filters",
      mobile=(8, 272, 304, 250))
p.panel(744, 250, 524, 262)
bar(p, 744, 250, 524, 262, C("Zone", "Zone"), proj(M("Top 8 Long Wait"), "Waits 10+ min"),
    "Top 8 red zones (1,000+ clean trips)", subtitle=("m", "Excluded Label"), color_measure="Gap Color",
    tooltips=[M("Trips (K)"), M("Median Wait"), M("P90 Wait")], alt="Eight zones with the highest long-wait share",
    mobile=(8, 528, 304, 220))
p.panel(744, 524, 524, 184)
p.add("lineChart", 744, 524, 524, 184,
      roles={"Category": [HOUR_NUM], "Series": [C("ZoneHour", "Company")], "Y": [proj(M("Long Wait %"), "Waits 10+ min")]},
      objects={**chart_common(legend=True),
               "dataPoint": [obj({"fill": c(YELLOW)}, scope("ZoneHour", "Company", "Uber")),
                             obj({"fill": c(VIOLET)}, scope("ZoneHour", "Company", "Lyft"))],
               "lineStyles": [obj({"strokeWidth": n(2.5), "showMarker": b(False)})]},
      title="When service breaks · Uber vs Lyft", subtitle="Share of clean trips waiting 10+ min, by hour of request",
      header=True, sort=[(C("Hour", "Hour"), "Ascending")])

# ---------------- PRICING & DRIVERS
p = PAGES["drivers"]
headline(p, 76, "Headline Drivers")
t4 = row4(126)
kpi(p, *t4[0], "Driver pay per trip", "Driver Pay per Trip", "Pay per Trip Context", spark="Driver Pay per Trip")
kpi_std(p, *t4[1], "Platform margin", "Platform Margin", sub="Margin Context", spark=True)
kpi_std(p, *t4[2], "Trips priced 25%+ above off-peak", "Premium Trip %", sub="Premium Context", spark=True)
kpi(p, *t4[3], "Price vs waits · hourly r", "Price Wait Corr", "Corr Context")
p.panel(212, 250, 1056, 190)
p.add("tableEx", 212, 250, 1056, 190,
      roles={"Values": [proj(C("ZoneHour", "Company"), "Company"), proj(M("Trips (M)"), "Trips"),
                        proj(M("Company Share"), "Share"), proj(M("Avg Rider Fare"), "Avg rider fare"),
                        proj(M("Premium Trip %"), "Priced 25%+ over off-peak"), proj(M("Driver Pay per Trip"), "Driver pay / trip"),
                        proj(M("Driver Pay Share"), "Driver pay share"), proj(M("Pay per On-trip Hour"), "Pay/h w/ passenger*"),
                        proj(M("Tip Rate"), "Tip rate"), proj(M("Median Wait"), "Median wait"),
                        proj(M("Long Wait %"), "Waits 10+ min")]},
      objects={"values": [obj({"fontSize": n(10)})],
               "columnHeaders": [obj({"fontSize": n(9), "fontColor": c(MUTED), "backColor": c(PANEL), "wordWrap": b(True)})],
               "total": [obj({"totals": b(True), "fontColor": c(TEXT), "backColor": c(PANEL2)})], "grid": [obj({"rowPadding": n(8)})]},
      title="Uber vs Lyft · head to head", subtitle="Real TLC fares, pay and waits in the current filter · *excludes idle time and pickup driving",
      header=True, sort=[(M("Trips (M)"), "Descending")], alt="Table comparing Uber and Lyft on price, pay and service")
p.panel(212, 452, 640, 256)
p.add("scatterChart", 212, 452, 640, 256,
      roles={"Category": [proj(C("Hour", "HourLabel"), "Hour")], "X": [proj(M("Long Wait %"), "Share waiting 10+ min")],
             "Y": [proj(M("Premium Trip %"), "Priced 25%+ over off-peak")], "Tooltips": [M("Avg Trips per Day")]},
      objects={"dataPoint": [obj({"fill": c(YELLOW)})], "legend": [obj({"show": b(False)})],
               "markers": [obj({"transparency": n(10)})], "bubbles": [obj({"bubbleSize": n(-30)})],
               "categoryLabels": [obj({"show": b(True), "color": c(MUTED), "fontSize": n(8)})],
               "categoryAxis": [obj({"show": b(True), "labelColor": c(MUTED), "fontSize": n(9), "showAxisTitle": b(True),
                                     "titleColor": c(MUTED), "titleFontSize": n(9), "gridlineShow": b(False)})],
               "valueAxis": [obj({"show": b(True), "labelColor": c(MUTED), "fontSize": n(9), "showAxisTitle": b(True),
                                  "titleColor": c(MUTED), "titleFontSize": n(9), "gridlineShow": b(True),
                                  "gridlineColor": c("#222836"), "gridlineStyle": s("dotted")})]},
      title="Are trips priced higher in hours with long waits?", subtitle=("m", "Price Wait Subtitle"), header=True,
      alt="Scatter of the 24 hours: long-wait share against share of trips priced 25% above off-peak")
p.panel(864, 452, 404, 256)
p.add("lineChart", 864, 452, 404, 256,
      roles={"Category": [HOUR_NUM], "Series": [C("ZoneHour", "Company")], "Y": [proj(M("Pay per On-trip Hour"), "Pay + tips per on-trip hour")]},
      objects={**chart_common(legend=True),
               "dataPoint": [obj({"fill": c(YELLOW)}, scope("ZoneHour", "Company", "Uber")),
                             obj({"fill": c(VIOLET)}, scope("ZoneHour", "Company", "Lyft"))],
               "lineStyles": [obj({"strokeWidth": n(2.5), "showMarker": b(False)})]},
      title="Driver pay per on-trip hour, by hour", subtitle="*Excludes idle time and driving to pickups", header=True,
      sort=[(C("Hour", "Hour"), "Ascending")])

# ---------------- FORECAST
p = PAGES["forecast"]
headline(p, 76, "Headline Forecast")
t4 = row4(126)
kpi(p, *t4[0], "Next 7 days (non-airport)", "Next 7 Days (Text)", "Forecast Growth Label", mobile=(8, 136, 148, 62))
kpi(p, *t4[1], "Shipped method · zone test error", "Zone WAPE Shipped (test)", "Shipped Method Label", mobile=(164, 136, 148, 62))
kpi(p, *t4[2], "Shipped vs plain naive", "Diff vs Naive", "Shipped vs Naive Label")
kpi(p, *t4[3], "Gradient boosting vs shipped", "Diff vs ML", "ML Label", sub_color=AMBER)
p.panel(212, 250, 1056, 250)
p.add("lineChart", 212, 250, 1056, 250,
      roles={"Category": [C("Forecast", "Date")],
             "Y": [proj(M("Actual Trips (Fcst)"), "Actual"), proj(M("Model Forecast"), "Shipped"), proj(M("ML Forecast"), "Gradient boosting"),
                   proj(M("Forecast Upper"), "80% band high"), proj(M("Forecast Lower"), "80% band low")]},
      objects={**chart_common(legend=True),
               "dataPoint": series_colors([(M("Actual Trips (Fcst)"), "#FFFFFF"), (M("Model Forecast"), YELLOW), (M("ML Forecast"), VIOLET),
                                           (M("Forecast Upper"), "#4B5368"), (M("Forecast Lower"), "#4B5368")]),
               "lineStyles": [obj({"strokeWidth": n(2), "showMarker": b(False)}),
                              obj({"strokeWidth": n(3)}, {"metadata": qref(M("Model Forecast"))}),
                              obj({"lineStyle": s("dotted"), "strokeWidth": n(2)}, {"metadata": qref(M("ML Forecast"))}),
                              obj({"lineStyle": s("dashed"), "strokeWidth": n(1)}, {"metadata": qref(M("Forecast Upper"))}),
                              obj({"lineStyle": s("dashed"), "strokeWidth": n(1)}, {"metadata": qref(M("Forecast Lower"))})]},
      title=("m", "Forecast Chart Title"), subtitle="Each backtest week was forecast using only data available before it",
      header=True, mobile=(8, 272, 304, 220))
p.panel(212, 512, 640, 196)
p.add("pivotTable", 212, 512, 640, 196,
      roles={"Rows": [C("Borough", "Borough")], "Columns": [C("Forecast", "DayLabel")], "Values": [proj(M("Forecast Grid"), "Trips")]},
      objects={"values": [obj({"fontSize": n(9), "backColorPrimary": c(PANEL), "backColorSecondary": c(PANEL)}),
                          obj({"backColor": mc("Forecast Grid Color"), "fontColor": mc("Forecast Grid Font")}, wild_meta(M("Forecast Grid")))],
               "columnHeaders": [obj({"fontColor": c(MUTED), "backColor": c(PANEL), "fontSize": n(9), "alignment": s("Center"), "outlineStyle": i(0)})],
               "rowHeaders": [obj({"fontColor": c(TEXT), "backColor": c(PANEL), "fontSize": n(9), "outlineStyle": i(0)})],
               "subTotals": [obj({"rowSubtotals": b(False), "columnSubtotals": b(False)})],
               "grid": [obj({"gridVertical": b(True), "gridVerticalColor": c(PANEL), "gridVerticalWeight": n(2),
                             "gridHorizontal": b(True), "gridHorizontalColor": c(PANEL), "gridHorizontalWeight": n(2), "rowPadding": n(2)})]},
      title="Next 7 days · forecast trips by borough (thousands)", header=True,
      filters=[{"name": uid("f", "fc-type"), "field": cexpr("Forecast", "Type"), "type": "Categorical",
                "filter": {"Version": 2, "From": [{"Name": "f", "Entity": "Forecast", "Type": 0}],
                           "Where": [{"Condition": {"In": {"Expressions": [{"Column": {"Expression": {"SourceRef": {"Source": "f"}}, "Property": "Type"}}],
                                                           "Values": [[{"Literal": {"Value": "'Forecast'"}}]]}}}]},
                "howCreated": "User", "isHiddenInViewMode": True}],
      alt="Grid of forecast trips per borough for each of the next 7 days")
p.panel(864, 512, 404, 196)
p.add("clusteredColumnChart", 864, 512, 404, 196,
      roles={"Category": [proj(C("Forecast", "Horizon"), "Days ahead")],
             "Y": [proj(M("Model WAPE (borough-day)"), "Shipped"), proj(M("Naive WAPE (borough-day)"), "Plain naive"),
                   proj(M("ML WAPE (borough-day)"), "Gradient boosting")]},
      objects={**chart_common(legend=True),
               "dataPoint": series_colors([(M("Model WAPE (borough-day)"), YELLOW), (M("Naive WAPE (borough-day)"), "#4B5368"),
                                           (M("ML WAPE (borough-day)"), VIOLET)]),
               "categoryAxis": [obj({"show": b(True), "axisType": s("Categorical"), "labelColor": c(MUTED), "fontSize": n(9)})]},
      title="Error by days ahead (borough-day WAPE)", subtitle="Lower is better · gaps are small at the borough level",
      header=True, sort=[(C("Forecast", "Horizon"), "Ascending")])


def effect_toggle(page):
    """Measured vs best-case switch, in the header slot; synced across Driver Plan and Business Case."""
    x, w = hdr_layout(page)["effect"]
    page.panel(x, HDR_Y, w, HDR_H, "slicer:Effect size")
    default = {"filter": {"Version": 2, "From": [{"Name": "e", "Entity": "Effect", "Type": 0}],
                          "Where": [{"Condition": {"In": {"Expressions": [{"Column": {"Expression": {"SourceRef": {"Source": "e"}},
                                                                                       "Property": "Effect size"}}],
                                                          "Values": [[{"Literal": {"Value": "'Measured'"}}]]}}}]}}
    page.add("slicer", x + HDR_PAD, HDR_BOX_Y, w - 2 * HDR_PAD, HDR_BOX_H, roles={"Values": [proj(C("Effect", "Effect size"), "Effect size")]},
             objects={"data": [obj({"mode": s("Dropdown")})], "header": [obj({"show": b(False)})],
                      "selection": [obj({"selectAllCheckboxEnabled": b(False), "singleSelect": b(True)})],
                      "general": [obj({"filter": default})], **SLICER_ITEMS},
             vco=PAD0, sync="Effect", name_hint="effect", alt="Effect size: measured from data or best-case bound")


IN_PLAN = [{"name": uid("f", "in-plan"), "field": cexpr("Plan", "InPlan"), "type": "Categorical",
            "filter": {"Version": 2, "From": [{"Name": "pl", "Entity": "Plan", "Type": 0}],
                       "Where": [{"Condition": {"In": {"Expressions": [{"Column": {"Expression": {"SourceRef": {"Source": "pl"}}, "Property": "InPlan"}}],
                                                       "Values": [[{"Literal": {"Value": "1L"}}]]}}}]},
            "howCreated": "User", "isHiddenInViewMode": True}]

# ---------------- DRIVER PLAN
p = PAGES["plan"]
effect_toggle(p)
p.panel(212, 76, 1056, 62, "budget")
budget_tiles(p, 420, 100, 520, 30)
headline(p, 148, "Headline Plan")
t4 = row4(198, 100)
kpi(p, *t4[0], "Long waits at risk next week", "At-risk Trips (7d)", "Plan Scope Label")
kpi(p, *t4[1], "Avoided by this budget", "Rescued Trips (7d)", "Rescued Label", sub_color=GREEN)
kpi(p, *t4[2], "Extra driver-hours used", "Hours Used", "Slots Label")
kpi(p, *t4[3], "Coverage", "Coverage", "Coverage Label")
p.panel(212, 310, 700, 398)
p.add("tableEx", 212, 310, 700, 398,
      roles={"Values": [proj(C("Plan", "Rank"), "#"), proj(C("Zone", "ZoneLabel"), "Zone"), proj(C("Plan", "TimeBand"), "Band"),
                        proj(M("Plan Long Wait Rate"), "Waits 10+"), proj(M("At-risk Trips (7d)"), "At risk/wk"),
                        proj(M("Hours Used"), "Extra h"), proj(M("Rescued Trips (7d)"), "Avoided"),
                        proj(M("In Budget"), "Funded")]},
      objects={"values": [obj({"fontSize": n(9)}), obj({"fontColor": mc("In Budget Color")}, wild_meta(M("In Budget")))],
               "columnHeaders": [obj({"fontSize": n(9), "fontColor": c(MUTED), "backColor": c(PANEL), "wordWrap": b(True)})],
               "total": [obj({"totals": b(False)})]},
      title="Where and when to add drivers", subtitle="Busy non-airport slots, ranked by long waits avoided per extra driver-hour",
      header=True, sort=[(C("Plan", "Rank"), "Ascending")], alt="Ranked zone and time-band driver plan", filters=IN_PLAN)
p.panel(924, 310, 344, 398)
p.add("lineChart", 924, 310, 344, 398,
      roles={"Category": [proj(C("PlanCurve", "BudgetHours"), "Driver-hours per week")],
             "Y": [proj(M("Curve Coverage Best"), "Best case"), proj(M("Curve Coverage Measured"), "Measured")]},
      objects={**chart_common(legend=True, legend_pos="Bottom"),
               "dataPoint": series_colors([(M("Curve Coverage Best"), "#7A8193"), (M("Curve Coverage Measured"), YELLOW)]),
               "lineStyles": [obj({"strokeWidth": n(3), "showMarker": b(False)}),
                              obj({"lineStyle": s("dashed"), "strokeWidth": n(2)}, {"metadata": qref(M("Curve Coverage Best"))})],
               "categoryAxis": [obj({"show": b(True), "axisType": s("Scalar"), "labelColor": c(MUTED), "fontSize": n(9)})]},
      title="Diminishing returns", subtitle=("m", "Elasticity Label"), header=True,
      sort=[(C("PlanCurve", "BudgetHours"), "Ascending")], alt="Share of at-risk long waits avoided by driver-hour budget, measured vs best case")

# ---------------- BUSINESS CASE
p = PAGES["scenario"]
effect_toggle(p)
p.panel(212, 76, 1056, 92, "budget")
budget_tiles(p, 352, 104, 372, 34, size=8)
tiles(p, 740, 104, 220, 34, C("Hourly Cost", "Cost / driver-hour"), "Incentive per hour", name_hint="cost", size=8)
tiles(p, 976, 104, 284, 34, C("Loss Share", "Riders lost after long wait"), "Churn share", name_hint="loss", size=8)
headline(p, 178, "Headline Scenario")
t4 = row4(228)
kpi(p, *t4[0], "Weekly incentive cost", "Weekly Cost", "Cost Label", mobile=(8, 136, 148, 62))
kpi(p, *t4[1], "Long waits avoided / week", "Rescued Trips (7d)", "Rescued Label", sub_color=GREEN)
kpi(p, *t4[2], "Break-even churn share", "Break-even Display", "Break-even Label", sub_color=AMBER, mobile=(164, 136, 148, 62))
kpi(p, *t4[3], "Net value / week (your assumption)", "Net Weekly Value", "Revenue Range Label")
p.panel(212, 352, 520, 304)
p.add("lineChart", 212, 352, 520, 304,
      roles={"Category": [proj(C("PlanCurve", "BudgetHours"), "Driver-hours per week")],
             "Y": [proj(M("Curve Bookings Protected"), "Fares kept / week"), proj(M("Curve Cost"), "Incentive cost / week")]},
      objects={**chart_common(legend=True, legend_pos="Bottom"),
               "dataPoint": series_colors([(M("Curve Bookings Protected"), GREEN), (M("Curve Cost"), CORAL)]),
               "lineStyles": [obj({"strokeWidth": n(3), "showMarker": b(True), "markerSize": n(4)})],
               "categoryAxis": [obj({"show": b(True), "axisType": s("Scalar"), "labelColor": c(MUTED), "fontSize": n(9)})]},
      title="Cost grows linearly, benefit flattens",
      subtitle="Weekly $ at your choices · where green is below red, extra hours lose money",
      header=True, sort=[(C("PlanCurve", "BudgetHours"), "Ascending")], mobile=(8, 272, 304, 220))
p.panel(744, 352, 524, 304)
bar(p, 744, 352, 524, 304, C("Borough", "Borough"), proj(M("Rescued Trips (7d)"), "Long waits avoided / wk"),
    "Where the budget lands", subtitle="Long waits avoided per week by borough (network plan, selected budget)", color=GREEN)
p.panel(212, 666, 1056, 42, "note")
textbox(p, 228, 670, 1030, 36, [[("How to read this: ", ts(9, YELLOW, "Segoe UI Semibold")),
                                  ("the effect is estimated from driver arrivals (observational); best case assumes every positioned driver "
                                   "serves an at-risk rider. Drivers still earn fares, so cost is only the incentive.", ts(9, MUTED))]],
        "scenario-note")

# ---------------- RECOMMENDATIONS
p = PAGES["actions"]
EL = CARD["elasticity"]
PLS = CARD["plan"]
_b3, _b0 = EL["tiers"]["3"]["beta"], EL["tiers"]["0"]["beta"]
_wx = pd.read_parquet(DATA / "fact_weather_effect.parquet")
_wait_fx = _wx[_wx.Metric == "Avg clean wait"]
_trip_fx = _wx[_wx.Metric == "Trips"]
_wsig = int((_wait_fx.Significant == "Yes").sum())
_tw = [CARD["test_wape_selected"], CARD["test_wape_naive"], CARD["test_wape_ml"]]
p.panel(212, 76, 1056, 40, "headline")
textbox(p, 228, 80, 1030, 32, [[("Five actions for Monday, ranked by impact and confidence · full period, all boroughs",
                                 ts(11, "#FFFFFF", "Segoe UI Semibold"))]], "actions-headline")
ACTIONS = [
    ("Add supply where it works: the busiest zones",
     f"10% more drivers arriving cuts waits {abs(_b3) * 10:.1f}% in the busiest quarter of zones but only {abs(_b0) * 10:.1f}% in the most "
     f"remote quarter. Point any extra supply at busy early-morning and late-night slots (Driver Plan page).",
     "Owner: supply ops  ·  KPI: 10+ min share in funded slots  ·  Confidence: medium (observational)"),
    ("Run a 4-week randomised pilot before paying incentives",
     "At the measured effect, paid positioning does not pay back on fares; only the best-case bound does. Randomise extra supply "
     "by slot-week to measure the true effect: the estimate is observational and could be off either way.",
     "Owner: marketplace analytics  ·  KPI: long waits avoided per $  ·  Confidence: high that a pilot is needed"),
    ("Handle remote zones with policy, not drivers",
     f"{PLS['structural_slots']} low-volume slots (Breezy Point, City Island, Broad Channel, parts of Staten Island) wait 10+ min on 20%+ of trips, "
     "but extra drivers move waits least there. Show honest ETAs, offer scheduled rides, widen the dispatch radius.",
     "Owner: product  ·  KPI: cancellations after ETA shown  ·  Confidence: medium"),
    ("Run a rain playbook",
     f"Rain lengthens waits {_wait_fx.Effect.min() * 100:+.0f}% to {_wait_fx.Effect.max() * 100:+.0f}% ({_wsig} of 5 boroughs significant) while trips "
     f"move only {_trip_fx.Effect.min() * 100:+.0f}% to {_trip_fx.Effect.max() * 100:+.0f}%. Trigger driver nudges from the weather forecast.",
     "Owner: marketplace ops  ·  KPI: P90 wait in wet hours  ·  Confidence: high"),
    ("Staff with the simple forecast, and log what is missing",
     f"The 3-week same-weekday average is within {(max(_tw) - min(_tw)) * 100:.1f} pp of ML at ~{CARD['test_wape_selected'] * 100:.0f}% zone error. "
     "Start logging cancellations, no-driver-found and driver online hours: they unlock true supply and demand.",
     "Owner: analytics + data engineering  ·  KPI: forecast WAPE, data coverage  ·  Confidence: high"),
]
for k, (title, body, meta) in enumerate(ACTIONS):
    y = 128 + k * 116
    p.panel(212, y, 640, 108, f"action{k + 1}")
    textbox(p, 266, y + 8, 578, 96, [[(title, ts(11.5, "#FFFFFF", "Segoe UI Semibold"))], [(body, ts(9, "#C9CED8"))],
                                     [(meta, ts(8.5, YELLOW))]], f"action-{k + 1}", alt=f"Action {k + 1}: {title}. {body} {meta}")
p.panel(864, 128, 404, 580, "transfer")
_H, _B = ts(12, "#FFFFFF", "Segoe UI Semibold"), ts(10, "#C9CED8")
TRANSFER = [("Does this transfer to Rapido?", ts(15, YELLOW, "Segoe UI Semibold")), (" ", _B),
            ("What transfers", _H),
            ("•  The wait metric: median, P90 and 10+ min share on clean trips", ts(9, "#C9CED8")),
            ("•  Supply elasticity from driver arrivals, with fixed effects", ts(9, "#C9CED8")),
            ("•  Validation-then-test forecasting and a break-even view of incentives", ts(9, "#C9CED8")), (" ", _B),
            ("What changes", _H),
            ("•  Bike taxis and autos: shorter trips, denser supply, a different elasticity", ts(9, "#C9CED8")),
            ("•  Fares in ₹ and thinner margins: the break-even moves", ts(9, "#C9CED8")),
            ("•  Monsoon, not summer showers: expect larger rain effects", ts(9, "#C9CED8")),
            ("•  Rapido logs cancellations and online hours, so demand and idle time can be measured directly", ts(9, "#C9CED8")), (" ", _B),
            ("First 30 days at Rapido", _H),
            ("1.  Re-run this pipeline on 3 months of one city's trip logs", ts(9, "#C9CED8")),
            ("2.  Re-estimate elasticity per zone tier and time band", ts(9, "#C9CED8")),
            ("3.  Launch the randomised supply pilot in the busiest tier", ts(9, "#C9CED8"))]
TRANSFER = [(t_, _B if st_ == ts(9, "#C9CED8") else st_) for t_, st_ in TRANSFER]
textbox(p, 880, 140, 376, 560, [[run] for run in TRANSFER], "transfer", alt="Does this transfer to Rapido: what transfers, what changes, first 30 days")

# ---------------- METHOD
p = PAGES["method"]
mc_ = CARD
_t = EL["tiers"]
METHOD = [
    ("Data", [
        f"NYC TLC High-Volume For-Hire Vehicle trip records (Uber, Lyft), {STATS['period']}: {TOT['kept'] / 1e6:.1f}M trips after cleaning.",
        f"Service metrics use clean trips: airport pickups ({TOT['airport'] / TOT['kept']:.1%}) and 30+ min request-to-pickup gaps "
        f"({TOT['scheduled'] / TOT['kept']:.1%}, likely scheduled) are excluded.",
        "Driver arrivals = drop-offs of trips that started in another zone, per zone and hour (57M).",
        "Hourly weather for 5 borough points (Open-Meteo). Zones and boundaries from TLC."]),
    ("Definitions", [
        "Wait = request to pickup. Long wait = 10+ min. Median and P90 are interpolated within 1-minute buckets.",
        "Red zone = non-airport zone with 1,000+ clean trips and a long-wait rate ≥ 2× the network rate.",
        "Premium trip = base fare 25%+ above a per-month weekday 10am–2pm fare model (miles, minutes).",
        "Pay per on-trip hour excludes idle time and driving to pickups, so real hourly earnings are lower."]),
    ("Forecast", [
        f"Grain: {mc_['grain']}, {mc_['series']:,} series; 4 weekly origins, each fitted on prior data only.",
        "Validation weeks (first 2) choose the method; test weeks (last 2) score it. Metric: WAPE.",
        f"Test WAPE: shipped {mc_['test_wape_selected']:.1%}, plain naive {mc_['test_wape_naive']:.1%}, gradient boosting {mc_['test_wape_ml']:.1%}.",
        f"Shipped − naive 90% CI {mc_['diff_vs_naive_ci90'][0] * 100:+.1f} to {mc_['diff_vs_naive_ci90'][1] * 100:+.1f} pp (not significant); "
        f"ML beat shipped on test by {mc_['diff_vs_ml_ci90'][0] * 100:.1f}–{mc_['diff_vs_ml_ci90'][1] * 100:.1f} pp but lost validation, so the validated choice ships."]),
    ("Supply effect & plan", [
        f"log(wait) on log(arrivals last hour), holding pickups fixed; zone×weekday×hour and date×hour fixed effects; "
        f"{EL['n_zone_hours']:,} zone-hours, day-bootstrap 90% CIs.",
        f"Elasticity: overall {EL['overall']['beta']:+.3f}; busiest quartile {_t['3']['beta']:+.3f}, most remote {_t['0']['beta']:+.3f}.",
        f"Assumes 1 extra driver-hour = 1 extra driver arrival in the slot; +10% steps, best first. Floor: {PLS['floor_trips7d']}+ trips, {PLS['floor_atrisk']}+ at-risk a week.",
        "Best case: every positioned driver serves an at-risk rider (upper bound)."]),
    ("Limitations", [
        "Completed trips only: cancellations and 'no driver found' requests are invisible.",
        "The supply effect is observational and could be biased either way, so a randomised pilot should measure it.",
        "Three summer months: no winter or monsoon-like seasonality; a 2-week test window is short.",
        "NYC is a proxy for a Rapido-style market: the methods transfer, the numbers do not."]),
    ("Engineering", [
        "Rebuild: scripts 01 (data) → 02 (model) → 03 (report) → 04 (validate). Re-running 02 re-points DataFolder.",
        "Row-level security: one role per borough (e.g. 'Brooklyn manager') filters every page through Borough.",
        "Publish + refresh steps are in PUBLISH.md (gateway or cloud storage for the Parquet files).",
        "Every measure is tested against the live model; every visual reference is schema-validated."]),
]
for k, (head, lines) in enumerate(METHOD):
    x = 212 + (k % 2) * 534
    y = 80 + (k // 2) * 212
    p.panel(x, y, 522, 200)
    paras = [[(head, ts(13, YELLOW, "Segoe UI Semibold"))]] + [[("•  " + ln, ts(9, TEXT))] for ln in lines]
    textbox(p, x + 12, y + 8, 498, 188, paras, f"method-{k}", alt=f"Method notes: {head}")

# ---------------- ZONE DRILLTHROUGH
p = PAGES["zone"]
p.add("card", 286, 76, 900, 40, roles={"Values": [M("Drill Zone Title")]}, objects=card_objects(15, YELLOW),
      name_hint="drill-title", alt="Selected zone")
p.panel(212, 76, 64, 40, "back")
button(p, 212, 76, 64, 40, {"type": s("Back")}, "Back to the previous page", name_hint="back")
t4 = row4(126)
kpi(p, *t4[0], "Trips", "Trips (Text)", "Trips Context")
kpi_std(p, *t4[1], "Median wait", "Median Wait", sub="Median Context")
kpi_std(p, *t4[2], "Clean trips waiting 10+ min", "Long Wait %", sub="Long Wait Context")
kpi_std(p, *t4[3], "Trips priced 25%+ above off-peak", "Premium Trip %", sub="Premium Context")
p.panel(212, 250, 640, 223)
p.add("clusteredColumnChart", 212, 250, 640, 223,
      roles={"Category": [HOUR_NUM], "Y": [proj(M("Avg Trips per Day"), "Trips per day")], "Tooltips": [M("Long Wait %"), M("Median Wait")]},
      objects={**chart_common(gridlines=True), "dataPoint": [obj({"fill": c(TEAL)}), obj({"fill": mc("Hour Wait Color")}, WILD)]},
      title="This zone by hour · colour = long-wait level", subtitle="Red = 30%+ above the zone's all-day 10+ min share · amber = 10%+",
      header=True, sort=[(C("Hour", "Hour"), "Ascending")])
p.panel(212, 485, 640, 223)
p.add("clusteredColumnChart", 212, 485, 640, 223,
      roles={"Category": [C("Wait Band", "Band")], "Y": [proj(M("Wait Band Share"), "Share of clean trips")]},
      objects={**chart_common(labels=True, val_axis=False, gridlines=False),
               "dataPoint": [obj({"fill": c(TEAL)}), obj({"fill": mc("Wait Band Color")}, WILD)]},
      title="How long riders waited (minutes)", header=True, sort=[(C("Wait Band", "Band"), "Ascending")])
p.panel(864, 250, 404, 458)
bar(p, 864, 250, 404, 458, C("Drop Zone", "Drop Zone"), proj(M("Top 10 Destinations"), "Trips"),
    "Top 10 destinations from this zone", color=VIOLET)

# ---------------- TOOLTIP
p = PAGES["tooltip"]
p.add("card", 8, 6, 304, 40, roles={"Values": [M("Tooltip Zone Name")]}, objects=card_objects(12, YELLOW), name_hint="tt-name")
for k, (label, m) in enumerate([("Trips", "Trips (Text)"), ("Median", "Median Wait"), ("P90", "P90 Wait"), ("10+ min", "Long Wait %")]):
    card(p, 8 + k * 76, 46, 74, 58, m, size=12, label=label, label_size=8)
p.add("clusteredColumnChart", 8, 108, 304, 126, roles={"Category": [HOUR_NUM], "Y": [proj(M("Long Wait %"), "10+ min")]},
      objects={**chart_common(val_axis=False, gridlines=False), "dataPoint": [obj({"fill": c(CORAL)})]},
      title="Long-wait share by hour", sort=[(C("Hour", "Hour"), "Ascending")], name_hint="tt-hours")

# ---------------- common chrome
for key, pg in PAGES.items():
    if pg.kind == "tooltip":
        continue
    nav_buttons(pg)
    if pg.title:
        header(pg)

# ============================================================================ BACKGROUND ART
def F(kind, size): return ImageFont.truetype(FONT[kind], int(size * SC))
def rgba(hexv, a=255):
    hexv = hexv.lstrip("#")
    return tuple(int(hexv[k:k + 2], 16) for k in (0, 2, 4)) + (a,)
def S(*v): return [int(round(x * SC)) for x in v]


def glow(img, cx, cy, r, color, alpha, blur):
    layer = Image.new("RGBA", img.size, (0, 0, 0, 0))
    ImageDraw.Draw(layer).ellipse(S(cx - r, cy - r, cx + r, cy + r), fill=rgba(color, alpha))
    img.alpha_composite(layer.filter(ImageFilter.GaussianBlur(blur * SC)))


def spaced(d, xy, text, font, fill, spacing):
    x, y = xy
    for ch in text:
        d.text((x, y), ch, font=font, fill=fill)
        x += d.textlength(ch, font=font) + spacing * SC


def rounded(img, x, y, w, h, r=14, fill=PANEL, alpha=235, outline=BORDER, highlight=True):
    layer = Image.new("RGBA", img.size, (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    d.rounded_rectangle(S(x, y, x + w, y + h), radius=r * SC, fill=rgba(fill, alpha), outline=rgba(outline), width=SC)
    if highlight:
        d.line(S(x + r, y + 1, x + w - r, y + 1), fill=(255, 255, 255, 14), width=SC)
    img.alpha_composite(layer)


def tint_box(img, x0, y0, x1, y1, r, color, alpha):
    layer = Image.new("RGBA", img.size, (0, 0, 0, 0))
    ImageDraw.Draw(layer).rounded_rectangle(S(x0, y0, x1, y1), radius=r * SC, fill=rgba(color, alpha))
    img.alpha_composite(layer)
    return ImageDraw.Draw(img)


def draw_icon(d, x, y, code, size, fill): d.text(S(x, y), chr(int(code, 16)), font=F("icon", size), fill=fill)


def draw_map(img, rect, ranges, outline=(255, 199, 44, 46), fill=(255, 199, 44, 10), width=1, glow_it=False):
    x, y, w, h = rect
    x0, x1, y0, y1 = ranges
    layer = Image.new("RGBA", img.size, (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    for rings in POLYS.values():
        for ring in rings:
            pts = [(SC * (x + (px - x0) / (x1 - x0) * w), SC * (y + h - (py - y0) / (y1 - y0) * h)) for px, py in ring]
            if len(pts) >= 3:
                d.polygon(pts, fill=fill, outline=outline, width=max(1, int(width * SC / 2)))
    if glow_it:
        img.alpha_composite(layer.filter(ImageFilter.GaussianBlur(4 * SC)))
    img.alpha_composite(layer)


def draw_choropleth(img, rect, ranges):
    x, y, w, h = rect
    x0, x1, y0, y1 = ranges
    layer = Image.new("RGBA", img.size, (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    for zid, rings in POLYS.items():
        fill = ZCOL.get(int(zid), (75, 83, 104, 40))
        for ring in rings:
            pts = [(SC * (x + (px - x0) / (x1 - x0) * w), SC * (y + h - (py - y0) / (y1 - y0) * h)) for px, py in ring]
            if len(pts) >= 3:
                d.polygon(pts, fill=fill, outline=(11, 13, 18, 255), width=max(1, SC // 2))
    img.alpha_composite(layer)


def base_canvas(page):
    img = Image.new("RGBA", S(page.width, page.height), rgba(BG))
    d = ImageDraw.Draw(img)
    for yy in range(img.size[1]):
        t = yy / img.size[1]
        d.line([(0, yy), (img.size[0], yy)], fill=tuple(int(a + (b_ - a) * t) for a, b_ in zip((13, 15, 21), (9, 10, 14))) + (255,))
    glow(img, 1150, -60, 380, YELLOW, 30, 120)
    glow(img, 520, 820, 420, TEAL, 14, 140)
    return img


def sidebar(img, page):
    layer = Image.new("RGBA", img.size, (0, 0, 0, 0))
    ld = ImageDraw.Draw(layer)
    ld.rectangle(S(0, 0, 196, H), fill=rgba("#0D1016", 240))
    ld.line(S(196, 0, 196, H), fill=rgba("#1C2130"), width=SC)
    img.alpha_composite(layer)
    d = ImageDraw.Draw(img)
    d.rounded_rectangle(S(24, 22, 52, 50), radius=8 * SC, fill=rgba(YELLOW))
    draw_icon(d, 30, 28, "E804", 16, rgba("#111318"))
    d.text(S(62, 18), "ride", font=F("bold", 20), fill=rgba("#FFFFFF"))
    tw = d.textlength("ride", font=F("bold", 20)) / SC
    d.text(S(62 + tw + 1, 18), "iq", font=F("bold", 20), fill=rgba(YELLOW))
    spaced(d, S(26, 60), "RIDE INTELLIGENCE", F("semi", 8.5), rgba(YELLOW), 1.6)
    d.text(S(26, 76), "Rapido's playbook · real NYC data", font=F("reg", 8.5), fill=rgba(MUTED))
    d.line(S(24, 100, 172, 100), fill=rgba("#1E2433"), width=SC)
    for idx, (key, label, icon) in enumerate(NAV):
        y = NAV_Y0 + idx * NAV_STEP
        active = key == page.key or (page.key == "zone" and key == "service")
        if active:
            d = tint_box(img, 12, y, 184, y + NAV_H, 10, YELLOW, 30)
            d.rounded_rectangle(S(12, y + 9, 15, y + NAV_H - 9), radius=2 * SC, fill=rgba(YELLOW))
        draw_icon(d, 28, y + 10, icon, 14, rgba(YELLOW) if active else rgba("#8A91A1"))
        d.text(S(54, y + 8), label, font=F("semi" if active else "reg", 10.5),
               fill=rgba(YELLOW) if active else rgba("#D2D6DE"))
    rounded(img, 12, 548, 172, 160, r=12, fill="#11151C", alpha=255, outline="#1E2433")
    d = ImageDraw.Draw(img)
    draw_icon(d, 24, 562, "E9D9", 13, rgba(YELLOW))
    d.text(S(44, 560), "Real data", font=F("semi", 10), fill=rgba(TEXT))
    for k, line in enumerate(["NYC TLC trip records", "Uber + Lyft, all trips", STATS["period"],
                              f"{STATS['trips_txt']} trips · 263 zones", "Weather: Open-Meteo ×5", "Python · sklearn · DAX"]):
        d.text(S(24, 584 + k * 19), line, font=F("reg", 8.5), fill=rgba(MUTED))


def panels(img, page):
    for (x, y, w, h, style) in page.panels:
        if style == "kpi":
            rounded(img, x, y, w, h, r=14, fill="#131822")
            ImageDraw.Draw(img).rounded_rectangle(S(x + 14, y + 1, x + 40, y + 3), radius=SC, fill=rgba(YELLOW))
        elif style.startswith("slicer:"):
            rounded(img, x, y, w, h, r=10, fill="#11151D", highlight=False)
            ImageDraw.Draw(img).text(S(x + HDR_PAD, y + 6), style.split(":", 1)[1], font=F("semi", 8.5), fill=rgba(MUTED))
        elif style == "reset":
            rounded(img, x, y, w, h, r=10, fill="#11151D", highlight=False)
        elif style == "back":
            rounded(img, x, y, w, h, r=10, fill="#181D27", highlight=False)
            d = ImageDraw.Draw(img)
            d.text(S(x + 12, y + 10), "← Back", font=F("semi", 10), fill=rgba(YELLOW))
        elif style == "headline":
            rounded(img, x, y, w, h, r=12, fill="#141A16", outline="#3A3418")
            ImageDraw.Draw(img).rounded_rectangle(S(x + 1, y + 8, x + 4, y + h - 8), radius=SC, fill=rgba(YELLOW))
        elif style == "note":
            rounded(img, x, y, w, h, r=12, fill="#12161E", outline="#2A3142")
        elif style == "assume":
            rounded(img, x, y, w, h, r=14, fill="#151A16")
            layer = Image.new("RGBA", img.size, (0, 0, 0, 0))
            ImageDraw.Draw(layer).rounded_rectangle(S(x, y, x + w, y + h), radius=14 * SC, outline=rgba(YELLOW, 90), width=SC)
            img.alpha_composite(layer)
            d = ImageDraw.Draw(img)
            draw_icon(d, x + 18, y + 18, "E9E9", 18, rgba(YELLOW))
            d.text(S(x + 48, y + 12), "Your assumptions", font=F("semi", 13), fill=rgba("#FFFFFF"))
            d.text(S(x + 48, y + 34), "Change them and every", font=F("reg", 9), fill=rgba(MUTED))
            d.text(S(x + 48, y + 49), "number below recalculates", font=F("reg", 9), fill=rgba(MUTED))
            d.text(S(420, y + 16), "Cut every rider's wait by", font=F("semi", 9.5), fill=rgba(TEXT))
            d.text(S(840, y + 16), "Extra trips per minute of wait saved (assumption, validate by A/B test)",
                   font=F("semi", 9.5), fill=rgba(AMBER))
        elif style == "map":
            rounded(img, x, y, w, h, r=14)
            d = ImageDraw.Draw(img)
            d.text(S(x + 14, y + 10), "NYC zone map · where riders wait", font=F("semi", 11), fill=rgba(TEXT))
            d.text(S(x + 14, y + 26), "Bubble = trips · red = 2x+ network long-wait rate · hover / right-click a zone",
                   font=F("reg", 8.5), fill=rgba(MUTED))
            draw_map(img, MAP, map_ranges(MAP[2], MAP[3]))
        elif style == "heatlegend":
            rounded(img, x, y, w, h, r=14)
            d = ImageDraw.Draw(img)
            ramp_ = ["#161A23", "#1F2129", "#2E2A1F", "#4A3B17", "#6B5014", "#8F6711", "#B8820E", "#E0A40B", "#FFC72C"]
            lx, ly = x + w - 190, y + h - 24
            d.text(S(lx - 44, ly - 2), "fewer", font=F("reg", 8.5), fill=rgba(MUTED))
            for k, col_ in enumerate(ramp_):
                d.rectangle(S(lx + k * 14, ly, lx + k * 14 + 13, ly + 10), fill=rgba(col_))
            d.text(S(lx + 9 * 14 + 6, ly - 2), "more trips/day", font=F("reg", 8.5), fill=rgba(MUTED))
        elif style == "maplegend":
            rounded(img, x, y, w, h, r=14)
            d = ImageDraw.Draw(img)
            d.text(S(x + 14, y + 10), "NYC zone map · where riders wait 10+ min", font=F("semi", 11), fill=rgba(TEXT))
            d.text(S(x + 14, y + 26), "Fill = full-period 10+ min share vs network · dots follow your filters (hover / right-click)",
                   font=F("reg", 8.5), fill=rgba(MUTED))
            for k, (col_, lab) in enumerate([(CORAL, "2x+ network"), (AMBER, "1.3–2x"), (TEAL, "below 1.3x"),
                                             ("#4B5368", "airport / <1K trips")]):
                lx = x + 14 + k * 118
                d.rectangle(S(lx, y + h - 22, lx + 12, y + h - 12), fill=rgba(col_))
                d.text(S(lx + 18, y + h - 25), lab, font=F("reg", 8.5), fill=rgba(MUTED))
            draw_choropleth(img, MAP, map_ranges(MAP[2], MAP[3]))
        elif style == "budget":
            rounded(img, x, y, w, h, r=14, fill="#151A16")
            layer = Image.new("RGBA", img.size, (0, 0, 0, 0))
            ImageDraw.Draw(layer).rounded_rectangle(S(x, y, x + w, y + h), radius=14 * SC, outline=rgba(YELLOW, 90), width=SC)
            img.alpha_composite(layer)
            d = ImageDraw.Draw(img)
            draw_icon(d, x + 18, y + 18, "E9E9", 18, rgba(YELLOW))
            d.text(S(x + 48, y + 12), "Your levers", font=F("semi", 13), fill=rgba("#FFFFFF"))
            if page.key != "scenario":
                d.text(S(x + 48, y + 33), "Budget is a decision;", font=F("reg", 9), fill=rgba(MUTED))
                d.text(S(x + 48, y + 47), "cost & loss are assumptions", font=F("reg", 9), fill=rgba(MUTED))
            else:
                d.text(S(x + 48, y + 33), "Yellow = decision", font=F("reg", 9), fill=rgba(MUTED))
                d.text(S(x + 48, y + 47), "Amber = assumption", font=F("reg", 9), fill=rgba(MUTED))
            for lx, lab, colr in BUDGET_LABELS.get(page.key, []):
                d.text(S(lx, y + 12), lab, font=F("semi", 9.5), fill=rgba(colr))
        elif style.startswith("action"):
            rounded(img, x, y, w, h, r=14, fill="#131822")
            d = tint_box(img, x + 14, y + 14, x + 44, y + 44, 15, YELLOW, 255)
            num = style.replace("action", "")
            tw = d.textlength(num, font=F("bold", 13)) / SC
            d.text(S(x + 29 - tw / 2, y + 18), num, font=F("bold", 13), fill=rgba("#111318"))
        elif style == "transfer":
            rounded(img, x, y, w, h, r=14, fill="#151A16")
            layer = Image.new("RGBA", img.size, (0, 0, 0, 0))
            ImageDraw.Draw(layer).rounded_rectangle(S(x, y, x + w, y + h), radius=14 * SC, outline=rgba(YELLOW, 90), width=SC)
            img.alpha_composite(layer)
        elif style == "hero":
            hero(img, x, y, w, h)
        elif style in ("problem", "provenance"):
            rounded(img, x, y, w, h, r=14)
        else:
            rounded(img, x, y, w, h, r=14)


def hero(img, x, y, w, h):
    rounded(img, x, y, w, h, r=18, fill="#12151D", alpha=245)
    glow(img, x + w - 230, y + 150, 200, YELLOW, 34, 80)
    rect = (x + 640, y + 14, 380, h - 28)
    draw_map(img, rect, map_ranges(rect[2], rect[3], 1.02), outline=(255, 199, 44, 110), fill=(255, 199, 44, 22),
             glow_it=True)
    d = ImageDraw.Draw(img)
    d.rounded_rectangle(S(x + 32, y + 180, x + 72, y + 184), radius=2 * SC, fill=rgba(YELLOW))
    cx = x + 32
    for chip in ["Python · pyarrow", "scikit-learn", "Power Query", "DAX", "Power BI"]:
        tw = d.textlength(chip, font=F("semi", 9)) / SC
        d.rounded_rectangle(S(cx, y + 250, cx + tw + 22, y + 274), radius=12 * SC, outline=rgba("#353C4D"), width=SC,
                            fill=rgba("#171B24"))
        d.text(S(cx + 11, y + 254), chip, font=F("semi", 9), fill=rgba("#C9CED8"))
        cx += tw + 30


def home_extras(img):
    d = ImageDraw.Draw(img)
    x, y = 212, 456
    d.text(S(x + 22, y + 16), "The question", font=F("semi", 15), fill=rgba("#FFFFFF"))
    d.rounded_rectangle(S(x + 24, y + 42, x + 52, y + 45), radius=SC, fill=rgba(YELLOW))
    for k, line in enumerate(["If a ride-hailing company hired you, could data tell it where riders",
                              "wait too long, what demand is coming, and where drivers should be?"]):
        d.text(S(x + 22, y + 56 + k * 17), line, font=F("reg", 10.5), fill=rgba("#AEB4C2"))
    for k, (icon, l1, l2) in enumerate([("E707", "Find the", "supply gaps"), ("E8AB", "Test extra", "drivers"),
                                        ("E73E", "Five actions", "for Monday")]):
        bx = x + 20 + k * 164
        rounded(img, bx, 560, 152, 128, r=12, fill="#181D27", outline="#2A3142")
        d = tint_box(img, bx + 14, 574, bx + 44, 604, 8, YELLOW, 38)
        draw_icon(d, bx + 21, 581, icon, 16, rgba(YELLOW))
        d.text(S(bx + 14, 614), l1, font=F("semi", 11.5), fill=rgba("#FFFFFF"))
        d.text(S(bx + 14, 632), l2, font=F("semi", 11.5), fill=rgba("#FFFFFF"))
        d.text(S(bx + 14, 660), "Open page  →", font=F("reg", 9), fill=rgba(YELLOW))
    x = 744
    d.text(S(x + 22, y + 16), "Why trust it", font=F("semi", 15), fill=rgba("#FFFFFF"))
    d.rounded_rectangle(S(x + 24, y + 42, x + 52, y + 45), radius=SC, fill=rgba(YELLOW))
    facts = [("E8F1", "Real, complete data", f"Every Uber & Lyft trip in NYC, {STATS['period']}"),
             ("E707", "Clean service metric", f"Airports & likely-scheduled rides excluded ({EXCL:.1%} of trips)"),
             ("F133", "Measured, not assumed", "Supply effect estimated from 57M driver arrivals, with CIs"),
             ("E946", "Limits stated", "Completed trips only: no cancellations or driver online hours")]
    for k, (icon, t1, t2) in enumerate(facts):
        yy = y + 58 + k * 34
        draw_icon(d, x + 24, yy + 4, icon, 14, rgba(YELLOW))
        d.text(S(x + 50, yy), t1, font=F("semi", 10), fill=rgba("#FFFFFF"))
        d.text(S(x + 50, yy + 15), t2, font=F("reg", 9), fill=rgba(MUTED))
    d.rounded_rectangle(S(764, 650, 1000, 690), radius=20 * SC, fill=rgba(YELLOW))
    d.text(S(788, 659), "Open executive overview  →", font=F("semi", 11), fill=rgba("#111318"))
    d.rounded_rectangle(S(1012, 650, 1248, 690), radius=20 * SC, outline=rgba(YELLOW), width=SC)
    d.text(S(1046, 659), "Method & data notes  →", font=F("semi", 11), fill=rgba(YELLOW))
    d = ImageDraw.Draw(img)


def render_backgrounds():
    files = {}
    for key, pg in PAGES.items():
        if pg.kind == "tooltip":
            img = Image.new("RGBA", S(pg.width, pg.height), rgba("#151A23"))
            ImageDraw.Draw(img).rounded_rectangle(S(0, 0, pg.width - 1, pg.height - 1), radius=10 * SC,
                                                  outline=rgba(YELLOW, 120), width=SC)
        else:
            img = base_canvas(pg)
            sidebar(img, pg)
            panels(img, pg)
            if key == "home":
                home_extras(img)
        fname = f"bg_{key}_{uid('bg2', key, STATS['trips'])[:8]}.png"
        img.convert("RGB").save(RES / fname, optimize=True)
        files[key] = fname
    return files


# ============================================================================ THEME
def theme():
    sol = lambda h: {"solid": {"color": h}}
    return {
        "name": "Rapido Night",
        "dataColors": [YELLOW, TEAL, VIOLET, CORAL, SKY, AMBER, "#A3E635", "#F472B6", "#94A3B8", "#FB923C"],
        "foreground": TEXT, "foregroundNeutralSecondary": MUTED, "foregroundNeutralTertiary": DIM,
        "background": PANEL, "backgroundLight": PANEL2, "backgroundNeutral": BORDER, "tableAccent": YELLOW,
        "good": GREEN, "neutral": AMBER, "bad": CORAL, "maximum": YELLOW, "center": "#8F6711", "minimum": "#161A23",
        "hyperlink": YELLOW, "visitedHyperlink": "#E0A40B",
        "textClasses": {"callout": {"fontSize": 22, "fontFace": "Segoe UI Semibold", "color": "#FFFFFF"},
                        "title": {"fontSize": 11, "fontFace": "Segoe UI Semibold", "color": TEXT},
                        "header": {"fontSize": 11, "fontFace": "Segoe UI Semibold", "color": TEXT},
                        "label": {"fontSize": 9, "fontFace": "Segoe UI", "color": MUTED}},
        "visualStyles": {
            "*": {"*": {
                "background": [{"show": False}], "border": [{"show": False}], "dropShadow": [{"show": False}],
                "title": [{"show": True, "fontColor": sol(TEXT), "fontSize": 11, "fontFamily": "Segoe UI Semibold"}],
                "subTitle": [{"fontColor": sol(MUTED), "fontSize": 9}],
                "visualHeader": [{"background": sol(PANEL), "foreground": sol(MUTED), "border": sol(PANEL), "transparency": 0}],
                "visualTooltip": [{"background": sol("#1A1F2A"), "titleFontColor": sol(MUTED), "valueFontColor": sol("#FFFFFF")}],
                "padding": [{"top": 8, "bottom": 8, "left": 12, "right": 12}],
                "categoryAxis": [{"labelColor": sol(MUTED), "fontSize": 9, "showAxisTitle": False, "gridlineShow": False}],
                "valueAxis": [{"labelColor": sol(MUTED), "fontSize": 9, "showAxisTitle": False, "gridlineColor": sol("#222836"),
                               "gridlineStyle": "dotted"}],
                "legend": [{"labelColor": sol(MUTED), "fontSize": 9, "showTitle": False}],
                "labels": [{"color": sol(TEXT), "fontSize": 9}]}},
            "page": {"*": {
                "background": [{"color": sol(BG), "transparency": 0}],
                "outspace": [{"color": sol("#07080B"), "transparency": 0}],
                "outspacePane": [{"backgroundColor": sol(PANEL), "foregroundColor": sol(TEXT), "transparency": 0,
                                  "borderColor": sol(BORDER), "checkboxAndApplyColor": sol(YELLOW), "inputBoxColor": sol(PANEL2)}],
                "filterCard": [{"$id": "Available", "backgroundColor": sol(PANEL2), "foregroundColor": sol(TEXT),
                                "transparency": 0, "border": True, "borderColor": sol(BORDER)},
                               {"$id": "Applied", "backgroundColor": sol("#2A2414"), "foregroundColor": sol(TEXT),
                                "transparency": 0, "border": True, "borderColor": sol(YELLOW)}]}},
            "slicer": {"*": {"items": [{"fontColor": sol(TEXT), "background": sol(PANEL), "textSize": 9}],
                             "header": [{"fontColor": sol(MUTED), "textSize": 9}]}},
            "tableEx": {"*": {
                "columnHeaders": [{"fontColor": sol(MUTED), "backColor": sol(PANEL), "fontSize": 9, "fontFamily": "Segoe UI Semibold"}],
                "values": [{"fontColorPrimary": sol(TEXT), "backColorPrimary": sol(PANEL), "fontColorSecondary": sol(TEXT),
                            "backColorSecondary": sol("#151A23"), "fontSize": 9}],
                "grid": [{"gridVertical": False, "gridHorizontal": True, "gridHorizontalColor": sol("#1E2330"),
                          "rowPadding": 4, "outlineColor": sol(BORDER)}],
                "total": [{"fontColor": sol(TEXT), "backColor": sol(PANEL2)}]}},
            "pivotTable": {"*": {
                "columnHeaders": [{"fontColor": sol(MUTED), "backColor": sol(PANEL), "fontSize": 9}],
                "rowHeaders": [{"fontColor": sol(TEXT), "backColor": sol(PANEL), "fontSize": 9}],
                "values": [{"fontColorPrimary": sol(TEXT), "backColorPrimary": sol(PANEL), "fontColorSecondary": sol(TEXT),
                            "backColorSecondary": sol(PANEL), "fontSize": 9}],
                "grid": [{"outlineColor": sol(BORDER)}]}},
            "card": {"*": {"labels": [{"color": sol("#FFFFFF"), "fontSize": 21, "fontFamily": "Segoe UI Semibold"}],
                           "categoryLabels": [{"show": False}]}},
            "lineChart": {"*": {"lineStyles": [{"strokeWidth": 2.5, "showMarker": False}]}},
            "actionButton": {"*": {"outline": [{"show": False}], "border": [{"show": False}], "glow": [{"show": False}],
                                   "background": [{"show": False}]}},
            "multiRowCard": {"*": {"card": [{"barShow": False, "outlineStyle": 0}]}},
        },
    }


# ============================================================================ WRITE
GITIGNORE = """# Power BI local state and data cache
**/.pbi/localSettings.json
**/.pbi/cache.abf

# Raw inputs: TLC trip files and their aggregation caches are large; small public inputs are kept
Data/raw/*
!Data/raw/taxi_zone_lookup.csv
!Data/raw/taxi_zones.zip
!Data/raw/weather_*.json

# Earlier synthetic version's data, personal files, drafts
Data/legacy_synthetic/
raw_zip/
linkedin/

__pycache__/
*.pyc
"""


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
        "version": "4.0", "datasetReference": {"byPath": {"path": f"../{NAME}.SemanticModel"}}})
    write_json(RP / ".platform", {
        "$schema": "https://developer.microsoft.com/json-schemas/fabric/gitIntegration/platformProperties/2.0.0/schema.json",
        "metadata": {"type": "Report", "displayName": NAME},
        "config": {"version": "2.0", "logicalId": "6a8e9f1c-2b3d-4e5f-8a9b-0c1d2e3f4a5b"}})
    write_json(DEFN / "version.json", {
        "$schema": "https://developer.microsoft.com/json-schemas/fabric/item/report/definition/versionMetadata/1.0.0/schema.json",
        "version": "2.0.0"})
    items = [{"name": theme_name, "path": theme_name, "type": "CustomTheme"}] + \
            [{"name": f, "path": f, "type": "Image"} for f in bg.values()]
    write_json(DEFN / "report.json", {
        "$schema": "https://developer.microsoft.com/json-schemas/fabric/item/report/definition/report/3.0.0/schema.json",
        "themeCollection": {"customTheme": {"name": theme_name, "reportVersionAtImport": {"visual": "1.8.0", "report": "2.0.0",
                                                                                           "page": "1.3.0"},
                                            "type": "RegisteredResources"}},
        "objects": {"outspacePane": [obj({"expanded": b(False), "visible": b(True)})]},
        "resourcePackages": [{"name": "RegisteredResources", "type": "RegisteredResources", "items": items}],
        "settings": {"useStylableVisualContainerHeader": True, "exportDataMode": "AllowSummarized",
                     "defaultDrillFilterOtherVisuals": True, "allowChangeFilterTypes": True, "useEnhancedTooltips": True,
                     "useDefaultAggregateDisplayName": True}})
    write_json(DEFN / "pages" / "pages.json", {
        "$schema": "https://developer.microsoft.com/json-schemas/fabric/item/report/definition/pagesMetadata/1.0.0/schema.json",
        "pageOrder": [pg.name for pg in PAGES.values()], "activePageName": PAGES["home"].name})
    for key, pg in PAGES.items():
        page = {"$schema": "https://developer.microsoft.com/json-schemas/fabric/item/report/definition/page/2.0.0/schema.json",
                "name": pg.name, "displayName": pg.display, "displayOption": "FitToPage", "height": pg.height, "width": pg.width,
                "objects": {"background": [obj({"image": {"image": {"name": s(bg[key]),
                                                                    "url": {"expr": {"ResourcePackageItem": {
                                                                        "PackageName": "RegisteredResources", "PackageType": 1,
                                                                        "ItemName": bg[key]}}},
                                                                    "scaling": s("Fit")}}, "transparency": n(0)})],
                            "outspace": [obj({"color": c("#07080B"), "transparency": n(0)})]}}
        if pg.kind == "tooltip":
            page.update({"type": "Tooltip", "visibility": "HiddenInViewMode",
                         "pageBinding": {"name": uid("binding", key), "type": "Tooltip"}})
            page["objects"]["pageSize"] = [obj({"pageSizeTypes": s("Tooltip")})]
            page["objects"]["pageInformation"] = [obj({"pageInformationType": s("Tooltip")})]
        if pg.kind == "drill":
            fname = uid("drillfilter", key)
            page.update({"type": "Drillthrough", "visibility": "HiddenInViewMode",
                         "pageBinding": {"name": uid("binding", key), "type": "Drillthrough",
                                         "parameters": [{"name": uid("param", key), "boundFilter": fname,
                                                         "fieldExpr": cexpr("Zone", "ZoneLabel")}]},
                         "filterConfig": {"filters": [{"name": fname, "field": cexpr("Zone", "ZoneLabel"),
                                                       "type": "Categorical", "howCreated": "Drillthrough"}]}})
        pdir = DEFN / "pages" / pg.name
        write_json(pdir / "page.json", page)
        for v in pg.visuals:
            mob = v.pop("_mobile", None)
            write_json(pdir / "visuals" / v["name"] / "visual.json", v)
            if mob:
                write_json(pdir / "visuals" / v["name"] / "mobile.json", {
                    "$schema": SCHEMA_MOBILE,
                    "position": {"x": mob[0], "y": mob[1], "z": v["position"]["z"], "width": mob[2], "height": mob[3]}})
    write_json(ROOT / f"{NAME}.pbip", {
        "$schema": "https://developer.microsoft.com/json-schemas/fabric/pbip/pbipProperties/1.0.0/schema.json",
        "version": "1.0", "artifacts": [{"report": {"path": f"{NAME}.Report"}}], "settings": {"enableAutoRecovery": True}})
    (ROOT / ".gitignore").write_text(GITIGNORE, encoding="utf-8")
    print(f"pages: {len(PAGES)}  visuals: {sum(len(pg.visuals) for pg in PAGES.values())}  backgrounds: {len(bg)}")


if __name__ == "__main__":
    main()
