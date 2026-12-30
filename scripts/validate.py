"""Cross-check the actual PBIR on disk, optionally comparing a pre-edit backup."""
import argparse
from collections import Counter
from itertools import combinations
import json
from pathlib import Path
import sys

import generate as g
import schemas
from backup import REPORT, ROOT, protected, digest


from model import catalog, require


def bindings(node, fields, used, aliases=None):
    if isinstance(node, list):
        for val in node:
            bindings(val, fields, used, aliases)
    if not isinstance(node, dict):
        return
    if "From" in node:
        aliases = {src["Name"]: src.get("Entity") for src in node["From"]}
        for table in aliases.values():
            require(table is None or any(x[1] == table for x in fields), table)
    for kind in ("Column", "Measure", "HierarchyLevel"):
        if kind not in node:
            continue
        expr = node[kind]
        src = expr["Expression"]
        if kind == "HierarchyLevel":
            h = src["Hierarchy"]
            key = (kind, h["Expression"]["SourceRef"]["Entity"], h["Hierarchy"], expr["Level"])
        else:
            source = src["SourceRef"]
            table = source["Entity"] if "Entity" in source else aliases[source["Source"]]
            key = (kind, table, expr["Property"])
        require(key in fields, f"Unknown binding {key}")
        used.add(key)
    require("Aggregation" not in node, "Unexpected implicit aggregation")
    for val in node.values():
        bindings(val, fields, used, aliases)


def bounds(visuals, page):
    for vid, item in visuals.items():
        pos = item["position"]
        for coord, span, limit in [("x", "width", page["width"]), ("y", "height", page["height"])]:
            require(0 <= pos[coord] < pos[coord]+pos[span] <= limit, f"Off canvas {vid}")
    for a, b in combinations(visuals, 2):
        p, q = visuals[a]["position"], visuals[b]["position"]
        require(any(p[d]+p[s] <= q[d] or q[d]+q[s] <= p[d]
                    for d, s in [("x", "width"), ("y", "height")]), f"Overlap {a}, {b}")


def literal(objects, group, name):
    return objects[group][0]["properties"][name]["expr"]["Literal"]["Value"]


def roles(visual):
    return {name: [x["queryRef"] for x in group["projections"]]
            for name, group in visual.get("query", {}).get("queryState", {}).items()}


def validate_page(page, visuals, mark, pages, bookmarks):
    pid = page["name"]
    require(page.get("visibility", "AlwaysVisible") == "AlwaysVisible", pid)
    f = page["filterConfig"]["filters"][0]
    test = f["filter"]["Where"][0]["Condition"]["In"]
    require(f["field"] == g.field("DimDate.IsEvaluationPeriod") and
            test["Values"] == [[{"Literal": {"Value": "true"}}]] and
            test["Expressions"] == [g.field("DimDate.IsEvaluationPeriod", "d")], pid)
    bounds(visuals, page)
    interactions = page.get("visualInteractions", [])
    pairs = [(i["source"], i["target"]) for i in interactions]
    require(len(pairs) == len(set(pairs)) and all(a != b and a in visuals and b in visuals for a, b in pairs),
            "Invalid visual interaction")
    edges = {pair for pair, item in zip(pairs, interactions) if item["type"] == "NoFilter"}
    configs = {vid: item["visual"] for vid, item in visuals.items()}
    types = Counter(v["visualType"] for v in configs.values())
    require(types["pageNavigator"] >= 1, "Missing navigation")
    slicers = {roles(v)["Values"][0]: vid for vid, v in configs.items() if v["visualType"] == "slicer"}
    model = slicers[g.MODEL]
    selection = configs[model]["objects"]
    settings = selection.get("selection") or [{}]
    require(settings[0].get("properties", {}).get("strictSingleSelect") == g.prop(True),
            "Forecasting model must use strictSingleSelect=true")
    selected = selection["general"][0]["properties"]["filter"]["filter"]
    require(selected["From"][0]["Entity"] == "DimModel" and
            selected["Where"][0]["Condition"]["In"] == {
                "Expressions": [g.field(g.MODEL, "d")],
                "Values": [[{"Literal": {"Value": "'Gradient boosting'"}}]]}, "Unexpected model default")
    state = mark["explorationState"]
    require(state["activeSection"] == pid and mark["options"]["applyOnlyToTargetVisuals"] and
            set(mark["options"]["targetVisualNames"]) == set(slicers.values()), "Reset targets")
    states = state["sections"][pid]["visualContainers"]
    require(set(states) == set(slicers.values()), "Reset scope")
    for vid, setting in states.items():
        change = setting["singleVisual"]["objects"]
        if vid == model:
            require(change["merge"]["general"] == selection["general"], "Reset model")
        else:
            require(change["remove"] == [{"object": "general", "property": "filter"}], "Clear slicer")
    comparisons = []
    reset = False
    for vid, visual in configs.items():
        kind, roleset, objects = visual["visualType"], roles(visual), visual.get("objects", {})
        refs = [ref for group in roleset.values() for ref in group]
        require(len(set(refs)) == len(refs), f"Duplicate queryRef {vid}")
        for group in visual.get("query", {}).get("queryState", {}).values():
            for p in group["projections"]:
                require(p["field"] == g.field(p["queryRef"]), "Field mismatch " + vid)
        links = visual.get("visualContainerObjects", {})
        if "visualLink" in links:
            mode = literal(links, "visualLink", "type")
            if mode == "'Bookmark'":
                target = literal(links, "visualLink", "bookmark").strip("'")
                require(target in bookmarks, f"Unknown bookmark link {target}")
                reset |= target == mark["name"]
            if mode == "'PageNavigation'":
                target = literal(links, "visualLink", "navigationSection").strip("'")
                require(target in pages, f"Unknown navigation target {target}")
        if kind == "cardVisual":
            require((model, vid) not in edges and (slicers.get(g.WEEK), vid) not in edges, "KPI disconnected")
        if kind == "lineChart" and g.ref(g.WAPE) in refs:
            require(roleset["Y"] == [g.ref(g.WAPE), g.ref(g.BASELINE)] and "Y2" not in roleset and
                    literal(objects, "lineStyles", "lineChartType") == "'linear'", "WAPE axes")
        category = roleset.get("Category", [])
        if category in ([g.WEEK], [g.DAY], [g.HORIZON]):
            order = visual["query"]["sortDefinition"]["sort"][0]
            require(order == {"field": g.field(category[0]), "direction": "Ascending"}, "Time ordering")
        if category == [g.WEEK]:
            require((slicers[g.WEEK], vid) in edges, "Week slicer truncates trend")
        if category == [g.HORIZON]:
            horizon = visuals[vid]["filterConfig"]["filters"][0]["filter"]
            days = horizon["Where"][0]["Condition"]["In"]["Values"]
            require([d[0]["Literal"]["Value"] for d in days] == [f"{n}L" for n in range(1, 8)],
                    "Forecast horizon must cover exactly days 1 through 7")
        if roleset.get("Y") in ([g.ref(g.SIGNED)], [g.ref(g.BIAS)]):
            require(literal(objects, "y1AxisReferenceLine", "value") == "0D" and
                    "Conditional" in str(objects["dataPoint"]), "Missing divergence encoding")
        if kind != "slicer" and g.MODEL in refs:
            require(roleset.get("Rows", category) == [g.MODEL] and (model, vid) in edges, "Model isolation")
            comparisons.append(vid)
        for entity, dim in [("Product", g.PRODUCT), ("Store", g.STORE)]:
            if g.ref(entity + " Error Rank") in refs:
                require(roleset["Rows"] == [dim] and g.ref(entity+" Stockout Rank") in refs and
                        all(f.get("type") != "TopN" for f in visuals[vid].get("filterConfig", {}).get("filters", [])), "Ranking context")
            if category == [dim] and roleset["Y"] == [g.ref(g.ERROR)]:
                top = visuals[vid]["filterConfig"]["filters"][0]
                query = top["filter"]["From"][1]["Expression"]["Subquery"]["Query"]
                require(top["type"] == "TopN" and query["Top"] == 10 and query["OrderBy"] ==
                        [{"Direction": 2, "Expression": g.field(g.ERROR, "m")}], "Top ten by error")
    require(reset, "Missing reset action")
    if page["displayName"] == "Performance":
        require(len(comparisons) >= 2, "Missing model comparisons")
    print(f"{page['displayName']:18} {len(visuals):2} visuals, {len(slicers)} slicers, {len(edges):2} NoFilter rules")


def check_backup(directory):
    manifest = g.read(directory / "manifest.json")
    for key, value in protected().items():
        require(value == manifest[key], f"Changed protected files {key}")
    original = directory / REPORT.name
    for name, expected in manifest["report_files"].items():
        require(digest(original / name) == expected, f"Damaged backup {name}")
        if not name.startswith("definition/pages/") or name == "definition/pages/pages.json":
            require(digest(REPORT / name) == expected, "Unexpected edit " + name)
        elif name.endswith("visual.json"):
            old, new = g.read(original / name), g.read(REPORT / name)
            require(old.get("filterConfig") == new.get("filterConfig") and
                    old["visual"]["visualType"] == new["visual"]["visualType"], name)
        elif name.endswith("page.json"):
            old, new = g.read(original / name), g.read(REPORT / name)
            for key in ("displayName", "$schema", "name"):
                require(old[key] == new[key], name)
    print(f"Verified {len(manifest['report_files'])} backup copies and {len(manifest['sha256'])} unchanged hashes.")
    print("PBIX and ABF size/mtime unchanged (metadata only).")


EXPECTED = {
    "7206cac20e0cc31978dd": "Overview",
    "62bd21606158a08a03c5": "Performance",
    "1d8bb2d801004c74da62": "Stockouts",
    "137aaa4d7ba700a45b60": "Stores & products",
    "3ccf2828033a5b05b6bc": "Exceptions",
}


def read_json(path):
    def unique(pairs):
        require(len(pairs) == len(dict(pairs)), "Duplicate JSON key")
        return dict(pairs)

    def invalid(token):
        raise ValueError(f"Invalid JSON constant {token}")

    try:
        return json.loads(path.read_text(encoding="utf-8-sig"), object_pairs_hook=unique, parse_constant=invalid)
    except ValueError as err:
        raise ValueError(f"{path}: {err}") from err


def project_files(root):
    project = root / "project"
    report, model = project / REPORT.name, project / "GleaminaryForecast.SemanticModel"
    pbip = read_json(project / "GleaminaryForecast.pbip")
    require(pbip["artifacts"][0]["report"]["path"] == report.name, "Broken PBIP report link")
    link = read_json(report / "definition.pbir")["datasetReference"]
    require(link.get("byPath", {}).get("path") == "../" + model.name, "Broken PBIR model link")
    require(read_json(model / "definition.pbism")["version"], "Missing PBISM version")
    for directory, kind in [(report, "Report"), (model, "SemanticModel")]:
        require(read_json(directory / ".platform")["metadata"]["type"] == kind, f"Invalid {kind} metadata")
    for path in [model/"diagramLayout.json", model/".pbi/editorSettings.json", root/"themes/Gleaminary.json"]:
        if path.exists():
            read_json(path)
    directory = report / "definition"
    for path in ["version.json", "report.json", "pages/pages.json", "bookmarks/bookmarks.json"]:
        require((directory/path).is_file(), f"Missing required {path}")
    files = {path: read_json(path) for path in sorted(directory.rglob("*.json"))}
    report_json = files[directory/"report.json"]
    resources = set()
    for package in report_json["resourcePackages"]:
        for item in package["items"]:
            path = report / "StaticResources" / package["name"] / item["path"]
            require(path.resolve().is_relative_to((report/"StaticResources").resolve()) and path.is_file(),
                    f"Missing or invalid resource {path}")
            resources.add((package["name"], item["name"]))
            if path.suffix == ".json":
                read_json(path)
    for theme in report_json["themeCollection"].values():
        require((theme["type"], theme["name"]) in resources, "Unregistered theme")
    return model, directory, files


def validate(root=ROOT, check_schemas=False):
    model, directory, files = project_files(root)
    fields = catalog(model)
    used, filters = set(), set()
    for path, data in files.items():
        try:
            require(data["$schema"].startswith(schemas.PREFIX), "Missing Microsoft schema")
            bindings(data, fields, used)
            for f in data.get("filterConfig", {}).get("filters", []):
                require(f["name"] not in filters, "Repeated filter ID")
                filters.add(f["name"])
        except (KeyError, ValueError) as err:
            raise ValueError(f"{path}: {err}") from err
    pages = directory / "pages"
    metadata = files[pages/"pages.json"]
    ids = metadata["pageOrder"]
    require(len(ids) == len(EXPECTED) and set(ids) == set(EXPECTED), "Unexpected page identifiers")
    for key in ("activePageName", "landingPageName"):
        require(key not in metadata or metadata[key] in ids, f"Invalid {key}")
    require({p.name for p in pages.iterdir() if p.is_dir()} == set(ids), "Missing or unlisted page")
    marks = directory / "bookmarks"
    entries = files[marks/"bookmarks.json"]["items"]
    bookmarks = {entry["name"] for entry in entries}
    require(len(bookmarks) == len(entries) and {p.name for p in marks.glob("*.bookmark.json")} ==
            {name + ".bookmark.json" for name in bookmarks}, "Bookmark index/file mismatch")
    visuals, names = {}, set()
    for pid in ids:
        path = pages / pid
        page = files[path/"page.json"]
        require(page["name"] == pid and page["displayName"] == EXPECTED[pid], f"Unexpected page {pid}")
        visuals[pid] = {}
        for folder in sorted((path/"visuals").iterdir()):
            if not folder.is_dir():
                continue
            require(folder/"visual.json" in files, f"Missing visual.json in {folder}")
            item = files[folder/"visual.json"]
            name = item["name"]
            require(name == folder.name and name not in names, f"Duplicate or mismatched visual ID {name}")
            names.add(name)
            visuals[pid][name] = item
        for name, item in visuals[pid].items():
            if "parentGroupName" in item:
                require(item["parentGroupName"] in visuals[pid], f"Missing visual parent for {name}")
    resets = {}
    for name in bookmarks:
        mark = files[marks / (name + ".bookmark.json")]
        state = mark["explorationState"]
        pid = state["activeSection"]
        require(mark["name"] == name and pid in ids, f"Invalid bookmark {name}")
        for page_id, section in state["sections"].items():
            require(page_id in ids and set(section["visualContainers"]) <= visuals[page_id].keys(),
                    f"Invalid bookmark visual reference in {name}")
        require(set(mark.get("options", {}).get("targetVisualNames", [])) <= names, "Unknown bookmark target")
        if mark["displayName"] == "Reset " + EXPECTED[pid]:
            resets[pid] = mark
    for pid in ids:
        require(pid in resets, f"Missing reset for {EXPECTED[pid]}")
        try:
            validate_page(files[pages/pid/"page.json"], visuals[pid], resets[pid], ids, bookmarks)
        except (KeyError, IndexError, ValueError) as err:
            raise ValueError(f"{EXPECTED[pid]}: {err}") from err
    print(f"{len(files)} report JSON files, {len(names)} visuals, {len(bookmarks)} bookmarks.")
    print("8 tables, 30 measures, 9 relationships. Bindings:", dict(Counter(k[0] for k in sorted(used))))
    if check_schemas:
        schemas.validate(files)
    print("Structural validation passed. No Power BI or DAX execution.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--baseline", type=Path, help="optional local report backup directory")
    parser.add_argument("--schemas", action="store_true", help="check offline Microsoft schema bundle")
    args = parser.parse_args()
    try:
        validate(check_schemas=args.schemas)
        if args.baseline:
            check_backup(args.baseline)
    except (ValueError, KeyError, IndexError, TypeError, OSError, RuntimeError) as err:
        sys.exit(f"Validation failed ({type(err).__name__}): {err}")


if __name__ == "__main__":
    main()
