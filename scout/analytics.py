"""Denominators, evidence membership and summaries shared by all UI surfaces."""

from collections import Counter, defaultdict
from statistics import mean, median

from .spatial import group_rows, unique


def ratio(a, b):
    return a / b if b else None


def win_rate(rows):
    return ratio(sum(r["won"] for r in rows), len(rows))


def stat(label, rows, test):
    hits = [r["rid"] for r in rows if test(r)]
    return dict(label=label, n=len(rows), hits=len(hits), value=ratio(len(hits), len(rows)),
                rids=hits, sample=unique(rows))


def summary(rows):
    # Each sparkline uses the last 12 map games, oldest to newest, with its own denominator.
    games = list(dict.fromkeys(r["game_id"] for r in rows))[-12:]
    definitions = [
        ("回合胜率", lambda r: True, lambda r: r["won"]),
        ("首杀率", lambda r: r["first_kill"] is not None, lambda r: r["first_kill"]),
        ("首杀后胜率", lambda r: r["first_kill"], lambda r: r["won"]),
        ("手枪局胜率", lambda r: r["buy"] == "pistol", lambda r: r["won"]),
        ("首死后胜率", lambda r: r["first_kill"] is False, lambda r: r["won"]),
        ("进攻下包率", lambda r: r["side"] == "attacker", lambda r: r["planted"]),
        ("下包后胜率", lambda r: r["planted"], lambda r: r["won"]),
        ("回防胜率", lambda r: r["plant_ms"] is not None and r["side"] == "defender", lambda r: r["won"]),
        ("开局持有大狙", lambda r: r["operators"] is not None, lambda r: r["operators"] > 0),
    ]
    cards = []
    for label, eligible, test in definitions:
        cohort = [r for r in rows if eligible(r)]
        item = stat(label, cohort, test)
        item["trend"] = [stat(label, [r for r in cohort if r["game_id"] == g], test)["value"]
                         for g in games]
        cards.append(item)
    return cards


def players(rows):
    records = defaultdict(list)
    for r in rows:
        for p in r["players"]:
            records[p["player_id"]].append((p, r))
    result = []
    for pid, samples in records.items():
        raw = [p for p, _ in samples]
        known = [p["damages"] for p in raw if p["damages"] is not None]
        # A player can hold both weapons. The economy chart separately prioritizes primaries.
        weapons = Counter()
        for p in raw:
            held = (p["primary_weapon"], p["sidearm"])
            weapons.update(sorted({w for w in held if w}) or ["unknown"])
        agents = Counter(p["agent"] for p in raw)
        op_agents = Counter(p["agent"] for p in raw if p["start_operator"])
        totals = {key: sum(p[key] for p in raw if p[key] is not None)
                  for key in ("kills", "deaths", "assists", "first_kill", "first_death",
                              "start_operator", "planted", "defused")}
        if any(p["assists"] is None for p in raw):
            totals["assists"] = None
        result.append(dict(**totals, id=pid, name=raw[-1]["player_name"], n=len(raw),
                           kd=ratio(totals["kills"], totals["deaths"]),
                           damage=mean(known) if known else None, damage_n=len(known),
                           agents=agents.most_common(), op_agents=op_agents.most_common(),
                           weapons=weapons.most_common(),
                           rids=[r["rid"] for _, r in samples],
                           op_rids=[r["rid"] for p, r in samples if p["start_operator"]],
                           fk_rids=[r["rid"] for p, r in samples if p["first_kill"]]))
    return sorted(result, key=lambda p: (-p["n"], -p["kills"], p["name"] or p["id"]))


def splits(rows, field):
    out = []
    for name, group in group_rows(rows, field):
        known = [r["loadout"] for r in group if r["loadout"] is not None]
        kills = [r["first_kill"] for r in group if r["first_kill"] is not None]
        out.append(dict(key=name, loadout=round(mean(known)) if known else None,
                        fk=ratio(sum(kills), len(kills)), op=sum((r["operators"] or 0) > 0 for r in group),
                        wins=sum(r["won"] for r in group), n=len(group), value=win_rate(group), rids=unique(group)))
    return out


def economy(rows):
    by_weapon, cells = defaultdict(list), defaultdict(list)
    for r in rows:
        for w in set(p["primary_weapon"] or p["sidearm"] or "unknown" for p in r["players"]):
            by_weapon[w].append(r)
        cells[r["buy"], r["opp_buy"]].append(r)
    weapons = [dict(key=w, n=len(g), value=win_rate(g), rids=unique(g))
               for w, g in sorted(by_weapon.items(), key=lambda item: (-len(item[1]), item[0]))]
    matrix = [dict(buy=a, opp=b, n=len(g), value=win_rate(g), rids=unique(g)) for (a, b), g in cells.items()]
    return dict(buys=splits(rows, "buy"), comps=splits(rows, "composition"),
                sides=splits(rows, "side"), weapons=weapons, matrix=matrix)


def first_casts(rows):
    """Time preference for an agent ability, counting a player-round once per window."""
    seen = defaultdict(list)
    totals = Counter()
    for r in rows:
        for p in r["players"]:
            totals[p["player_id"], p["agent"]] += 1
        used = set()
        for e in r["casts"]:
            key = e["player_id"], e["agent"], e["ability"]
            if key not in used:
                seen[key].append((r["rid"], e["elapsed_ms"], e["player_name"]))
            used.add(key)
    out = []
    for (pid, hero, ability), events in seen.items():
        n = totals[pid, hero]
        if not n:
            continue
        windows = [[rid for rid, ms, _ in events if lo <= ms < hi] for lo, hi in
                   ((0, 10000), (10000, 20000), (20000, 40000), (40000, float("inf")))]
        out.append(dict(player=pid, name=events[0][2], agent=hero, ability=ability,
                        n=n, value=len(windows[0]) / n, windows=windows,
                        median=median(ms for _, ms, _ in events), hits=len(events)))
    return sorted(out, key=lambda v: (-len(v["windows"][0]), -v["hits"], v["ability"]))
