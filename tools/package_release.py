"""Create local handoff archives from allowlisted inputs. Never copy a GRID file."""
from hashlib import sha256
from importlib.metadata import distribution
import json
from pathlib import Path
import sys
from zipfile import ZIP_DEFLATED, ZipFile

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "build"
PREFIX = "RoundScope-2.0-"
WINDOWS = OUT / (PREFIX + "Windows.zip")
SOURCE = OUT / (PREFIX + "Source.zip")
DENY = (".duckdb", ".zst", ".parquet", ".csv", ".jsonl", ".env", ".download", ".pyc")


def put(archive, name, data):
    if name.startswith("/") or ".." in name.split("/") or any(e in name.lower() for e in DENY):
        raise ValueError(name)
    if name.endswith(".cmd"):
        data = data.replace(b"\r\n", b"\n").replace(b"\n", b"\r\n")
    archive.writestr("RoundScope/" + name, data)


def source():
    files = ["README.md", "Dockerfile", "compose.yaml", ".dockerignore", ".gitignore", "desktop.py",
             "requirements.txt", "requirements-notebook.txt", "requirements-server.txt", "requirements-dev.txt",
             "start.cmd", ".run/RoundScope.run.xml", "scout/maps.json", "tools/SetupCoach.ps1", "docs/launcher.png"]
    for directory, suffixes in {
        "scout": {".py"}, "tests": {".py", ".mjs"}, "tools": {".py", ".cmd"}, "valprep": {".py", ".sql"},
        "docs": {".md", ".txt"}, "web": {".html", ".js", ".css", ".woff2", ".png", ".svg"},
    }.items():
        files.extend(sorted(p.relative_to(ROOT).as_posix() for p in (ROOT / directory).rglob("*")
                            if p.is_file() and p.suffix in suffixes))
    with ZipFile(SOURCE, "w", ZIP_DEFLATED) as archive:
        for name in files:
            put(archive, name, (ROOT / name).read_bytes())
        for path in (ROOT / "notebooks").glob("*.ipynb"):
            book = json.loads(path.read_bytes())
            for cell in book["cells"]:
                if cell["cell_type"] == "code":
                    cell.update(outputs=[], execution_count=None)
            book["metadata"].pop("widgets", None)
            put(archive, "notebooks/" + path.name, json.dumps(book, ensure_ascii=False, indent=1).encode())


def windows():
    with ZipFile(WINDOWS, "w", ZIP_DEFLATED) as archive:
        put(archive, "RoundScope.exe", (OUT / "RoundScope.exe").read_bytes())
        put(archive, "Prepare.cmd", (ROOT / "tools/Prepare.cmd").read_bytes())
        for name in ("tools/SetupCoach.ps1", "docs/ai-coach.md"):
            put(archive, name, (ROOT / name).read_bytes())
        put(archive, "START-HERE.md", (ROOT / "docs/JUDGING.md").read_bytes())
        put(archive, "licenses/Python.txt", (Path(sys.base_prefix)/"LICENSE.txt").read_bytes())
        for path in (ROOT / "docs").glob("*-OFL.txt"):
            put(archive, "licenses/" + path.name, path.read_bytes())
        for name in ("duckdb", "waitress", "orjson", "tzdata", "pyinstaller"):
            dep = distribution(name)
            for file in dep.files or []:
                if ".dist-info/" in str(file) and file.name.upper().startswith(("LICENSE", "COPYING", "NOTICE")):
                    put(archive, "licenses/" + name + "-" + file.name, Path(dep.locate_file(file)).read_bytes())


if __name__ == "__main__":
    OUT.mkdir(exist_ok=True)
    source()
    windows()
    for path in (WINDOWS, SOURCE):
        with ZipFile(path) as z:
            if z.testzip() is not None:
                raise RuntimeError("Archive integrity check failed")
            print(path.name, len(z.namelist()), "files", path.stat().st_size, "bytes")
    (OUT / "SHA256SUMS.txt").write_text("".join(f"{sha256(p.read_bytes()).hexdigest()}  {p.name}\n"
                                               for p in [SOURCE, WINDOWS, OUT / "RoundScope.exe"]), encoding="ascii")
