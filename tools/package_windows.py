"""Build an offline, data-free launcher on Windows, using Python 3.14."""
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "build"


def build(name="RoundScope"):
    if sys.platform != "win32":
        raise SystemExit("Run this script on Windows")
    OUT.mkdir(exist_ok=True)
    args = [sys.executable, "-m", "PyInstaller", "--onefile", "--windowed", "--noconfirm", "--name", name,
            "--specpath", str(OUT / "spec"), "--distpath", str(OUT), "--workpath", str(OUT / "pywork"),
            "--paths", str(ROOT), "--copy-metadata", "duckdb", "--hidden-import", "_duckdb",
            "--copy-metadata", "waitress", "--collect-data", "tzdata", "--log-level", "WARN"]
    for package in ("matplotlib", "pandas", "numpy", "IPython", "PIL", "playwright"):
        args += ["--exclude-module", package]
    for f in (ROOT / "web").rglob("*"):
        if f.is_file() and f.suffix in {".woff2", ".js", ".css", ".html", ".svg", ".png"}:
            args += ["--add-data", f"{f}:{f.parent.relative_to(ROOT)}"]
    args.extend(["--add-data", f"{ROOT / 'scout/maps.json'}:scout"])
    for sql in (ROOT / "valprep").glob("*.sql"):
        args += ["--add-data", f"{sql}:valprep"]
    for license_file in (ROOT / "docs").glob("*-OFL.txt"):
        args += ["--add-data", f"{license_file}:docs"]
    subprocess.run([*args, str(ROOT / "desktop.py")], check=True, cwd=ROOT)
    print(OUT / f"{name}.exe")


if __name__ == "__main__":
    build()
