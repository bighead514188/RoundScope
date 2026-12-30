"""Sentinel utility atlas. A cast records the caster, never the device's final position."""

from collections import Counter, defaultdict
from itertools import combinations

from .match_scope import select_match
from .service import brief
from .setups import _PLACEABLE
from .spatial import WINDOWS, markers


def _casts(rows, window):
    prep = window == "prep"
    _, stop = WINDOWS[window]
    for row in rows:
        for e in row["pre" if prep else "casts"]:
            if e["ability"] not in _PLACEABLE.get(e["agent"], ()):
                continue
            t = e["elapsed_ms"]
            if not prep and (t < 0 or (stop is not None and t >= stop)):
                continue
            yield dict(rid=row["rid"], t=t, phase="buy" if prep else "live", player_id=e["player_id"],
                       name=e["player_name"], agent=e["agent"], ability=e["ability"],
                       xy=e["xy"], zone=e["zone"], q=e["quality"])


def _options(events):
    names = {e["player_id"]: e["name"] for e in events}
    skills = sorted({(e["agent"], e["ability"]) for e in events})
    return dict(heroes=sorted({a for a, _ in skills}),
                abilities=[dict(agent=a, ability=b) for a, b in skills],
                casters=[dict(id=pid, name=names[pid]) for pid in sorted(names, key=lambda p: (names[p], p))])


def _marker(events):
    """Pick an observed point close to the mean, weighting each round once."""
    points = {}
    for e in events:
        points.setdefault(e["rid"], e["xy"])
    x, y = (sum(axis) / len(points) for axis in zip(*points.values()))
    return min(points.values(), key=lambda xy: (xy[0] - x) ** 2 + (xy[1] - y) ** 2)


def _patterns(rows, events):
    zones, placements = defaultdict(list), defaultdict(list)
    per_round, per_skill = defaultdict(set), defaultdict(set)
    for e in events:
        if not e["xy"] or not e["zone"] or e["zone"] == "未分区":
            continue
        key = e["agent"], e["ability"], e["zone"]
        zones[e["zone"]].append(e)
        placements[key].append(e)
        per_round[e["rid"]].add(key)
        per_skill[key[:2]].add(e["rid"])

    # For each pair we only compare rounds where both skills have classified casts.
    pairs = defaultdict(set)
    for rid, keys in per_round.items():
        for a, b in combinations(sorted(keys), 2):
            if a[:2] != b[:2]:
                pairs[a, b].add(rid)

    series = {r["rid"]: r["series_id"] for r in reversed(rows)}

    def evidence(hits, eligible):
        return dict(hits=len(hits), n=len(eligible), series=len({series[rid] for rid in hits}),
                    rids=[rid for rid in series if rid in hits],
                    counter_rids=[rid for rid in series if rid in eligible and rid not in hits])

    areas = []
    for zone, group in sorted(zones.items()):
        areas.append(dict(zone=zone, xy=_marker(group), events=len(group),
                          **evidence({e["rid"] for e in group}, per_round)))

    spots, markers_by_key = [], {}
    for key, group in sorted(placements.items()):
        point = dict(agent=key[0], ability=key[1], zone=key[2], xy=_marker(group))
        markers_by_key[key] = point
        hits = {e["rid"] for e in group}
        if len(hits) >= 2:
            spots.append(dict(**point, events=len(group), **evidence(hits, per_skill[key[:2]])))

    combos = []
    for (a, b), hits in sorted(pairs.items()):
        if len(hits) >= 2:
            eligible = per_skill[a[:2]] & per_skill[b[:2]]
            combos.append(dict(a=markers_by_key[a], b=markers_by_key[b], **evidence(hits, eligible)))
    for items in (areas, spots, combos):
        items.sort(key=lambda x: (-x["hits"], -x["series"], x["n"]))
    return dict(eligible=len(per_round), zones=areas, hotspots=spots, combos=combos)


def atlas(scout, params):
    own, rows, side = select_match(scout, params, {"window", "hero", "ability", "caster"})
    window = params.get("window", "prep")
    hero, ability, caster = (params.get(k) for k in ("hero", "ability", "caster"))
    if window not in ("prep", "early", "opening", "round"):
        raise ValueError("Invalid atlas window")
    if hero and hero not in _PLACEABLE:
        raise ValueError("Invalid sentinel")
    if ability and not any(ability in skills for agent, skills in _PLACEABLE.items() if not hero or agent == hero):
        raise ValueError("Invalid sentinel ability")

    all_casts = list(_casts(rows, window))
    events = [e for e in all_casts if (not hero or hero == e["agent"]) and
              (not ability or ability == e["ability"]) and (not caster or caster == e["player_id"])]
    located = sum(bool(e["xy"]) for e in events)
    unclassified = sum(1 for e in events if e["xy"] and e["zone"] in ("未分区", None, ""))
    return dict(n=len(rows), own_n=len(own), side=side, window=window,
                series=len({r["series_id"] for r in rows}),
                games=len({(r["series_id"], r["session_no"], r["game_id"]) for r in rows}),
                rounds=[brief(r) for r in reversed(rows)], markers=markers(params["map"]),
                options=_options(all_casts), events=events, total=len(events), located=located,
                unknown=len(events) - located, unclassified=unclassified, quality=Counter(e["q"] for e in events),
                **_patterns(rows, events))
