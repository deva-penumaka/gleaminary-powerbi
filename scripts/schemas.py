"""Offline draft-07 checks for the keywords in Microsoft's PBIR schemas."""
import json
import re
from collections import Counter
from urllib.parse import urljoin, unquote
from backup import ROOT, DEFINITION, digest

CACHE = ROOT / "vendor/microsoft"
PREFIX = "https://developer.microsoft.com/json-schemas/fabric/item/report/definition/"
THEME = "reportThemeSchema-2.161.json"
COMPAT = {"page/2.2.0": "page/2.1.0", "visualContainer/2.16.0": "visualContainer/2.13.0",
          "bookmark/2.3.0": "bookmark/2.1.0", "report/3.5.0": "report/3.3.0"}


def verify_bundle():
    expected = {name: checksum for checksum, name in
                (line.split() for line in (CACHE / "SHA256SUMS").read_text(encoding="ascii").splitlines())}
    actual = {p.name: digest(p) for p in CACHE.glob("*.json")}
    if actual != expected:
        changed = sorted(k for k in actual.keys() | expected.keys() if actual.get(k) != expected.get(k))
        raise ValueError(f"Microsoft schema bundle checksum mismatch: {changed}")


class Invalid(ValueError):
    pass


TYPES = {"object": (dict,), "array": (list,), "string": (str,), "number": (float, int),
         "integer": (int,), "boolean": (bool,), "null": (type(None),)}
KEYS = set("""$ref $id $schema definitions title description default type const enum required properties
              additionalProperties patternProperties pattern maxLength minLength items oneOf anyOf""".split())


def check(value, schema, docs, base, path="$"):
    if schema is True:
        return
    if schema is False:
        raise Invalid(path + " disallowed")
    if unknown := schema.keys() - KEYS:
        raise RuntimeError(f"Unhandled schema keywords {unknown}")
    if "$ref" in schema:
        uri, _, pointer = urljoin(base, schema["$ref"]).partition("#")
        definition = docs[uri]
        for token in unquote(pointer).split("/")[1:]:
            definition = definition[token.replace("~1", "/").replace("~0", "~")]
        return check(value, definition, docs, uri, path)
    if "type" in schema and type(value) not in TYPES[schema["type"]]:
        raise Invalid(path + " expected " + schema["type"])
    if "const" in schema and value != schema["const"] or "enum" in schema and value not in schema["enum"]:
        raise Invalid(f"{path} unexpected value {value!r}")
    if isinstance(value, str):
        if not schema.get("minLength", 0) <= len(value) <= schema.get("maxLength", len(value)):
            raise Invalid(path + " length")
        if "pattern" in schema and not re.search(schema["pattern"], value):
            raise Invalid(path + " pattern")
    if isinstance(value, list) and "items" in schema:
        for i, val in enumerate(value):
            check(val, schema["items"], docs, base, f"{path}[{i}]")
    if isinstance(value, dict):
        if missing := set(schema.get("required", [])) - value.keys():
            raise Invalid(f"{path} missing {missing}")
        for name, val in value.items():
            rules = [r for pat, r in schema.get("patternProperties", {}).items() if re.search(pat, name)]
            if name in schema.get("properties", {}):
                rules.append(schema["properties"][name])
            for rule in rules or [schema.get("additionalProperties", True)]:
                check(val, rule, docs, base, path + "." + name)
    for key in ("oneOf", "anyOf"):
        if key in schema:
            matches = 0
            for branch in schema[key]:
                try:
                    check(value, branch, docs, base, path)
                    matches += 1
                    if key == "anyOf":
                        break
                except Invalid:
                    pass
            if matches != 1:
                raise Invalid(f"{path} {key} matched {matches}")


def style_check(visual, theme):
    # The theme catalog identifies native property names, not PBIR runtime semantics.
    style = theme["visual-" + visual["visualType"]]["allOf"][1]["properties"]
    for group, settings in visual.get("objects", {}).items():
        catalog = style[group]["items"]["properties"]
        for setting in settings:
            for name, val in setting["properties"].items():
                if (group, name) == ("general", "filter"):
                    continue  # Runtime slicer selection, not a theme property.
                if name not in catalog:
                    raise Invalid(f"{visual['visualType']}.{group}.{name} unknown")
                spec = catalog[name]
                if "$ref" in spec:
                    spec = theme[spec["$ref"].split("/")[-1]]
                literal = val.get("expr", {}).get("Literal", {}).get("Value") if isinstance(val, dict) else None
                if literal and "oneOf" in spec and all("const" in option for option in spec["oneOf"]):
                    if literal.strip("'").removesuffix("D") not in {str(o["const"]) for o in spec["oneOf"]}:
                        raise Invalid(f"{group}.{name} = {literal}")


def validate(files):
    verify_bundle()
    docs, results = {}, Counter()
    for path in CACHE.glob("*-schema*.json"):
        doc = json.loads(path.read_bytes())
        docs[doc["$id"].replace("schema.embedded", "schema-embedded")] = doc
    theme = json.loads((CACHE / THEME).read_bytes())["definitions"]
    for path, obj in files.items():
        url = obj["$schema"]
        if not url.startswith(PREFIX) or not url.endswith("/schema.json"):
            raise Invalid(f"{path}: unexpected schema URI {url}")
        label = url.removeprefix(PREFIX).rsplit("/", 1)[0]
        if url not in docs and label in COMPAT:
            # Compare an in-memory copy only. Never downgrade the project.
            url = PREFIX + COMPAT[label] + "/schema.json"
            obj = dict(obj, **{"$schema": url})
            label = "compatibility only: " + label + " against " + COMPAT[label]
        else:
            label = "exact: " + label
        if url not in docs:
            raise FileNotFoundError("Missing pinned schema " + url)
        try:
            check(obj, docs[url], docs, url)
            results[label] += 1
        except Invalid as err:
            if (path.name != "report.json" or "compatibility" not in label or
                    str(err) != "$.linguisticSchemaSyncVersion disallowed"):
                raise Invalid(f"{path} {err}") from err
            print("Report compatibility exception:", err)
            # The preceding release has no equivalent for this existing metadata field.
            check({k: v for k, v in obj.items() if k != "linguisticSchemaSyncVersion"}, docs[url], docs, url)
            results[label + " (excluding linguisticSchemaSyncVersion)"] += 1
        if "visual" in obj:
            style_check(obj["visual"], theme)
    for label, count in sorted(results.items()):
        print(f"  {count:2} OK  {label}")
    print("Native object/property catalog checked against Desktop 2.161 theme schema.")


if __name__ == "__main__":
    validate({p: json.loads(p.read_bytes()) for p in DEFINITION.rglob("*.json")})
