"""Map calibration and drill-downs. A point describes the caster, not a landing site."""

from collections import Counter, defaultdict
from math import hypot
from pathlib import Path

import orjson

from .tendencies import EARLY_MS, complete_opening

MAPS = orjson.loads(Path(__file__).with_name("maps.json").read_bytes())
WINDOWS = {
    "opening": (0, 20_000), "early": (0, EARLY_MS), "early_full": (0, EARLY_MS),
    "late": (EARLY_MS, 20_000),
    "middle": (20_000, 40_000), "end": (40_000, None), "round": (0, None),
    "prep": (None, 0),
}


def project(name, x, y):
    if name not in MAPS or x is None or y is None:
        return None
    a, b, c, d = MAPS[name]["transform"]
    u, v = y * a + c, x * b + d
    if not (0 <= u <= 1 and 0 <= v <= 1):
        return None
    return [round(u, 5), round(v, 5)]


def markers(name):
    return [dict(name=" ".join(filter(None, (area, label))), site=label == "Site",
                 xy=project(name, x, y))
            for area, label, x, y in MAPS.get(name, {}).get("regions", [])
            if project(name, x, y)]


def locate(name, x, y):
    xy = project(name, x, y)
    if not xy:
        return None, None
    area, label, a, b = min(MAPS[name]["regions"],
                            key=lambda p: (p[2] - x) ** 2 + (p[3] - y) ** 2)
    # Avoid assigning remote points (e.g. distant spawns) to a named choke.
    return xy, " ".join(filter(None, (area, label))) if hypot(a - x, b - y) <= 1800 else "未分区"


def group_rows(items, attribute):
    result = defaultdict(list)
    for item in items:
        result[item[attribute]].append(item)
    return sorted(result.items(), key=lambda pair: (-len(pair[1]), str(pair[0])))


def unique(items):
    return list(dict.fromkeys(p["rid"] for p in items))


def spatial(rows, params, *, step_ms=1000):
    op = params.get("layer") == "op"
    window = params.get("window", "opening")
    start, end = WINDOWS[window]
    at = int(params.get("at", 0)) * 1000
    hero, player, ability = (params.get(k) for k in ("hero", "caster", "ability"))
    if op:
        hero = ability = None
    if ability and not hero:
        raise ValueError("筛选技能时请指定英雄")
    if op and at % step_ms:
        # No such tick exists. Do not imply that nobody held an Operator.
        return dict(sampled=False, events=[], eligible=None, rids=[], quality={},
                    located=None, abilities=[], zones=[])
    phase = "buy" if not op and window == "prep" else "live"
    cohort, events = [], []
    for r in rows:
        if not op and window == "early_full" and not complete_opening(r):
            continue
        roster = [p for p in r["players"] if (not hero or p["agent"] == hero)
                  and (not player or p["player_id"] == player)]
        if not roster:
            continue
        if op and r["duration_ms"] < at:
            continue
        if not op and start and r["duration_ms"] < start:
            continue
        cohort.append(r["rid"])
        if op:
            group = [e for e in r["op"] if e["elapsed_ms"] == at]
        elif window == "prep":
            group = r["pre"]
        else:
            group = [e for e in r["casts"] if e["elapsed_ms"] >= start
                     and (end is None or e["elapsed_ms"] < end)]
        ids = {p["player_id"] for p in roster}
        for e in group:
            if e["player_id"] not in ids or (ability and e["ability"] != ability):
                continue
            events.append(dict(rid=r["rid"], t=e["elapsed_ms"], phase=phase, name=e["player_name"],
                               agent=e["agent"], ability=e.get("ability", "operator"),
                               xy=e["xy"], zone=e["zone"], q=e["quality"]))
    zones = []
    for zone, group in group_rows([e for e in events if e["xy"]], "zone"):
        zones.append(dict(zone=zone, n=len(group), rids=unique(group)))
    abilities = []
    for (agent, skill), group in group_rows(
            [dict(e, key=(e["agent"], e["ability"])) for e in events], "key"):
        abilities.append(dict(agent=agent, ability=skill, n=len(group),
                              located=sum(bool(e["xy"]) for e in group), rids=unique(group)))
    return dict(sampled=True, events=events, eligible=len(cohort), rids=unique(events),
                quality=Counter(e["q"] for e in events), located=sum(bool(e["xy"]) for e in events),
                abilities=abilities, zones=zones)
