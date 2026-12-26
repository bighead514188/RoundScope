import argparse
import os
from pathlib import Path

import duckdb

from .build import PACKAGE, build


def main():
    parser = argparse.ArgumentParser(description="Build a local VALORANT time-slice database.")
    parser.add_argument("ids", nargs="*", default=["2748746", "2748750", "2748754", "2972931"])
    parser.add_argument("--data-dir", type=Path, default=os.getenv("STL_DATA_DIR")
                        or PACKAGE.parents[1] / "stl-hackathon-2026-grid-starter")
    parser.add_argument("--output", type=Path, default=PACKAGE.parent / "build/scouting.duckdb")
    parser.add_argument("--step-ms", type=int, default=1000)
    parser.add_argument("--max-age-ms", type=int, default=2000)
    args = parser.parse_args()
    try:
        report, excluded = build(args.data_dir, args.ids, args.output, args.step_ms, args.max_age_ms)
    except (ValueError, OSError, EOFError, duckdb.Error) as exc:
        parser.exit(1, f"{exc}\n")
    print("series={} maps={} rounds={} player_slices={} casts={} located={}".format(*report))
    for sid, session, reason in excluded:
        print(f"Excluded {sid}/{session}: {reason}")
    print(args.output)
    if not report[2]:
        parser.exit(1, "No valid rounds. Inspect the sessions table.\n")


if __name__ == "__main__":
    main()
