"""Bounded, retrospective display estimates. Never feed these back into metrics."""

from bisect import bisect_right
from collections import defaultdict
from functools import lru_cache
from math import hypot
from pathlib import Path
from xml.etree import ElementTree as ET

from .spatial import MAPS, project


_ART = Path(__file__).resolve().parents[1] / "web" / "art" / "tactical"
_MOVEMENT = {
    "shrouded-step", "from-the-shadows", "gatecrash", "rendezvous", "refract",
    "tailwind", "updraft", "light-speed", "blast-pack", "run-it-back",
    "dimensional-drift", "dismiss", "not-dead-yet",
}


@lru_cache(maxsize=16)
def _geometry(name):
    """Read only the registered floor and obstacle polygons built by build_tactical_maps."""
    if name not in MAPS:
        return None
    try:
        root = ET.parse(_ART / f"{name}.svg").getroot()
        group = root.find("{*}g")
        if group is None:
            return None
        matrix = group.get("transform", "").removeprefix("matrix(").removesuffix(")")
        a, b, c, d, x, y = map(float, matrix.split())
        layers = {}
        for path in group.iter("{http://www.w3.org/2000/svg}path"):
            key = "floor" if path.get("id") == "floor" else path.get("fill")
            if key not in ("floor", "#14232e", "#76939f", "url(#hatch)"):
                continue
            edges = []
            for ring in path.get("d", "").split("Z"):
                if not ring:
                    continue
                points = []
                for pair in ring.removeprefix("M").split():
                    u, v = map(float, pair.split(","))
                    points.append(((a*u+c*v+x)/1000, (b*u+d*v+y)/1000))
                for p, q in zip(points, points[1:] + points[:1]):
                    edges.append((*p, *q))
            layers.setdefault(key, edges)
        if len(layers) == 4 and layers["floor"]:
            return tuple(layers[k] for k in ("floor", "#14232e", "#76939f", "url(#hatch)"))
    except (OSError, ET.ParseError, ValueError):
        pass
    return None


def _clear(layers, start, end):
    """Require a floor start outside obstacles and no contact with any boundary."""
    x, y = start
    dx, dy = end[0]-x, end[1]-y
    left, right = sorted((x, end[0]))
    top, bottom = sorted((y, end[1]))
    for index, edges in enumerate(layers):
        inside = False
        for a, b, c, d in edges:
            if (b < top and d < top) or (b > bottom and d > bottom) or (a < left and c < left):
                continue
            if (b > y) != (d > y) and a + (y-b)*(c-a)/(d-b) > x:
                inside = not inside
            if a > right and c > right:
                continue
            # Bounding boxes intersect. Check both segments straddle the other's line.
            if (dx*(b-y)-dy*(a-x)) * (dx*(d-y)-dy*(c-x)) > 0:
                continue
            if ((c-a)*(y-b)-(d-b)*(x-a)) * ((c-a)*(end[1]-b)-(d-b)*(end[0]-a)) <= 0:
                return False
        if inside != (index == 0):
            return False
    return True


def _breaks(events):
    result = defaultdict(list)
    for e in events:
        if e["phase"] != "live":
            continue
        t = e["elapsed_ms"]
        if e["kind"].endswith(("killed-player", "revived-player")):
            result[e["target_id"]].append((t, t))
        elif e["kind"] == "player-used-ability" and e["target_id"] in _MOVEMENT:
            # Some abilities can pull the player back to their original position later.
            duration = 15000 if e["target_id"] in ("from-the-shadows", "run-it-back", "refract") else 3000
            result[e["actor_id"]].append((t-1000, t+duration))
    return result


def add_estimates(name, frames, events, updates):
    """Annotate only stale replay frames. Updates are for one round, in availability order."""
    geometry = _geometry(name)
    if not geometry:
        return
    missing = defaultdict(dict)
    for t, players in frames.items():
        for p in players:
            if p["alive"] and p["position_status"] == "stale" and p["xy"] is None:
                missing[p["player_id"]][t] = p
    ticks = {pid: sorted(samples) for pid, samples in missing.items()}
    blocks = _breaks(events)
    previous = {}
    for update in updates:
        pid = update["player_id"]
        if pid not in missing:
            continue
        start = previous.get(pid)
        t = update["position_ms"]
        if not update["alive"] or t is None or t < 0:
            previous.pop(pid, None)
            continue
        if t != update["available_ms"]:
            # A health-only change is not a fresh coordinate. Reject time regressions.
            if start and t != start[0]:
                previous.pop(pid, None)
            continue
        x, y = update["x_cm"], update["y_cm"]
        xy = project(name, x, y)
        if xy is None:
            previous.pop(pid, None)
            continue
        previous[pid] = (t, x, y, xy)
        if not start:
            continue
        t0, x0, y0, xy0 = start
        span = t - t0
        distance = hypot(x-x0, y-y0)
        if not 0 < span <= 12000 or (span > 8000 and distance > 100):
            continue
        if distance > min(2000, .675*span):
            continue
        times = ticks[pid]
        i = bisect_right(times, t0)
        if i == len(times) or times[i] >= t:
            continue
        if any(lo <= t and hi >= t0 for lo, hi in blocks[pid]) or not _clear(geometry, xy0, xy):
            continue
        while i < len(times) and times[i] < t:
            tick = times[i]
            state = missing[pid][tick]
            if state["position_age_ms"] == tick-t0:
                f = (tick-t0)/span
                state.update(estimate_xy=project(name, x0+f*(x-x0), y0+f*(y-y0)),
                             estimate_from_ms=t0, estimate_to_ms=t)
            i += 1
