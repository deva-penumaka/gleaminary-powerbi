"""Read the declaration forms used in this TMDL model without opening data sources."""
from collections import Counter
import re

FACTS = {"FactSales", "FactForecast"}
SHARED = {"DimDate", "DimStore", "DimProduct", "DimAvailability"}
TABLES = FACTS | SHARED | {"DimModel", "_Measures"}
EDGES = {(fact, dim) for fact in FACTS for dim in SHARED} | {("FactForecast", "DimModel")}


def require(test, message):
    if not test:
        raise ValueError(message)


def read(path):
    return path.read_text(encoding="utf-8-sig")


def catalog(model):
    directory = model / "definition"
    model_text = read(directory / "model.tmdl")
    require(read(directory / "database.tmdl").strip(), "Empty database definition")
    require("expression WarehousePath" in read(directory / "expressions.tmdl"), "Missing WarehousePath")
    refs = re.findall(r"(?m)^ref table (\S+)", model_text)
    require(Counter(refs) == Counter(TABLES), "Unexpected model table references")
    fields, tables, measures = set(), set(), {}
    for path in (directory / "tables").glob("*.tmdl"):
        source = read(path)
        table = hierarchy = None
        for match in re.finditer(r"(?m)^[ \t]*(table|column|measure|hierarchy|level) ('[^']+'|[^\s]+)", source):
            kind, name = match.groups()
            name = name.strip("'")
            if kind == "table":
                require(name not in tables and name == path.stem, f"Duplicate or misnamed table {path}")
                table = name
                tables.add(name)
                continue
            if kind == "hierarchy":
                hierarchy = name
                continue
            if kind == "level":
                key = ("HierarchyLevel", table, hierarchy, name)
            else:
                key = (kind.title(), table, name)
            require(key not in fields, f"Duplicate definition {key}")
            fields.add(key)
            if kind == "measure":
                require(table == "_Measures", f"Unexpected measure table for {name}")
                measures[name] = source[match.end():].split("\n\t\tformatString:", 1)[0].split(
                    "\n\t\tdisplayFolder:", 1)[0].split("\n\tmeasure ", 1)[0]
        if table in TABLES - {"_Measures"}:
            require("WarehousePath" in source and f"\\{table}.parquet" in source,
                    f"Missing warehouse partition for {table}")
    require(tables == TABLES, f"Missing or extra tables: {sorted(tables ^ TABLES)}")
    require(len(measures) == 30, f"Expected 30 measures, found {len(measures)}")
    for name, expression in measures.items():
        # This model uses qualified columns and unqualified measure references.
        code = re.sub(r'"(?:[^"]|"")*"|//[^\n]*|/\*.*?\*/', "", expression, flags=re.S)
        for owner, member in re.findall(r"(\w+)?\[([^\]]+)\]", code):
            key = ("Column", owner, member) if owner else ("Measure", "_Measures", member)
            require(key in fields, f"Unknown DAX reference {key} in {name}")
    for name in ("Evaluation Actual Sales", "Forecast Sales", "Total Absolute Error",
                 "Total Signed Error", "Evaluated Observations"):
        require("HASONEVALUE(DimModel[ModelKey])" in re.sub(r"\s+", "", measures.get(name, "")),
                f"Missing single-model check in {name}")
    validate_relationships(read(directory / "relationships.tmdl"), fields)
    return fields


def validate_relationships(source, fields):
    pairs, ids = set(), set()
    for block in re.split(r"(?m)^relationship ", source)[1:]:
        name, *lines = block.splitlines()
        require(name not in ids, f"Duplicate relationship {name}")
        ids.add(name)
        attrs = {}
        for line in lines:
            if ":" in line:
                key, value = line.strip().split(":", 1)
                require(key not in attrs, f"Repeated {key} in {name}")
                attrs[key] = value.strip()
        fact, _, fk = attrs.get("fromColumn", "").partition(".")
        dim, _, pk = attrs.get("toColumn", "").partition(".")
        pair = fact, dim
        require(pair in EDGES and pair not in pairs and fk == pk == dim[3:] + "Key",
                f"Unexpected relationship {fact}.{fk} -> {dim}.{pk}")
        require(("Column", fact, fk) in fields and ("Column", dim, pk) in fields,
                f"Missing relationship column in {name}")
        for prop, expected in {"isActive": "true", "fromCardinality": "many", "toCardinality": "one",
                               "crossFilteringBehavior": "oneDirection"}.items():
            require(attrs.get(prop, expected).lower() == expected.lower(), f"Invalid {prop} in {name}")
        pairs.add(pair)
    require(pairs == EDGES, f"Missing relationships: {sorted(EDGES - pairs)}")
