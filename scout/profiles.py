"""Scouting rules. Keep the proposed review action separate from measured evidence."""
from collections import Counter, defaultdict
from statistics import median


def operators(rows):
    """An adjacent-round comparison never assumes an in-game handoff."""
    known = [r for r in rows if r["operators"] is not None]
    groups = defaultdict(list)
    lone = {}
    for r in known:
        for p in r["players"]:
            if not p["start_operator"]:
                continue
            groups[p["player_id"], p["agent"]].append((r, p))
            if r["operators"] == 1:
                match = (r["series_id"], r["session_no"], r["game_id"], r["side"], r["round_no"])
                lone[match] = r, p["player_id"]

    owners = []
    total = sum(r["operators"] for r in known)
    for (pid, agent), samples in sorted(groups.items(), key=lambda it: -len(it[1])):
        owners.append(dict(id=pid, name=samples[-1][1]["player_name"], agent=agent,
                           hits=len(samples), n=total, value=len(samples)/total,
                           rids=[r["rid"] for r, _ in samples]))
    pairs, changes = [], []
    for (*match, index), (row, holder) in lone.items():
        previous = lone.get((*match, index - 1))
        if previous:
            pair = previous[0]["rid"], row["rid"]
            pairs.append(pair)
            if previous[1] != holder:
                changes.append(pair)
    return dict(owners=owners, hits=len(changes), n=len(pairs),
                value=len(changes)/len(pairs) if pairs else None,
                before=[p for p, _ in changes], after=[r for _, r in changes],
                sample=[r for _, r in pairs])


def review_cards(items, rows):
    """Find the first observed cast per positive round, never a landing location."""
    by_id = {r["rid"]: r for r in rows}
    for item in items:
        events = []
        for rid in item["rids"]:
            casts = (e for e in by_id[rid]["casts"] if e["agent"] == item["agent"]
                     and e["ability"] == item["ability"] and 0 <= e["elapsed_ms"] < 10000)
            events.append((rid, min(casts, key=lambda e: e["elapsed_ms"])))
        zones = Counter(e["zone"] for rid, e in events if e["zone"] and e["zone"] != "未分区")
        zone, count = zones.most_common(1)[0] if zones else (None, 0)
        if item["delta_pp"] < 0:
            action = "先看未使用回合，核对该技能是否留到首轮交火后。"
        elif item["side"] == "attacker":
            action = "防守演练时先留侦查确认人数，再决定是否转点支援。"
        else:
            action = "进攻演练时预留清点道具，对照未出现该技能的回合调整进点节奏。"
        item.update(series=len({by_id[r]["series_id"] for r in item["rids"] + item["counter_rids"]}),
                    median_ms=median(e["elapsed_ms"] for _, e in events) if events else None,
                    lead_zone=zone, zone_hits=count, zone_n=sum(zones.values()), action=action)
    return items
