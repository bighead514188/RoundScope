"""Pre-match evidence. All counts and replay keys use the opponent's perspective."""

from collections import Counter, defaultdict
from statistics import median

from .intelligence import _links, _opening
from .service import brief
from .setups import _PLACEABLE, setups
from .spatial import MAPS, spatial
from .tendencies import EARLY_MS, _wilson, complete_opening, tendencies

OPPOSITE = {"attacker": "defender", "defender": "attacker"}


def _text(zh, en):
    return {"zh": zh, "en": en}


def _card(kind, key, title, finding, action, rows, matches, map_params=None, **extra):
    """A counterexample must satisfy the same eligibility rule as a hit."""
    rids = [r["rid"] for r in reversed(rows) if r["rid"] in matches]
    counters = [r["rid"] for r in reversed(rows) if r["rid"] not in matches]
    series = {r["series_id"] for r in rows if r["rid"] in matches}
    n, hits = len(rows), len(rids)
    priority = "watch"
    if n >= 10 and hits >= 3 and len(series) >= 2:
        priority = "high" if n >= 20 and hits * 2 >= n and rows[-1]["series_id"] in series else "medium"
    return dict(kind=kind, id=f"{kind}-{key}", priority=priority, title=title, finding=finding,
                action=action, hits=hits, n=n, series=len(series), rids=rids, counter_rids=counters,
                map_params=map_params or {}, **extra)


def _placements(rows, window):
    prepared = window == "prep"
    events = spatial(rows, {"window": window})["events"]
    placed = [e for e in events if e["ability"] in _PLACEABLE.get(e["agent"], ())]
    for item in setups(rows, {"events": placed}):
        zone, hero, ability = item["zone"], item["agent"], item["ability"]
        eligible = set(item["rids"] + item["counter_rids"])
        title = _text("准备期布置", "Pre-round setup") if prepared else _text("开局布置", "Opening setup")
        yield _card("setup", f"{window}-{hero}-{ability}-{zone}", title,
                    _text(f"在该技能可分区的回合中，施法者曾在 {zone} 附近释放。实际落点未知。",
                          f"Among rounds with a classified cast, the caster used it near {zone}. "
                          "The actual placement is unknown."),
                    _text("先用侦查确认装置，安排第二人掩护清点。未确认时保留另一条路线。",
                          "Scout for the device with a teammate covering the clear. Keep a second route open."),
                    [r for r in rows if r["rid"] in eligible], set(item["rids"]),
                    dict(layer="utility", hero=hero, ability=ability, window=window), zone=zone)


def _abilities(rows, universe):
    # Use the same controlled screen as Compare, with a frequency fallback for small snapshots.
    controls = {}
    for item in tendencies(rows, universe):
        if item["delta_pp"] > 0:
            controls.setdefault((item["agent"], item["ability"]), item)
    appearances = defaultdict(list)
    casts = defaultdict(dict)
    for r in rows:
        for hero in {p["agent"] for p in r["players"]}:
            appearances[hero].append(r)
        for event in r["casts"]:
            if event["elapsed_ms"] < EARLY_MS:
                first = casts[event["agent"], event["ability"]]
                rid = r["rid"]
                first[rid] = min(event["elapsed_ms"], first.get(rid, EARLY_MS))
    attacking = rows and rows[0]["side"] == "attacker"
    action = (_text("保留一次侦查，听到技能后先确认跟进人数，再决定是否转防。",
                    "Save recon to confirm how many opponents follow the cast before rotating.")
              if attacking else
              _text("首轮接触留出撤回路线，等对方交完关键技能后再双人清点。",
                    "Keep an exit at first contact. Clear in pairs after the utility is spent."))
    for (hero, ability), first in casts.items():
        if hero not in appearances:
            continue
        sample = appearances[hero]
        match = controls.get((hero, ability))
        params = dict(layer="utility", hero=hero, ability=ability, window="early_full")
        peer = {}
        zh, en = "", ""
        if match:
            patch = params["patch"] = match["patch"]
            sample = [r for r in sample if r["patch"] == patch]
            peer = {field: match[field] for field in ("peer_hits", "peer_n", "peer_teams", "delta_pp")}
            ratio = f"{peer['peer_hits']}/{peer['peer_n']}"
            zh = f"版本 {patch}，独立对照 {peer['peer_teams']} 队为 {ratio}。"
            en = f" On patch {patch}, {peer['peer_teams']} independent teams used it in {ratio} rounds."
        times = [first[r["rid"]] for r in sample if r["rid"] in first]
        if not times:
            continue
        first_ms = median(times)
        seconds = f"{first_ms / 1000:.3f}".rstrip("0").rstrip(".")
        yield _card("opening", f"{hero}-{ability}", _text("开局技能", "Opening utility"),
                    _text(f"该英雄出场的完整开局中，有 {len(times)} 回合在前 10 秒交出此技能，首次释放中位时间为 {seconds} 秒。{zh}",
                          f"This agent cast the ability in the first 10s of {len(times)} complete openings. "
                          f"The median first cast was at {seconds}s.{en}"),
                    action, sample, first, params, median_ms=first_ms, **peer)


def _situations(rows, complete):
    known = [r for r in rows if r["operators"] is not None]
    owners = [p for r in known for p in r["players"] if p["start_operator"]]
    if owners:
        pid, count = Counter(p["player_id"] for p in owners).most_common(1)[0]
        name = next(p["player_name"] for p in reversed(owners) if p["player_id"] == pid)
        yield _card("operator", "start", _text("开局冥驹", "Starting Operator"),
                    _text(f"只统计背包记录完整的回合。{name} 有 {count} 回合开局持有冥驹，后续架点未知。",
                          f"Counting complete inventories only, {name} started {count} rounds with an Operator. "
                          "Later angles are unknown."),
                    _text("避开无掩护的长线干拉。先封视野或用道具试探，再由第二人接枪。",
                          "Avoid dry peeks on long sightlines. Smoke or probe first and set up a trade."),
                    known, {r["rid"] for r in known if r["operators"]}, dict(layer="op", at="0"))

    pistols = [r for r in rows if r["buy"] == "pistol" and r["first_kill"] is not None]
    if pistols:
        first = sum(r["first_kill"] for r in pistols) * 2 >= len(pistols)
        title = _text("手枪局首杀", "Pistol first blood") if first else _text("手枪局首死", "Pistol first death")
        result = _text("取得首杀", "took first blood") if first else _text("先减员", "lost the first player")
        hits = {r["rid"] for r in pistols if r["first_kill"] == first}
        yield _card("economy", "pistol", title,
                    _text(f"在发生对敌击杀的手枪局中，敌方有 {len(hits)} 回合{result['zh']}。",
                          f"In pistol rounds with an enemy kill, the opponent {result['en']} "
                          f"in {len(hits)} rounds."),
                    _text("手枪局预设双人接触位，第一人试探后撤，第二人负责补枪。",
                          "Plan paired contact on pistols. The first player probes and falls back, the second trades."),
                    pistols, hits)

    timed = [r for r in rows if r["first_kill"] is not None and r["first_kill_ms"] is not None
             and r["first_kill_ms"] >= 0]
    fast = {r["rid"] for r in timed if r["first_kill_ms"] < EARLY_MS}
    if fast:
        yield _card("tempo", "duel", _text("早期首杀", "Early first blood"),
                    _text("有首杀时间记录的回合中，任一方在前 10 秒取得首杀。无法据此判断谁先发起交火。",
                          "Rounds with a timed first kill where either team scored it in the first 10s. "
                          "This does not identify who initiated contact."),
                    _text("开局前分配第一条枪线和补枪人，确认队友就位后再探身。",
                          "Assign the first angle and a trading partner before the round. Peek when both are ready."),
                    timed, fast)

    observable = [(r, _opening(r)) for r in complete]
    linked = {r["rid"] for r, events in observable if events and any(_links(events))}
    if linked:
        yield _card("tempo", "pair", _text("开局双人衔接", "Paired opening utility"),
                    _text("开局完整的回合中，前 10 秒两名不同选手连续施法，间隔不超过 3 秒。",
                          "Complete openings with consecutive casts by different players at most 3s apart in the first 10s."),
                    _text("遇到第一轮技能先找掩体，等第二个信号再决定反清时机。",
                          "Take cover on the first cast. Watch for a second cue before contesting again."),
                    [r for r, events in observable if events is not None], linked,
                    dict(layer="utility", window="early_full"))


def _rank(card):
    # Lower bound rewards both repetition and sample size. Prefer cross-series evidence,
    # earlier cues and independently screened excess use within a priority tier.
    lower, _ = _wilson(card["hits"], card["n"])
    spread = min(card["series"], 4) / 20
    early = (1 - card.get("median_ms", EARLY_MS) / EARLY_MS) / 10
    contrast = card.get("delta_pp", 0) / 100
    return (("high", "medium", "watch").index(card["priority"]),
            -(lower + spread + early + contrast), card["id"])


def prepare(scout, params):
    required = {"team", "opponent", "map", "side"}
    if not required <= params.keys() <= required | {"patch"} or any(
            not isinstance(v, str) or len(v) > 180 or v != v.strip() or not v.isprintable()
            for v in params.values()):
        raise ValueError("Invalid preparation filters")
    team, opponent = params["team"], params["opponent"]
    area, side, patch = params["map"], params["side"], params.get("patch", "")
    if team not in scout.by_team or opponent not in scout.by_team or team == opponent:
        raise ValueError("Choose two different teams")
    if side not in OPPOSITE or not area or (area not in MAPS and area not in scout.info["maps"]):
        raise ValueError("Invalid map or side")

    def selected(tid, role):
        return [r for r in scout.by_team[tid] if r["map_name"] == area and r["side"] == role
                and (not patch or r["patch"] == patch)]

    enemy = OPPOSITE[side]
    rows = selected(opponent, enemy)
    complete = [r for r in rows if complete_opening(r)]
    candidates = [*_placements(rows, "prep"), *_placements(complete, "early_full"),
                  *_abilities(complete, scout.universe), *_situations(rows, complete)]
    ranked = sorted(candidates, key=_rank)
    # Offer different drills before adding a second example of the same kind.
    kinds = {}
    for card in ranked:
        kinds.setdefault(card["kind"], card)
    cards = list(kinds.values())
    if len(cards) < 5:
        cards.extend([c for c in ranked if c not in cards][:5 - len(cards)])
    return dict(n=len(rows), games=len({(r["series_id"], r["session_no"], r["game_id"]) for r in rows}),
                series=len({r["series_id"] for r in rows}), own_n=len(selected(team, side)), side=enemy,
                rounds=[brief(r) for r in reversed(rows)], cards=sorted(cards, key=_rank))
