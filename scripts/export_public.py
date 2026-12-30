"""Create a fresh source-only copy for release. Never edit the working model."""
import argparse
from pathlib import Path
import re

from repository import ROOT, EXAMPLE, PARAMETER, WAREHOUSE, audit, check

REPORT = "project/GleaminaryForecast.Report"
MODEL = "project/GleaminaryForecast.SemanticModel"
# Only export known source types and locations. Review new assets and query tabs explicitly.
SOURCES = (
    ".github/workflows/ci.yml", ".gitignore", ".gitattributes", "LICENSE", "README.md", "AGENTS.md",
    "docs/*.md", "scripts/*.py", "scripts/verify.dax", "tests/test_*.py",
    "vendor/microsoft/*.json", "vendor/microsoft/LICENSE", "vendor/microsoft/README.md",
    "vendor/microsoft/SHA256SUMS", "themes/Gleaminary.json", "assets/Gleaminary-Canvas.png",
    "references/Gleaminary-Overview.png", "project/.gitignore", "project/GleaminaryForecast.pbip",
    f"{REPORT}/.platform", f"{REPORT}/definition.pbir", f"{REPORT}/definition/**/*.json",
    f"{REPORT}/StaticResources/**/*.json", f"{REPORT}/StaticResources/**/*.png",
    f"{MODEL}/.platform", f"{MODEL}/definition.pbism", f"{MODEL}/definition/**/*.tmdl",
    f"{MODEL}/diagramLayout.json", f"{MODEL}/.pbi/editorSettings.json", f"{MODEL}/DAXQueries/Query 1.dax",
)


def public_files(root):
    paths = set()
    for pattern in SOURCES:
        matches = {p.relative_to(root).as_posix() for p in root.glob(pattern) if p.is_file()}
        if not matches:
            raise ValueError(f"Missing public source: {pattern}")
        paths.update(matches)
    check(paths)
    files = {}
    for name in sorted(paths):
        path = root / name
        if path.is_symlink() or path.resolve() != path:
            raise ValueError(f"Unexpected file link: {name}")
        data = path.read_bytes()
        if name == PARAMETER:
            # Replace exactly one declaration, preserving metadata, encoding and line endings.
            text, count = WAREHOUSE.subn(lambda _: f'expression WarehousePath = "{EXAMPLE}"',
                                          data.decode("utf-8"))
            if count != 1:
                raise ValueError("Expected exactly one WarehousePath declaration")
            data = text.encode("utf-8")
        audit(name, data)
        files[name] = data
    return files


def export(root, destination):
    files = public_files(root)
    destination.mkdir(parents=True, exist_ok=False)
    for name, data in files.items():
        target = destination / name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)
    return list(files)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("name", nargs="?", default="gleaminary-powerbi", help="new folder under publication/")
    args = parser.parse_args()
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_-]*", args.name):
        parser.error("Use a folder name containing letters, digits, underscores and hyphens.")
    directory = ROOT / "publication" / args.name
    inventory = directory.with_suffix(".txt")
    if directory.exists() or inventory.exists() or directory.resolve() != directory:
        parser.error("Choose a new export name. Existing exports and inventory files are never replaced.")
    try:
        names = export(ROOT, directory)
        inventory.write_text("\n".join(names) + "\n", encoding="utf-8", newline="\n")
    except (ValueError, OSError) as error:
        parser.error(str(error))
    print(f"Exported {len(names)} files to {directory}\nInventory: {inventory}")
