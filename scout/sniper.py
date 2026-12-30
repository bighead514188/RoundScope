"""Observed positions of starting Operator holders. No inference about aim or later weapons."""

from collections import defaultdict
from math import hypot

from .atlas import _marker
from .match_scope import select_match
from .profiles import operators
from .service import SLICE_TIMES, brief
from .spatial import MAPS, group_rows, markers

BUYS = ("pistol", "eco", "light", "mixed", "full", "unknown")
PERIODS = {"opening": (0, 20), "middle": (20, 40)}


def _coverage(events):
    located = sum(bool(e["xy"]) for e in events)
    dead = sum(e["alive"] is False for e in events)
    return dict(total=len(events), located=located, dead=dead, unknown=len(events) - located - dead)


def _zones(events, rows):
    classified = [e for e in events if e["xy"] and e["zone"] and e["zone"] != "未分区"]
    by_round = {e["rid"] for e in classified}
    zones = []
    for zone, group in group_rows(classified, "zone"):
        hits = {e["rid"] for e in group}
        zones.append(dict(zone=zone, xy=_marker(group), hits=len(hits), n=len(by_round), events=len(group),
                          series=len({r["series_id"] for r in rows if r["rid"] in hits}),
                          rids=[r["rid"] for r in reversed(rows) if r["rid"] in hits],
                          counter_rids=[r["rid"] for r in reversed(rows) if r["rid"] in by_round - hits]))
    zones.sort(key=lambda z: (-z["hits"], -z["series"], z["zone"]))
    return dict(eligible=len(by_round), zones=zones,
                unclassified=sum(bool(e["xy"]) for e in events) - len(classified))


def _movement(area, side, events):
    """Project a 20-second displacement onto the holder's spawn-to-spawn axis in cm."""
    result = dict(n=0, forward=0, back=0, steady=0, forward_rids=[], back_rids=[], steady_rids=[])
    geometry = MAPS.get(area, {})
    spawns = {label: (x, y) for label, kind, x, y in geometry.get("regions", []) if kind == "Spawn"}
    if not {"Attacker Side", "Defender Side"} <= spawns.keys():
        return result
    dx, dy = (d - a for a, d in zip(spawns["Attacker Side"], spawns["Defender Side"]))
    length = hypot(dx, dy)
    if not length:
        return result
    u, v, _, _ = geometry["transform"]
    points = {(e["rid"], e["player_id"], e["t"]): e["xy"] for e in events if e["xy"]}
    for (rid, pid, t), (x, y) in points.items():
        if t != 0 or (rid, pid, 20000) not in points:
            continue
        xx, yy = points[rid, pid, 20000]
        cm = ((yy - y) / v * dx + (xx - x) / u * dy) / length
        if side == "defender":
            cm = -cm
        key = "forward" if cm >= 500 else "back" if cm <= -500 else "steady"
        result["n"] += 1
        result[key] += 1
        if rid not in result[key + "_rids"]:
            result[key + "_rids"].append(rid)
    return result


def _timeline(known, holders, times):
    for row in known:
        observed = {(e["player_id"], e["elapsed_ms"]): e for e in row["op"]}
        for p in holders[row["rid"]]:
            for second in times:
                t = second * 1000
                if row["duration_ms"] < t:
                    continue
                event = observed.get((p["player_id"], t), {})
                alive = event.get("alive")
                xy = event.get("xy") if alive is True and event["quality"] in ("at_cutoff", "carried") else None
                yield dict(rid=row["rid"], t=t, phase="live", ability="operator", player_id=p["player_id"],
                           name=p["player_name"], agent=p["agent"], alive=alive, xy=xy,
                           zone=event.get("zone") if xy else None, q=event.get("quality", "unknown"))


def sniper(scout, params):
    own, source, side = select_match(scout, params, {"window", "hero", "caster", "buy"})
    window = params.get("window", "opening")
    hero, caster, buy = (params.get(k) for k in ("hero", "caster", "buy"))
    if window not in PERIODS and window not in map(str, SLICE_TIMES):
        raise ValueError("Invalid time window")
    if buy and buy not in BUYS:
        raise ValueError("Invalid economy tier")

    # Keep filter options stable, and only use rounds with complete inventories for possession.
    times = scout.settings["op_times"]
    people = [p for r in source if r["operators"] is not None for p in r["players"] if p["start_operator"]]
    names = {p["player_id"]: p["player_name"] for p in people}
    options = dict(heroes=sorted({p["agent"] for p in people}), times=times,
                   buys=[tier for tier in BUYS if any(r["buy"] == tier for r in source)],
                   casters=[dict(id=pid, name=names[pid]) for pid in sorted(names, key=lambda i: (names[i], i))])

    def matches(p):
        return (not hero or p["agent"] == hero) and (not caster or p["player_id"] == caster)

    rows = [r for r in source if (not buy or r["buy"] == buy) and any(matches(p) for p in r["players"])]
    known = [r for r in rows if r["operators"] is not None]
    holders = {r["rid"]: [p for p in r["players"] if matches(p) and p["start_operator"]] for r in known}

    def possession(group):
        hits = [r["rid"] for r in group if holders[r["rid"]]]
        return dict(hits=len(hits), rids=hits, counter_rids=[r["rid"] for r in group if not holders[r["rid"]]])

    economy = [dict(buy=tier, n=len(group), **possession(group)) for tier, group in group_rows(known, "buy")]
    switches = operators(known)
    owners = [p for p in switches.pop("owners") if (not hero or p["agent"] == hero)
              and (not caster or p["id"] == caster)]
    total = sum(o["hits"] for o in owners)
    for owner in owners:
        owner.update(n=total, value=owner["hits"] / total)

    events = list(_timeline(known, holders, times))
    ticks = defaultdict(list)
    for e in events:
        ticks[e["t"] // 1000].append(e)
    windows = {name: [t for t in times if start <= t < end] for name, (start, end) in PERIODS.items()}
    windows.update({str(t): [t] for t in times})

    def summary(key):
        group = [e for t in windows.get(key, []) for e in ticks[t]]
        return dict(window=key, sampled=bool(windows.get(key)), events=group,
                    **_coverage(group), **_zones(group, rows))

    periods = []
    for key in PERIODS:
        item = summary(key)
        del item["events"]
        periods.append(item)
    return dict(n=len(rows), known=len(known), own_n=len(own), side=side, options=options,
                series=len({r["series_id"] for r in rows}),
                games=len({(r["series_id"], r["session_no"], r["game_id"]) for r in rows}),
                rounds=[brief(r) for r in reversed(rows)], markers=markers(params["map"]),
                owners=owners, switches=switches, economy=economy,
                times=[dict(at=t, **_coverage(ticks[t])) for t in times], periods=periods,
                movement=_movement(params["map"], side, events), **possession(known), **summary(window))
