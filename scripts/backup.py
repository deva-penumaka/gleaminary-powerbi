"""Create a recoverable, report-only snapshot. Never open an ABF or PBIX."""
import hashlib
import json
import shutil
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PROJECT = ROOT / "project"
REPORT = PROJECT / "GleaminaryForecast.Report"
MODEL = PROJECT / "GleaminaryForecast.SemanticModel"
DEFINITION = REPORT / "definition"
PAGES = DEFINITION / "pages"


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def protected():
    files = [*MODEL.glob("definition/**/*.tmdl"), *MODEL.glob("DAXQueries/*.dax"),
             MODEL / "definition.pbism", MODEL / "diagramLayout.json", MODEL / ".platform",
             PROJECT / "GleaminaryForecast.pbip", REPORT / "definition.pbir"]
    metadata = {}
    for path in [*ROOT.glob("*.pbix"), *PROJECT.glob("*/.pbi/cache.abf")]:
        info = path.stat()
        metadata[path.relative_to(ROOT).as_posix()] = [info.st_size, info.st_mtime_ns]
    return {"sha256": {p.relative_to(ROOT).as_posix(): digest(p) for p in sorted(files)},
            "size_and_mtime_ns_only": metadata}


def backup():
    dest = ROOT / "backups" / datetime.now().strftime("report-%Y%m%d-%H%M%S-%f")
    dest.mkdir(parents=True)
    snapshot = protected()
    copies = {}
    for path in [REPORT / "definition.pbir", REPORT / ".platform",
                 *DEFINITION.rglob("*.json"), *(REPORT / "StaticResources").rglob("*")]:
        if path.is_file():
            relative = path.relative_to(REPORT)
            target = dest / REPORT.name / relative
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(path, target)
            copies[relative.as_posix()] = digest(path)
            if digest(target) != digest(path):
                raise IOError(target)
    snapshot["report_files"] = copies
    (dest / "manifest.json").write_text(json.dumps(snapshot, indent=2), encoding="utf-8")
    print(f"Verified {len(copies)} backup files at {dest}")
    return dest


if __name__ == "__main__":
    backup()
