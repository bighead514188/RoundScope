"""Repeat caster zones in the map's current selection."""

from collections import defaultdict


_PLACEABLE = {
    "chamber": {"trademark", "rendezvous"},
    "cypher": {"trapwire", "spycam", "cyber-cage"},
    "deadlock": {"sonic-sensor"},
    "killjoy": {"alarmbot", "turret", "nanoswarm"},
    "vyse": {"shear", "arc-rose", "razorvine"},
}


def setups(rows, spatial):
    """Screen one team's single map using only already filtered spatial events."""
    by_id = {r["rid"]: r for r in rows}
    if len({(r.get("team_id"), r.get("map_name")) for r in rows}) != 1:
        return []
    groups = defaultdict(lambda: defaultdict(set))
    for event in spatial.get("events", []):
        row = by_id.get(event.get("rid"))
        agent, ability, zone = (event.get(k) for k in ("agent", "ability", "zone"))
        if not row or not row.get("side") or not agent or not ability or ability == "operator":
            continue
        if not event.get("xy") or not zone or zone == "未分区":
            continue
        groups[agent, ability, row["side"]][row["rid"]].add(zone)

    candidates = []
    for (agent, ability, side), usage in groups.items():
        for zone in set().union(*usage.values()):
            hits = [rid for rid, zones in usage.items() if zone in zones]
            if len(hits) < 3:
                continue
            series = {by_id[rid].get("series_id") for rid in hits} - {None, ""}
            candidates.append(dict(agent=agent, ability=ability, side=side, zone=zone,
                                   hits=len(hits), n=len(usage), value=len(hits)/len(usage),
                                   series=len(series), rids=hits,
                                   counter_rids=[r for r, zones in usage.items() if zone not in zones]))
    candidates.sort(key=lambda c: (c["ability"] not in _PLACEABLE.get(c["agent"], ()),
                                   -c["series"], -c["hits"], -c["value"],
                                   c["agent"], c["ability"], c["side"], c["zone"]))
    return candidates[:3]
