"""Double click to use a sibling arena.duckdb. The executable never bundles match telemetry."""
import os
import sys
from pathlib import Path

from scout.server import main


def prepare():
    """Rehydrate the competition snapshot on first use. No data travels with the executable."""
    from tools.fetch_arena import select_series
    from valprep.build import build

    folder = Path(sys.executable).resolve().parent if getattr(sys, "frozen", False) else Path(__file__).resolve().parent / "build"
    db = folder / "arena.duckdb"
    if db.exists():
        print("Reusing the existing arena.duckdb", flush=True)
        return
    cache = Path(os.getenv("LOCALAPPDATA", Path.home())) / "RoundScope" / "stl-hackathon-2026-grid-starter"
    root = Path(os.getenv("STL_DATA_DIR") or cache).resolve()
    print("Preparing the local competition snapshot from the Cloud9 starter repository.", flush=True)
    print(f"Source cache: {root}", flush=True)
    ids = select_series(root, True)
    print("Checking round boundaries, reconciling scores and building time slices ...", flush=True)
    stats, excluded = build(root, ids, db)
    print(f"Built {stats[2]} rounds. Excluded {len(excluded)} feeds.", flush=True)


if __name__ == "__main__":
    try:
        if "--prepare" in sys.argv:
            sys.argv.remove("--prepare")
            prepare()
        main(desktop=True)
    except KeyboardInterrupt:
        pass
    except (Exception, SystemExit) as error:
        if isinstance(error, SystemExit) and not error.code:
            raise
        print("Check arena.duckdb, port 8765 and the data path. On first use run Prepare.cmd.")
        print(error)
        if len(sys.argv) == 1 and sys.stdin and sys.stdin.isatty():
            input("按回车键退出…")
        sys.exit(1)
