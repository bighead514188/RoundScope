"""Fetch the competition sample: Cloud9 VCT Americas and Cloud9 GC NA series."""

from concurrent.futures import ThreadPoolExecutor
import argparse
import os
from pathlib import Path
import csv
import subprocess
import sys

if __package__:
    from .fetch_sample import PROJECT, fetch, INDEX
else:
    from fetch_sample import PROJECT, fetch, INDEX


def select_series(root, circuit):
    root = root.resolve()
    with fetch(root, INDEX).open(encoding="utf-8-sig") as f:
        series = [row["series_id"] for row in csv.DictReader(f)
                  if any(name in {"Cloud9", "Cloud9 GC"} for name in row["teams"].split(" vs "))
                  or (circuit and row["event"].startswith(("VCT Americas - ", "VALORANT Masters - Masters Toronto")))]
    if not series or not all(s.isdecimal() for s in series):
        raise ValueError("Unexpected series index")
    fetch(root, "LICENSE.md")
    fetch(root, "meta/games.csv")

    def pair(sid):
        fetch(root, f"val/events_{sid}_grid.jsonl.zst")
        fetch(root, f"val-ability-supplements/{sid}.jsonl.zst")

    with ThreadPoolExecutor(5) as pool:
        list(pool.map(pair, series))
    print("Ready:", len(series), "series")
    return series


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--circuit", action="store_true", help="Include all 2025 VCT Americas and Toronto Masters series")
    cli.add_argument("--build", type=Path, help="Build selected matches into this local .duckdb on success")
    args = cli.parse_args()
    root = Path(os.getenv("STL_DATA_DIR") or PROJECT.parent / "stl-hackathon-2026-grid-starter").resolve()
    series = select_series(root, args.circuit)
    if args.build:
        subprocess.run([sys.executable, "-m", "valprep", *series, "--data-dir", str(root),
                        "--output", str(args.build.resolve())], check=True, cwd=PROJECT)
