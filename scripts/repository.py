"""Check tracked filenames, or a clean export before its first Git initialization."""
from fnmatch import fnmatchcase
from pathlib import Path, PurePosixPath
import re
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
PARAMETER = "project/GleaminaryForecast.SemanticModel/definition/expressions.tmdl"
EXAMPLE = r"C:\Data\Gleaminary\powerbi"
WAREHOUSE = re.compile(r'(?m)^expression WarehousePath = "(?:[^"\r\n]|"")*"(?= meta \[)')
SENSITIVE = re.compile(
    r"(?i)\b[a-z]:[\\/](?!/)|/(?:users|home)/[^/\s]+/|\\\\[\w.-]+\\"
    r"|[\w.+-]+@[\w.-]+\.[a-z]{2,}"
    r"|(?:password|client_secret|api[_-]?key|access_token|accountkey|connectionstring|"
    r"username|token|[?&]sig)[\"']?\s*[:=]\s*[\"']?[a-z0-9_./+-]{4,}"
    r"|-----BEGIN [A-Z ]*PRIVATE KEY-----|(?:gh[pousr]_|github_pat_|sk-)[\w-]{20,}"
)
PRIVATE_DIRS = set("backups raw warehouse .venv venv env __pycache__ .aws .ssh .azure credentials "
                   "secrets .vscode .idea .vs .pytest_cache temp tmp".split())
PRIVATE_FILES = (".env*", "*.pbix", "*.pbit", "*.abf", "*.parquet", "*.csv", "*.tsv", "*.sqlite*",
                 "*.xlsx", "*.duckdb", "*.db", "*.zip", "*.7z", "*.log", "*.tmp", "*.bak", "*.pyc",
                 "localsettings.json", "unappliedchanges.json", "*.pem", "*.key", "*.pfx", "*.p12",
                 "credentials*.json", "secrets*.json", "service-account*.json", ".netrc", ".npmrc", ".pypirc")


def forbidden(name):
    path = PurePosixPath(name.replace("\\", "/").lower())
    if ".pbi" in path.parts:
        return not path.match("*.semanticmodel/.pbi/editorsettings.json")
    if path.match("*.semanticmodel/daxqueries/query [234].dax"):
        return True
    return bool(PRIVATE_DIRS.intersection(path.parts[:-1]) or
                (path.name != ".env.example" and any(fnmatchcase(path.name, rule) for rule in PRIVATE_FILES)))


def git_paths(*args):
    data = subprocess.check_output(["git", "ls-files", "-z", *args], cwd=ROOT)
    return set(data.decode("utf-8").split("\0")) - {""}


def check(paths, ignored=()):
    blocked = sorted(set(ignored) | {name for name in paths if forbidden(name)})
    if blocked:
        raise ValueError("Remove local artifacts from the public file set:\n" + "\n".join(blocked))
    print(f"Checked {len(paths)} filenames for local artifacts.")


def audit(name, data):
    """Reject common disclosure patterns without printing the matched value."""
    if name.endswith(".png"):
        return
    text = data.decode("utf-8-sig")
    if name == PARAMETER and WAREHOUSE.findall(text) != [f'expression WarehousePath = "{EXAMPLE}"']:
        raise ValueError("Public WarehousePath must use the documented example. Run export_public.py.")
    for number, line in enumerate(text.splitlines(), 1):
        if SENSITIVE.search(line.replace(EXAMPLE, "")):
            raise ValueError(f"{name}:{number}: review possible local path or sensitive value")


if __name__ == "__main__":
    try:
        if (ROOT / ".git").exists():
            paths = git_paths("--cached")
            check(paths, git_paths("--cached", "--ignored", "--exclude-standard"))
        else:
            # Without an index, check a clean export. Only inspect names.
            paths = {p.relative_to(ROOT).as_posix() for p in ROOT.rglob("*")
                     if "__pycache__" not in p.parts and p.is_file()}
            check(paths)
        for name in sorted(paths):
            path = ROOT / name
            if path.is_symlink() or not path.resolve().is_relative_to(ROOT):
                raise ValueError(f"Unexpected file link: {name}")
            audit(name, path.read_bytes())
        print("Public configuration and text scan passed.")
    except (ValueError, subprocess.CalledProcessError) as err:
        sys.exit(str(err))
