"""Fetch selected VALORANT series from the Cloud9 GRID starter repository."""

import argparse
import csv
import os
import time
from compression import zstd
from http.client import HTTPException
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.request import urlopen

PROJECT = Path(__file__).resolve().parents[1]
BASE = "https://raw.githubusercontent.com/cloud9esports/stl-hackathon-2026-grid-starter/main/"
DEFAULT_IDS = ["2748746", "2748750", "2748754", "2972931"]
INDEX = "val/series.csv"


def valid(path, name):
    if not path.is_file():
        return False
    try:
        if name.endswith(".zst"):
            with zstd.open(path) as stream:
                if not stream.read(1):
                    return False
                while stream.read(1024 * 1024):
                    pass
                return True
        if name.endswith(".csv"):
            with path.open(encoding="utf-8-sig", newline="") as stream:
                rows = csv.reader(stream, strict=True)
                header = next(rows, [])
                keys = {"file", "ability_supplement"} if name == INDEX else {"game_id", "title"}
                return (keys | {"series_id"} <= set(header)
                        and all(len(row) == len(header) for row in rows)
                        and rows.line_num > 1)
        return "Data License" in path.read_text(encoding="utf-8")
    except (EOFError, zstd.ZstdError, UnicodeError, csv.Error):
        return False


def fetch(root, name, *, cancel=None):
    def check_cancelled():
        if cancel is not None and cancel.is_set():
            raise InterruptedError("Download cancelled")

    check_cancelled()
    path = (root / name).resolve()
    if path.is_relative_to(PROJECT) or not path.is_relative_to(root):
        raise ValueError(f"Unsafe data path: {path}")
    if valid(path, name):
        print("keep", name)
        return path
    path.parent.mkdir(parents=True, exist_ok=True)
    for attempt in range(3):
        try:
            with TemporaryDirectory(dir=path.parent) as folder:
                staged = Path(folder) / path.name
                with urlopen(BASE + name, timeout=15 if cancel is not None else 120) as response, staged.open("wb") as tmp:
                    while chunk := response.read1(256 * 1024):
                        check_cancelled()
                        tmp.write(chunk)
                    size = response.headers.get("Content-Length")
                    if size and tmp.tell() != int(size):
                        raise OSError("Incomplete download")
                if not valid(staged, name):
                    raise OSError("Invalid file")
                staged.replace(path)
            print("saved", name)
            return path
        except InterruptedError:
            raise
        except (OSError, HTTPException) as exc:
            check_cancelled()
            if attempt == 2:
                raise OSError(f"{name}: {exc}") from exc
            time.sleep(2 ** attempt)


def download(root, ids):
    root = root.resolve()
    if root.is_relative_to(PROJECT):
        raise ValueError("Choose a data directory outside the project")
    if any(not sid.isascii() or not sid.isdecimal() for sid in ids):
        raise ValueError("Series IDs must be numeric")
    with fetch(root, INDEX).open(encoding="utf-8-sig", newline="") as stream:
        index = {row["series_id"]: row["ability_supplement"] for row in csv.DictReader(stream)}
    missing = set(ids) - index.keys()
    if missing:
        raise ValueError("Unknown series: " + ", ".join(sorted(missing)))
    fetch(root, "meta/games.csv")
    fetch(root, "LICENSE.md")
    for sid in dict.fromkeys(ids):
        fetch(root, f"val/events_{sid}_grid.jsonl.zst")
        if index[sid].strip():
            fetch(root, f"val-ability-supplements/{sid}.jsonl.zst")
        else:
            print("no supplement listed", sid)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("ids", nargs="*", default=DEFAULT_IDS)
    parser.add_argument("--data-dir", type=Path, default=os.getenv("STL_DATA_DIR")
                        or PROJECT.parent / "stl-hackathon-2026-grid-starter")
    args = parser.parse_args()
    try:
        download(args.data_dir, args.ids)
    except (ValueError, OSError) as error:
        parser.exit(1, f"{error}\n")
