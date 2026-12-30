"""Rebuild the five Gleaminary pages from the existing Overview and model fields."""
import argparse
from copy import deepcopy
from hashlib import sha256
import json

from backup import DEFINITION, PAGES, backup

BASE = "https://developer.microsoft.com/json-schemas/fabric/item/report/definition/"
BG, PANEL, EDGE = "#020E22", "#091C32", "#244058"
MINT, CYAN, GOLD, CORAL = "#78F5CE", "#00DCD4", "#FFCA74", "#FF938B"
WHITE, PALE = "#F4F9FF", "#B6CBE0"
FONT, BOLD = "Segoe UI", "Segoe UI Semibold"
MODEL, WEEK = "DimModel.ModelName", "DimDate.ForecastEvaluationWeekStart"
CITY, STORE = "DimStore.CityLabel", "DimStore.StoreLabel"
CAT, PRODUCT = "DimProduct.FirstCategoryID", "DimProduct.ProductLabel"
DAY, HORIZON, AVAIL = "DimDate.Date", "FactForecast.ForecastHorizonDay", "DimAvailability.AvailabilityLabel"
PRODUCT_ROOT = "DimProduct.Product Hierarchy.FirstCategoryID"
STORE_ROOT = "DimStore.Store Hierarchy.CityLabel"
WAPE, BASELINE, BIAS = "Forecast WAPE", "Baseline WAPE", "Forecast Bias"
REDUCTION, PP = "Relative WAPE Reduction", "WAPE Improvement PP"
ERROR, SIGNED = "Total Absolute Error", "Total Signed Error"
ACTUAL, FORECAST = "Evaluation Actual Sales", "Forecast Sales"
N, AFFECTED, HOURS = "Sales Observations", "Stockout Observations", "Total Stockout Hours"
RATE, AVG = "Stockout Rate", "Average Hours per Stockout Day"
PRIORITY, DIRECTION = "Daily Exception Priority", "Forecast Direction"
LABEL = {
    MODEL: "Forecasting model", WEEK: "Evaluation week", CITY: "City", PRODUCT: "Product",
    STORE: "Store", CAT: "Category", PRODUCT_ROOT: "Category", STORE_ROOT: "City",
    DAY: "Date", "DimProduct.SecondCategoryID": "Subcategory", "DimProduct.ThirdCategoryID": "Category level 3", HORIZON: "Horizon day", AVAIL: "Availability", WAPE: "WAPE",
    BIAS: "Bias", BASELINE: "4-week average", REDUCTION: "Relative reduction",
    ERROR: "Absolute error", SIGNED: "Signed error", ACTUAL: "Actual sales",
    FORECAST: "Forecast sales", HOURS: "Stockout hours", N: "Observations",
    RATE: "Stockout rate", AFFECTED: "Affected observations", PP: "Gain (pp)",
    PRIORITY: "Priority", DIRECTION: "Direction", AVG: "Hours per affected day",
}
FORMAT = {WEEK: "MMM d", DAY: "MMM d", N: "#,0", AFFECTED: "#,0", HOURS: "#,0",
          BIAS: "+0.00%;-0.00%;0.00%", SIGNED: "+#,0.00;-#,0.00;0.00"}
ORIGINAL = {
    "navigation": "06caaeca43a02273cda0", "brand": "f2e7c13648a3e9003417",
    "title": "4a76c83438003e092a84", "period": "1cedcb4d53bdebbb827a",
    MODEL: "333af4f01a23a1b98d0a", WEEK: "c540c68257046da8e007",
    CITY: "a54e92620868001eb0a2", PRODUCT: "7822317606d88a5b005b",
    WAPE: "ba5f7be8b9a22e438370", BIAS: "2c3fa03040d6c6c364c0",
    REDUCTION: "e7dda0853baba7401d75", RATE: "6225229f097a3e156c00",
    "trend": "83fe1cc6dc4e8e7c0300", "bias": "61a3359e9970dc4cd86a",
}


def read(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def uid(*parts):
    return sha256("|".join(parts).encode()).hexdigest()[:20]


def literal(value):
    if isinstance(value, bool):
        value = str(value).lower()
    elif isinstance(value, (int, float)):
        value = f"{value}D"
    else:
        value = "'" + value.replace("'", "''") + "'"
    return {"Literal": {"Value": value}}


def prop(value):
    if isinstance(value, dict):
        return value
    if isinstance(value, str) and value.startswith("#"):
        return {"solid": {"color": {"expr": literal(value)}}}
    return {"expr": literal(value)}


def obj(selector=None, **values):
    entry = {"properties": {key: prop(val) for key, val in values.items()}}
    if selector:
        entry["selector"] = {"id": selector} if isinstance(selector, str) else selector
    return [entry]


def ref(name):
    return name if "." in name else "_Measures." + name


def field(name, alias=None):
    table, *parts = ref(name).split(".")
    source = {"SourceRef": {"Source": alias} if alias else {"Entity": table}}
    if len(parts) == 2:
        hierarchy = {"Hierarchy": {"Expression": source, "Hierarchy": parts[0]}}
        return {"HierarchyLevel": {"Expression": hierarchy, "Level": parts[1]}}
    kind = "Measure" if table == "_Measures" else "Column"
    return {kind: {"Expression": source, "Property": parts[0]}}


def projection(name, label=None, active=None, fmt=None):
    result = dict(field=field(name), queryRef=ref(name), nativeQueryRef=ref(name).split(".")[-1],
                  displayName=label or LABEL.get(name, name))
    if active is not None:
        result["active"] = active
    if fmt or name in FORMAT:
        result["format"] = fmt or FORMAT[name]
    return result


def query(roles, sort=None, descending=False):
    result = {"queryState": {role: {"projections": fields} for role, fields in roles.items()}}
    if sort:
        result["sortDefinition"] = {"sort": [{"field": field(sort),
                                             "direction": "Descending" if descending else "Ascending"}]}
    return result


def rule(name, cases, default):
    branches = [{"Condition": {"Comparison": {"ComparisonKind": op, "Left": field(name),
                                             "Right": literal(cutoff)}}, "Value": literal(color)}
                for op, cutoff, color in cases]
    return {"solid": {"color": {"expr": {"Conditional": {"Cases": branches,
                                                        "DefaultValue": literal(default)}}}}}


def instances(name):
    return {"data": [{"dataViewWildcard": {"matchingOption": 1}}], "metadata": ref(name)}


def top_filter(key, dim, measure, count):
    table = dim.split(".")[0]
    sub = {"Version": 2, "From": [{"Name": "d", "Entity": table, "Type": 0},
                                  {"Name": "m", "Entity": "_Measures", "Type": 0}],
           "Select": [dict(field(dim, "d"), Name=dim)],
           "OrderBy": [{"Direction": 2, "Expression": field(measure, "m")}], "Top": count}
    condition = {"In": {"Expressions": [field(dim, "d")], "Table": {"SourceRef": {"Source": "t"}}}}
    return {"name": uid(key, "top"), "field": field(dim), "type": "TopN", "howCreated": "User",
            "filter": {"Version": 2, "From": [{"Name": "d", "Entity": table, "Type": 0},
                       {"Name": "t", "Type": 2, "Expression": {"Subquery": {"Query": sub}}}],
                       "Where": [{"Condition": condition}]}}


def row(n, y, height, gap=16):
    step = (1360 + gap) / n
    return [(40 + round(step*i), y, round(step*(i+1))-round(step*i)-gap, height) for i in range(n)]


def frame(title, note="", panel=True, pad=12):
    settings = dict(background=obj(show=panel, color=PANEL, transparency=0),
                    border=obj(show=panel, color=EDGE, radius=12, width=1),
                    padding=obj(left=pad, right=pad, top=pad, bottom=pad),
                    title=obj(show=True, text=title, fontFamily=BOLD, fontSize=14, fontColor=WHITE),
                    spacing=obj(customizeSpacing=True, spaceAboveSubtitle=2, spaceAbovePlotArea=8,
                                spaceBelowSubTitle=6),
                    subTitle=obj(show=bool(note), text=note, fontFamily=FONT, fontSize=10, fontColor=PALE))
    return settings


class Page:
    def __init__(self, pid, template, seeds, title, selectors):
        self.pid, self.seeds = pid, seeds
        self.page = read(PAGES / pid / "page.json")
        self.home = pid == template["name"]
        self.page.update(width=1440, height=810, displayOption="FitToPage", visualInteractions=[],
                         objects=deepcopy(template["objects"]), filterConfig=deepcopy(template["filterConfig"]))
        if not self.home:
            self.page["filterConfig"]["filters"][0]["name"] = uid(pid, "evaluation")
            self.page["objects"]["background"] = obj(color=BG, transparency=0)
        self.visuals = {}
        self.text("brand", (40, 14, 230, 50), "Gleaminary", 18, MINT)
        nav = deepcopy(seeds["navigation"]["visual"])
        style = nav["objects"]
        style["fill"], style["text"] = [], []
        for mode, bg, fg in [("default", BG, PALE), ("selected", MINT, BG),
                             ("hover", EDGE, WHITE), ("press", CYAN, BG)]:
            style["fill"] += obj(mode, show=True, fillColor=bg, transparency=0)
            style["text"] += obj(mode, fontFamily=BOLD, fontColor=fg, fontSize=11,
                                 leftMargin=4, rightMargin=4)
        self.add("navigation", (470, 14, 930, 50), nav, "Navigate between the five report pages")
        self.text("title", (40, 84, 800, 54), title, 23, WHITE)
        self.text("period", (850, 96, 550, 38), "HISTORICAL BACKTEST    /    MAY 29 – JUL 2, 2024", 11, MINT, "right")
        for name, rect in zip(selectors, row(len(selectors), 140, 72)):
            self.slicer(name, rect)
        self.reset(selectors)
        self.text("source", (40, 754, 690, 40),
                  "FreshRetailNet-50K    /    Yangyang Wang et al. (2025)    /    CC BY 4.0", 10.5, PALE)
        self.text("context", (740, 754, 660, 40),
                  "Normalized recorded sales    •    Derived analysis by Gleaminary", 10.5, PALE, "right")

    def add(self, key, rect, visual, alt, filters=None):
        seed = self.seeds.get(key, {}) if self.home else {}
        x, y, w, h = rect
        z = (len(self.visuals) + 1) * 1000
        vid = seed.get("name", uid(self.pid, key))
        item = deepcopy(seed)
        visual.setdefault("visualContainerObjects", {})["general"] = obj(altText=alt)
        item.update(name=vid, position=dict(x=x, y=y, width=w, height=h, z=z, tabOrder=z),
                    visual=dict(visual, drillFilterOtherVisuals=True))
        item["$schema"] = self.seeds["navigation"]["$schema"]
        if filters:
            item["filterConfig"] = {"filters": filters}
        self.visuals[key] = item
        return item

    def text(self, key, rect, text, size, color, align="left"):
        typography = {"fontFamily": BOLD if size >= 11 else FONT, "fontSize": f"{size}pt", "color": color}
        paragraph = {"textRuns": [{"value": text, "textStyle": typography}], "horizontalTextAlignment": align}
        objects = {"general": [{"properties": {"paragraphs": [paragraph]}}]}
        self.add(key, rect, dict(visualType="textbox", objects=objects,
                 visualContainerObjects={"padding": obj(left=0, top=0, right=0, bottom=0)}), text)

    def slicer(self, name, rect):
        visual = deepcopy(self.seeds[name if name in self.seeds else PRODUCT]["visual"])
        visual["query"] = query({"Values": [projection(name, active=True, fmt="MMM d, yyyy" if name == WEEK else None)]},
                                WEEK if name == WEEK else None)
        objects = visual["objects"]
        if name == MODEL:
            objects["selection"] = obj(strictSingleSelect=True)
        objects["items"] = obj(fontColor=WHITE, background=PANEL, textSize=11, fontFamily=FONT, padding=6)
        objects["dropdown"] = obj(borderColor=EDGE, borderRadius=6, iconColor=MINT, accentBarShow=False)
        visual["visualContainerObjects"]["title"] = obj(show=True, text=LABEL[name], fontFamily=FONT,
                                                       fontColor=PALE, fontSize=11, heading="Normal")
        self.add(name, rect, visual, "Filter by " + LABEL[name].lower())

    def reset(self, selectors):
        bookmark = uid(self.pid, "reset")
        states = {}
        for key in selectors:
            visual = self.visuals[key]
            change = ({"merge": {"general": visual["visual"]["objects"]["general"]}} if key == MODEL
                      else {"remove": [{"object": "general", "property": "filter"}]})
            states[visual["name"]] = {"singleVisual": {"visualType": "slicer", "objects": change}}
        self.bookmark = {"$schema": BASE+"bookmark/2.1.0/schema.json", "name": bookmark,
                         "displayName": "Reset " + self.page["displayName"],
                         "options": dict(applyOnlyToTargetVisuals=True, targetVisualNames=list(states),
                                         suppressActiveSection=True, suppressDisplay=True, suppressData=False),
                         "explorationState": {"version": "1.3", "activeSection": self.pid,
                                               "sections": {self.pid: {"visualContainers": states}}}}
        objects = dict(text=obj(show=True) + obj("default", show=True, text="Reset filters", fontFamily=BOLD, fontSize=10.5,
                                fontColor=MINT), icon=obj("default", show=False),
                       fill=obj("default", show=True, fillColor=PANEL, transparency=0)
                            + obj("hover", show=True, fillColor=EDGE, transparency=0),
                       outline=obj("default", show=False), shape=obj(tileShape="rectangle", roundEdge=6))
        link = obj(show=True, type="Bookmark", bookmark=bookmark)
        self.add("reset", (282, 20, 142, 38), dict(visualType="actionButton", objects=objects,
                 visualContainerObjects={"visualLink": link, "title": obj(show=False)}),
                 "Restore Gradient boosting and clear the other slicers on this page")

    def ignore(self, source, *targets):
        for target in targets:
            self.page["visualInteractions"].append(dict(source=self.visuals[source]["name"],
                                                       target=self.visuals[target]["name"], type="NoFilter"))

    def cards(self, specs, height=106):
        for (measure, label, accent), rect in zip(specs, row(len(specs), 220, height)):
            size = 26 if len(specs) <= 4 else 22 if len(specs) == 5 else 20
            objects = dict(value=obj("default", fontColor=accent, fontSize=size, fontFamily=BOLD,
                                     horizontalAlignment="left", labelDisplayUnits=1),
                           label=obj("default", show=True, text=label, position="aboveValue", fontColor=PALE,
                                     fontSize=12 if len(specs) <= 4 else 10.5, fontFamily=BOLD,
                                     horizontalAlignment="left"),
                           outline=obj("default", show=False), fillCustom=obj("default", show=False),
                           padding=obj("default", paddingSelection="Custom", paddingIndividual=False, paddingUniform=0))
            container = frame(label, panel=not self.home, pad=14)
            container["title"] = obj(show=False)
            fmt = "+0.000%;-0.000%;0.000%" if measure == BIAS and len(specs) == 6 else None
            self.add(measure, rect, dict(visualType="cardVisual", objects=objects,
                     visualContainerObjects=container,
                     query=query({"Data": [projection(measure, label, fmt=fmt)]})), measure)

    def chart(self, key, rect, title, category, measure, *, note="", tips=(), top=None,
              tint=MINT, kind="clusteredBarChart", drill=(), by_value=False):
        trend = kind == "lineChart"
        roles = {"Category": [projection(category, active=True)] + [projection(d, active=False) for d in drill],
                 "Y": [projection(measure)]}
        axis = dict(show=True, showAxisTitle=False, labelColor=PALE, fontFamily=FONT, fontSize=10)
        objects = dict(categoryAxis=obj(**axis, axisType="Categorical", gridlineShow=False),
                       valueAxis=obj(**axis, gridlineColor=EDGE, gridlineShow=True, gridlineStyle="solid"),
                       legend=obj(show=False), dataPoint=obj(defaultColor=tint))
        if trend:
            roles["Y"] = [projection(WAPE, "Selected model"), projection(BASELINE)]
            objects.update(lineStyles=obj(lineChartType="linear", showMarker=True, markerShape="circle",
                                          markerSize=6, strokeWidth=3),
                           legend=obj(show=True, position="Top", showTitle=False, labelColor=PALE, fontSize=10),
                           dataPoint=obj({"metadata": ref(WAPE)}, fill=MINT)
                                     + obj({"metadata": ref(BASELINE)}, fill=GOLD))
        if measure in (BIAS, SIGNED):
            objects["dataPoint"] = obj(instances(measure), fill=rule(measure, [(3, 0, CORAL), (1, 0, GOLD)], PALE))
            objects["y1AxisReferenceLine"] = obj("0", show=True, value=0, lineColor=PALE, width=1,
                                                 style="solid", transparency=0, position="front")
            if measure == BIAS:
                objects["labels"] = obj(show=True, labelPosition="OutsideEnd", color=WHITE,
                                        fontSize=10, labelPrecision=2, labelDisplayUnits=1)
        if tips:
            roles["Tooltips"] = [projection(name) for name in tips]
        sort = measure if top or by_value else category
        config = frame(title, note, panel=not self.home, pad=18 if self.home else 12)
        config["visualTooltip"] = obj(show=True, background=PANEL, titleFontColor=PALE, valueFontColor=WHITE)
        filters = [top_filter(uid(self.pid, key), category, measure, top)] if top else None
        if category == HORIZON:
            days = {"Expressions": [field(HORIZON, "f")],
                    "Values": [[{"Literal": {"Value": f"{day}L"}}] for day in range(1, 8)]}
            filters = [{"name": uid(self.pid, key, "days"), "field": field(HORIZON),
                        "type": "Categorical", "howCreated": "User",
                        "filter": {"Version": 2, "From": [{"Name": "f", "Entity": "FactForecast", "Type": 0}],
                                   "Where": [{"Condition": {"In": days}}]}}]
        self.add(key, rect, dict(visualType=kind, objects=objects, visualContainerObjects=config,
                 query=query(roles, sort, sort == measure)), title + ". " + note, filters)

    def grid(self, key, rect, title, dim, metrics, *, sort=None, widths=None, labels=None, note=""):
        daily = dim == DAY
        names = [dim, *metrics]
        cols = [projection(name, (labels or {}).get(name)) for name in names]
        if daily:
            roles = {"Values": cols}
        else:
            cols[0]["active"] = True
            roles = {"Rows": cols[:1], "Values": cols[1:]}
        objects = dict(grid=obj(rowPadding=3, gridVertical=False, gridHorizontal=True, gridHorizontalColor=EDGE),
                       columnHeaders=obj(fontColor=MINT, backColor=PANEL, fontFamily=BOLD,
                                         fontSize=10, wordWrap=False, autoSizeColumnWidth=False),
                       values=obj(fontColorPrimary=WHITE, fontColorSecondary=WHITE, backColorPrimary=PANEL,
                                  backColorSecondary=BG, fontFamily=FONT, fontSize=10, wordWrap=False))
        if widths:
            objects["columnWidth"] = [{"selector": {"metadata": ref(name)}, "properties": {"value": prop(w)}}
                                      for name, w in zip(names, widths, strict=True)]
        if daily:
            objects["total"] = obj(totals=False)
            # Colour the model's priority text, keeping its DAX thresholds as the source of truth.
            objects["values"] += obj(instances(PRIORITY), fontColor=rule(
                PRIORITY, [(0, "High", CORAL), (0, "Review", GOLD), (0, "Routine", MINT)], PALE))
        else:
            objects["subTotals"] = obj(rowSubtotals=False, columnSubtotals=False)
            objects["rowHeaders"] = obj(fontColor=WHITE, backColor=PANEL, fontSize=10,
                                        showExpandCollapseButtons=False, wordWrap=False)
        self.add(key, rect, dict(visualType="tableEx" if daily else "pivotTable", objects=objects,
                 query=query(roles, sort or dim, sort == ERROR), visualContainerObjects=frame(title, note)),
                 title + ". " + note)


SCORES = [(WAPE, "Forecast WAPE", MINT), (BIAS, "Forecast bias", GOLD),
          (REDUCTION, "Relative WAPE reduction", MINT)]


def overview(p):
    p.cards(SCORES + [(RATE, "Stockout rate", WHITE)], 122)
    p.chart("trend", (40, 360, 804, 376), "Weekly forecast error", WEEK, WAPE,
            kind="lineChart", note="WAPE by week starting Wednesday   •   All five weeks", tips=(REDUCTION,))
    p.chart("bias", (860, 360, 540, 376), "Weekly forecast bias", WEEK, BIAS,
            note="Underforecast   ←   0   →   Overforecast   •   All five weeks", tips=(SIGNED, DIRECTION))
    p.ignore(WEEK, "trend", "bias")
    p.ignore("trend", "bias")
    p.ignore("bias", "trend")


def performance(p):
    p.cards(SCORES + [(PP, "WAPE improvement (pp)", CYAN)], 96)
    p.grid("models", (40, 330, 672, 204), "Models vs. 4-week average", MODEL,
           [WAPE, BIAS, REDUCTION, PP], sort=WAPE, labels={MODEL: "Model", REDUCTION: "Reduction"},
           widths=[204, 90, 88, 120, 104])
    p.chart("trend", (728, 330, 672, 204), "Weekly WAPE  ·  All weeks", WEEK, WAPE,
            kind="lineChart", tips=(REDUCTION,))
    p.chart("comparison", (40, 548, 672, 196), "Absolute error by model", MODEL, ERROR,
            by_value=True, tint=CYAN, tips=(WAPE, BIAS))
    p.chart("horizon", (728, 548, 672, 196), "WAPE by forecast horizon  ·  Days 1–7", HORIZON, WAPE,
            kind="clusteredColumnChart", tips=(BASELINE, BIAS, ERROR))
    p.ignore(WEEK, "trend")
    p.ignore(MODEL, "models", "comparison")
    for source in ("models", "comparison"):
        p.ignore(source, *(key for key in [MODEL, WEEK, CITY, PRODUCT, WAPE, BIAS, REDUCTION, PP,
                                           "trend", "horizon", "models", "comparison"] if key != source))


def stockouts(p):
    p.cards([(N, "Sales observations", WHITE), (AFFECTED, "Stockout observations", GOLD),
             (RATE, "Stockout rate", CORAL), (HOURS, "Total stockout hours", CYAN),
             (AVG, "Hours per affected day", MINT)], 96)
    p.chart("duration", (40, 330, 672, 204), "Observations by availability duration", AVAIL, N,
            tint=CYAN, tips=(HOURS, AVG))
    p.grid("classification", (728, 330, 672, 204), "Forecast performance by availability", AVAIL,
           [WAPE, BIAS, ERROR, "Evaluated Observations"], widths=[150, 85, 87, 143, 145],
           labels={"Evaluated Observations": "Observations"})
    p.chart("categories", (40, 548, 672, 196), "Stockout hours by category", CAT, HOURS,
            by_value=True, tint=GOLD, tips=(AFFECTED, RATE, AVG))
    p.chart("stores", (728, 548, 672, 196), "Stores with the most stockout hours", STORE, HOURS,
            top=5, tint=CORAL, tips=(AFFECTED, RATE, AVG))


def rankings(p):
    for entity, dim, root, drill, y, color in [
        ("Product", PRODUCT, PRODUCT_ROOT, ("DimProduct.SecondCategoryID", "DimProduct.ThirdCategoryID",
                                            PRODUCT), 220, MINT),
        ("Store", STORE, STORE_ROOT, (STORE,), 490, CYAN)
    ]:
        rank, outage = entity + " Error Rank", entity + " Stockout Rank"
        p.chart(entity+"Top", (40, y, 398, 254), f"Top 10 {entity.lower()}s by absolute error",
                dim, ERROR, top=10, tint=color, tips=(WAPE, BIAS, HOURS))
        p.grid(entity+"Ranks", (454, y, 656, 254), f"{entity} rankings", dim,
               [rank, ERROR, WAPE, BIAS, HOURS, outage], sort=ERROR,
               labels={rank: "Rank", ERROR: "Abs. error", HOURS: "Hours", outage: "Hrs rank"},
               widths=[111, 55, 112, 78, 82, 84, 80])
        p.chart(entity+"Drill", (1126, y, 274, 254), "Stockout hours", root, HOURS, drill=drill,
                note="Drill from " + LABEL[root].lower() + " to " + entity.lower(),
                tint=GOLD, by_value=True, tips=(RATE, AFFECTED))
        p.ignore(entity+"Top", entity+"Ranks")
        p.ignore(entity+"Ranks", entity+"Top")


def exceptions(p):
    p.cards([("High Priority Days", "High-priority days", CORAL), ("Review Days", "Review days", GOLD),
             ("Routine Days", "Routine days", MINT), (BIAS, "Forecast bias", WHITE),
             ("Largest Daily Underforecast", "Max daily underforecast", CORAL),
             ("Largest Daily Overforecast", "Max daily overforecast", GOLD)], 94)
    p.chart("daily", (40, 328, 1360, 180), "Daily signed error", DAY, SIGNED,
            note="Negative values indicate underforecasting. Positive values indicate overforecasting.",
            kind="clusteredColumnChart", tips=(ACTUAL, FORECAST, BIAS, PRIORITY))
    p.grid("detail", (40, 522, 1360, 222), "Daily exception review", DAY,
           [ACTUAL, FORECAST, SIGNED, BIAS, DIRECTION, PRIORITY],
           labels={DAY: "Date", ACTUAL: "Recorded sales", BIAS: "Forecast bias", PRIORITY: "Daily priority"},
           widths=[120, 202, 205, 184, 168, 210, 195],
           note="Demonstration thresholds for absolute bias    /    High ≥ 10%    •    Review ≥ 5% and < 10%    •    Routine < 5%")


COMMON = (MODEL, WEEK, CITY, PRODUCT)
LAYOUTS = [
    ("Overview", "Fresh Retail Demand Forecasting", COMMON, overview),
    ("Performance", "Forecast performance", COMMON, performance),
    ("Stockouts", "Stockout exposure", (MODEL, WEEK, STORE, PRODUCT), stockouts),
    ("Stores & products", "Store and product rankings", (MODEL, CITY, STORE, CAT, PRODUCT), rankings),
    ("Exceptions", "Demand planning exceptions", COMMON, exceptions),
]


def generate():
    ids = read(PAGES / "pages.json")["pageOrder"]
    template = read(PAGES / ids[0] / "page.json")
    seeds = {key: read(PAGES / ids[0] / "visuals" / vid / "visual.json") for key, vid in ORIGINAL.items()}
    output = {}
    bookmarks = DEFINITION / "bookmarks"
    index = {"$schema": BASE+"bookmarksMetadata/1.0.0/schema.json", "items": []}
    for pid, (name, title, selectors, build) in zip(ids, LAYOUTS, strict=True):
        p = Page(pid, template, seeds, title, selectors)
        if p.page["displayName"] != name:
            raise ValueError("Unexpected page name or page order: " + name)
        build(p)
        output[PAGES / pid / "page.json"] = p.page
        for item in p.visuals.values():
            output[PAGES / pid / "visuals" / item["name"] / "visual.json"] = item
        bookmark = p.bookmark["name"]
        index["items"].append({"name": bookmark})
        output[bookmarks / (bookmark + ".bookmark.json")] = p.bookmark
    index_path = bookmarks / "bookmarks.json"
    if index_path.exists() and read(index_path)["items"] != index["items"]:
        raise ValueError("Bookmark list changed outside the generator. Preserve those edits before rebuilding.")
    output[index_path] = index
    return output


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--write", action="store_true", help="snapshot and update managed definitions")
    args = parser.parse_args()
    files = generate()
    changes = {}
    for path, data in files.items():
        content = (json.dumps(data, indent=2, ensure_ascii=False) + "\n").encode()
        if not path.exists() or path.read_bytes() != content:
            changes[path] = content
    print(f"{len(changes)} of {len(files)} managed files differ")
    if changes and args.write:
        # A Desktop save may upgrade the bookmark format independently of the report.
        incompatible = [p.name for p, item in files.items() if p.exists()
                        and read(p).get("$schema") != item.get("$schema")]
        if incompatible:
            parser.error("Desktop schemas differ from generator templates. Update templates first: "
                         + ", ".join(incompatible))
        backup()
        for path, content in changes.items():
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(content)
        print("Report definitions written.")
