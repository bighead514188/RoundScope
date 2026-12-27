"""Reproduce RS-001 display coverage and masked-update errors on a read-only snapshot."""

import argparse
from collections import Counter, defaultdict
from contextlib import closing
import json
from math import hypot
from pathlib import Path
from statistics import median, quantiles
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from scout.replay_positions import add_estimates
from scout.service import Scout, key, records
from scout.spatial import MAPS


def masked_errors(db, row, events, max_age_ms):
    """Use adjacent state updates only. The held-out location never reaches add_estimates."""
    by_player = defaultdict(list)
    for update in records(db, """
            SELECT player_id, available_ms, position_ms, x_cm, y_cm, alive
            FROM player_updates WHERE (series_id, session_no, game_id, round_no)=(?,?,?,?)
            ORDER BY available_ms
            """, key(row)):
        by_player[update["player_id"]].append(update)
    name = row["map_name"]
    a, b, c, d = MAPS[name]["transform"]
    for pid, history in by_player.items():
        for left, target, right in zip(history, history[1:], history[2:]):
            t = target["position_ms"]
            if (not target["alive"] or t is None or target["available_ms"] != t
                    or left["position_ms"] is None or t - left["position_ms"] <= max_age_ms):
                continue
            point = dict(player_id=pid, alive=True, position_status="stale",
                         position_age_ms=t-left["position_ms"], xy=None)
            add_estimates(name, {t: [point]}, events, (left, right))
            if point.get("estimate_xy"):
                u, v = point["estimate_xy"]
                yield hypot((v-d)/b - target["x_cm"], (u-c)/a - target["y_cm"]) / 100


def check(scout):
    rows = [r for r in scout.by_team.get("79", [])
            if r["map_name"] == "lotus" and r["side"] == "defender"]
    if not rows:
        raise ValueError("No Cloud9 defense rounds on Lotus in this snapshot")
    totals = Counter(rounds=len(rows), frames=0, alive=0, valid=0, estimated=0,
                     blank_before=0, blank_after=0)
    example = []
    errors = []
    for row in rows:
        replay = scout.replay(row["rid"])
        for frame in replay["frames"]:
            t = frame["t"]
            valid = estimated = 0
            totals["frames"] += 1
            for p in frame["players"]:
                totals["alive"] += bool(p["alive"])
                valid += p["xy"] is not None
                if p.get("estimate_xy") is None:
                    continue
                if (not p["alive"] or p["position_status"] != "stale" or p["xy"] is not None
                        or not p["estimate_from_ms"] < t < p["estimate_to_ms"]):
                    raise ValueError(f"Invalid estimate at {row['rid']} / {t} / {p['player_id']}")
                estimated += 1
            totals["valid"] += valid
            totals["estimated"] += estimated
            totals["blank_before"] += valid == 0
            totals["blank_after"] += valid + estimated == 0
            if row["series_id"] == "2843069" and row["round_no"] == 23 and 8000 <= t <= 15000:
                example.append(dict(ms=t, valid=valid, estimated=estimated))
        errors.extend(masked_errors(scout.db, row, replay["events"], scout.settings["max_age_ms"]))
    return dict(settings=scout.settings, coverage=totals, series_2843069_round_23=example,
                masked=dict(accepted=len(errors), within_3m=sum(e <= 3 for e in errors),
                            median_m=round(median(errors), 2) if errors else None,
                            p90_m=round(quantiles(errors, n=10)[-1], 2) if len(errors) >= 2 else None))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--db", type=Path, default=ROOT / "build" / "arena.duckdb")
    args = parser.parse_args()
    with closing(Scout(args.db)) as scout:
        print(json.dumps(check(scout), indent=2))
