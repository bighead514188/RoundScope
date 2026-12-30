"""Historical proximity to enemy observations, without line of sight or pathfinding."""

from collections import defaultdict
from math import hypot

from .atlas import _casts
from .match_scope import select_match
from .service import SLICE_TIMES, brief
from .sniper import _timeline
from .spatial import MAPS, WINDOWS, markers

LAYERS = ("setup", "utility", "operator")


def _point(xy):
    return (isinstance(xy, (list, tuple)) and len(xy) == 2
            and all(type(v) in (int, float) and 0 <= v <= 1 for v in xy))


def _observations(rows, window, times):
    # Prep casts are context in every window. The device may no longer be present.
    for e in _casts(rows, "prep"):
        if e["q"] == "ok" and e["t"] is not None and e["t"] <= 0 and _point(e["xy"]):
            yield dict(e, kind="setup")

    start, end = WINDOWS[window]
    for row in rows:
        for e in row["casts"]:
            t = e["elapsed_ms"]
            if t is None or not start <= t < end or t > (row["duration_ms"] or 0):
                continue
            if e["quality"] == "ok" and _point(e["xy"]):
                yield dict(kind="utility", rid=row["rid"], phase="live", t=t, xy=e["xy"], zone=e["zone"],
                           player_id=e["player_id"], name=e["player_name"], agent=e["agent"],
                           ability=e["ability"], q=e["quality"])

    known = [r for r in rows if r["operators"] and r.get("op") and r["duration_ms"] is not None]
    holders = {r["rid"]: [p for p in r["players"] if p["start_operator"]] for r in known}
    ticks = [t for t in times if start <= t * 1000 < end]
    for e in _timeline(known, holders, ticks):
        if _point(e["xy"]):
            yield dict(e, kind="operator")


def routes(scout, params):
    if not isinstance(params, dict):
        raise ValueError("Invalid route filters")
    own, rows, side = select_match(scout, params, {"window"})
    window = params.get("window", "opening")
    if window not in ("early", "opening", "middle"):
        raise ValueError("Invalid route window")
    area = params["map"]
    if area not in MAPS:
        raise ValueError("Map has no distance calibration")
    # project() maps world Y to u and X to v. Translation cancels in point differences.
    a, b, _, _ = MAPS[area]["transform"]
    scale = [0.01 / abs(a), 0.01 / abs(b)]
    times = getattr(scout, "settings", {}).get("op_times", SLICE_TIMES)
    events = list(_observations(rows, window, times))
    return dict(n=len(rows), own_n=len(own), side=side, window=window, scale=scale,
                series=len({r["series_id"] for r in rows}),
                games=len({(r["series_id"], r["session_no"], r["game_id"]) for r in rows}),
                rounds=[brief(r) for r in reversed(rows)], markers=markers(area),
                eligible=len({e["rid"] for e in events}), events=events)


def _measure(path, events, series, scale, radius):
    def metres(xy):
        return xy[0] * scale[0], xy[1] * scale[1]

    def evidence(hits, sample):
        return dict(hits=len(hits), n=len(sample), series=len({series[rid] for rid in hits}),
                    rids=[rid for rid in series if rid in hits],
                    counter_rids=[rid for rid in series if rid in sample and rid not in hits])

    points = [metres(p) for p in path]
    observations = [(metres(e["xy"]), e) for e in events]
    eligible = {e["rid"] for e in events}
    layers = {kind: set() for kind in LAYERS}
    segments, total = [], 0
    for (x, y), (u, v) in zip(points, points[1:]):
        dx, dy = u - x, v - y
        length = hypot(dx, dy)
        if not length:
            raise ValueError("Route points overlap")
        total += length
        dx, dy = dx / length, dy / length
        hits, zones = set(), defaultdict(set)
        for (px, py), e in observations:
            # Clamp the projection to this finite segment, including both endpoints.
            rx, ry = px - x, py - y
            along = max(0, min(length, rx * dx + ry * dy))
            if hypot(rx - along * dx, ry - along * dy) <= radius + 1e-9:
                rid = e["rid"]
                hits.add(rid)
                layers[e["kind"]].add(rid)
                if e["zone"] and e["zone"] != "未分区":
                    zones[e["zone"]].add(rid)
        zone = min(zones, key=lambda z: (-len(zones[z]), z), default="")
        segments.append(dict(**evidence(hits, eligible), zone=zone, length_m=round(length, 2)))

    details = {kind: evidence(hits, {e["rid"] for e in events if e["kind"] == kind})
               for kind, hits in layers.items()}
    return dict(**evidence(set().union(*layers.values()), eligible),
                length_m=round(total, 2), layers=details, segments=segments)


def evaluate(scout, params, paths, radius):
    if type(radius) is not int or not 3 <= radius <= 15:
        raise ValueError("Radius must be a whole number of metres from 3 to 15")
    if not isinstance(paths, dict) or not paths or not paths.keys() <= {"A", "B"}:
        raise ValueError("Choose route A or B or both")
    for path in paths.values():
        if (not isinstance(path, list) or not 2 <= len(path) <= 20 or not all(map(_point, path))
                or len(set(map(tuple, path))) != len(path)):
            raise ValueError("Each route needs 2 to 20 distinct normalized map points")
    data = routes(scout, params)
    series = {r["rid"]: r["series_id"] for r in data["rounds"]}
    results = {key: _measure(path, data["events"], series, data["scale"], radius)
               for key, path in paths.items()}
    return dict(window=data["window"], radius=radius, results=results)
