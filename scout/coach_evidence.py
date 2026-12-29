"""Bounded, bilingual post-match evidence from validated team-round records."""

from collections import Counter, defaultdict
from functools import lru_cache
from pathlib import Path
import re

from .analytics import summary
from .intelligence import trade_events


@lru_cache(maxsize=1)
def _names():
    # Reuse display strings without evaluating web code. Raw IDs remain a safe fallback.
    path = Path(__file__).resolve().parents[1] / "web" / "lexicon.js"
    if not path.is_file():
        return {}
    data = path.read_text(encoding="utf8").split("export const abilityNames")[0]
    return dict(re.findall(r"""\"?([a-z/'-]+)\"?:\s*\"([^"]+)\"""", data))


def _text(value):
    return " ".join(str(value or "?").split())[:36]


def _name(value, zh):
    token = _text(value)
    return _names().get(token, token) if zh else token.replace("-", " ").title()


def _game(row):
    return row["session_no"], row["game_id"]


def _scope(scout, row, scope):
    if scope == "round":
        return [row]
    rows = [r for r in scout.by_team[row["team_id"]]
            if r["series_id"] == row["series_id"] and r["opponent_id"] == row["opponent_id"]
            and (scope == "series" or _game(r) == _game(row))]
    return sorted(rows, key=lambda r: (r["live_start"], r["round_no"]))


def _fraction(hits, n):
    return f"{hits}/{n}" if n else "—"


def _stats(rows, zh):
    kpis = {m["label"]: _fraction(m["hits"], m["n"]) for m in summary(rows)}
    values = []
    for side, label in (("attacker", "攻" if zh else "ATK"), ("defender", "防" if zh else "DEF")):
        subset = [r for r in rows if r["side"] == side]
        values.append(label + " " + _fraction(sum(r["won"] for r in subset), len(subset)))
    for label, en in (("首杀率", "FK"), ("首杀后胜率", "W after FK"), ("首死后胜率", "W after FD"),
                      ("进攻下包率", "Plants/ATK"), ("下包后胜率", "Post-plant W"),
                      ("回防胜率", "Retake W"), ("手枪局胜率", "Pistol W"),
                      ("开局持有大狙", "Op starts")):
        if kpis[label] != "—":
            values.append((label if zh else en) + " " + kpis[label])
    return " · ".join(values)


def _trades(rows):
    total, hits = Counter(), Counter()
    for r in rows:
        for e, delay in trade_events(r) or ():
            total[not e["ours"]] += 1
            hits[e["ours"]] += delay is not None
    return " / ".join(_fraction(hits[ours], total[ours]) for ours in (True, False))


def _context(rows, games, scope, zh):
    wins = sum(r["won"] for r in rows)
    lines = [f"选定范围 {wins}胜 {len(rows)-wins}负。均为我方视角，攻防为胜/局，首杀率仅含对敌击杀局，—为无样本。"
             if zh else f"Scope: {wins}W {len(rows)-wins}L. Team first. ATK/DEF show wins/rounds. "
                        "FK excludes rounds without enemy kills. Dash = no sample."]
    if scope == "series":
        scores = [(sum(r["won"] for r in game), len(game)) for game in games.values()]
        map_score = f"{sum(2*w > n for w, n in scores)}–{sum(2*w < n for w, n in scores)}"
        lines.append(("已收录地图胜负 " if zh else "Recorded map wins–losses ") + map_score)
        lines.append(_stats(rows, zh))
    for i, group in enumerate(games.values(), 1):
        r = group[0]
        score = sum(g["won"] for g in group)
        label = _name(r["map_name"], zh) + f" ({_text(r.get('patch'))})"
        if scope != "round":
            label = f"#{i} {label} {score}–{len(group)-score}"
        lines.append(label + " | " + _stats(group, zh))
    lines.append(("规则：5秒补枪/被敌击杀次数，我方 / 对方 " if zh else
                  "Rule: 5s trades / deaths to enemies, team / opponent ") + _trades(rows))
    if scope != "round":
        economy = defaultdict(list)
        for r in rows:
            economy[r["buy"], r["opp_buy"]].append(r)
        labels = {"full": "全装", "light": "轻装", "eco": "节省", "mixed": "混装",
                  "pistol": "手枪", "unknown": "未知"} if zh else {}
        lines.append(("装备对局胜/局 " if zh else "Loadout W/rounds ") + ", ".join(
            f"{labels.get(a,a)} vs {labels.get(b,b)} {sum(r['won'] for r in g)}/{len(g)}"
            for (a, b), g in sorted(economy.items(), key=lambda item: -len(item[1]))[:5]))
        checks = [
            ("首杀后失利", "Losses after FK", lambda r: r["first_kill"] is True),
            ("我方下包后失利", "Losses after planting", lambda r: r["planted"]),
            ("回防失利", "Retake losses", lambda r: r["side"] == "defender" and r["plant_ms"] is not None),
            ("全装对节省/轻装失利", "Full vs eco/light losses",
             lambda r: r["buy"] == "full" and r["opp_buy"] in ("eco", "light")),
        ]
        review = []
        for label, en, test in checks:
            eligible = [r for r in rows if test(r)]
            losses = sum(not r["won"] for r in eligible)
            if losses:
                review.append((losses, f"{label if zh else en} {losses}/{len(eligible)}"))
        if review:
            lines.append(("按失利次数优先复查（可重叠）" if zh else "Review by loss count (overlap possible) ")
                         + " · ".join(text for _, text in sorted(review, reverse=True)))
    return "\n".join(lines)


def _opening(r, zh):
    side = ("进攻" if zh else "ATK") if r["side"] == "attacker" else ("防守" if zh else "DEF")
    result = ("胜" if zh else "won") if r["won"] else ("负" if zh else "lost")
    score = f"{r['score_before']}–{r['opp_score_before']}"
    gear = " / ".join(str(r[k]) if r.get(k) is not None else "?" for k in ("loadout", "opp_loadout"))
    if zh:
        return f"{side}，局前{score}，开局装备价值我/敌 {gear}，本局{result}"
    return f"{side} at {score}, starting gear us/them {gear}, {result}"


def _person(pid, fallback, roster, zh):
    p = roster.get(pid, {})
    name = _text(p.get("player_name") or fallback or pid)
    return f"{name}({_name(p['agent'], zh)})" if p.get("agent") else name


def _duel(e, delay, first, roster, zh):
    killer = _person(e["killer_id"], e.get("killer_name"), roster, zh)
    victim = _person(e["victim_id"], e.get("victim_name"), roster, zh)
    if zh:
        subject, obj = ("我方", "对手") if e["ours"] else ("对手", "我方")
        text = ("首杀：" if first else "") + f"{subject}{killer}击杀{obj}{victim}"
    else:
        subject, obj = ("Our", "enemy") if e["ours"] else ("Enemy", "our")
        text = f"{subject} {killer} killed {obj} {victim}" + (" for first blood" if first else "")
    if delay is not None:
        text += f"，补枪间隔{delay/1000:g}秒" if zh else f", trade after {delay/1000:g}s"
    return text


def _cast(e, zh):
    who = _text(e.get("player_name") or e.get("player_id"))
    return f"{who}({_name(e.get('agent'), zh)}) {_name(e.get('ability'), zh)}"


def _combo(r, zh):
    casts = sorted((e for e in r.get("casts", ()) if 0 <= e["elapsed_ms"] < 10000),
                   key=lambda e: e["elapsed_ms"])
    for a, b in zip(casts, casts[1:]):
        gap = b["elapsed_ms"] - a["elapsed_ms"]
        if a["player_id"] != b["player_id"] and gap <= 3000:
            text = f"{_cast(a, zh)} → {_cast(b, zh)}"
            return a["elapsed_ms"], text + (f"，间隔{gap/1000:g}秒" if zh else f", {gap/1000:g}s apart")
    return None


_TOPICS = (
    ("attack_open", "进攻拿首杀后的转化", "Converting the first kill on attack",
     lambda r: r["side"] == "attacker" and r["first_kill"] is True),
    ("defense_open", "防守拿首杀后的转化", "Converting the first kill on defense",
     lambda r: r["side"] == "defender" and r["first_kill"] is True),
    ("postplant", "我方下包后守包", "Holding our plant", lambda r: r["planted"]),
    ("retake", "对方下包后回防", "Retaking after the enemy plant",
     lambda r: r["side"] == "defender" and r["plant_ms"] is not None),
    ("anti_eco", "我方全装对敌方节省或轻装", "Full buy vs enemy eco or light buy",
     lambda r: r["buy"] == "full" and r["opp_buy"] in ("eco", "light")),
    ("attack_recovery", "进攻首死后应对", "Recovering from the first death on attack",
     lambda r: r["side"] == "attacker" and r["first_kill"] is False),
    ("defense_recovery", "防守首死后应对", "Recovering from the first death on defense",
     lambda r: r["side"] == "defender" and r["first_kill"] is False),
    ("pistol", "手枪局", "Pistol rounds", lambda r: r["buy"] == "pistol"),
    ("attack", "进攻回合", "Attack rounds", lambda r: r["side"] == "attacker"),
    ("defense", "防守回合", "Defense rounds", lambda r: r["side"] == "defender"),
)


def _examples(group):
    """Start with a loss. Prefer contrasting outcomes on another map, then a third map."""
    remaining, chosen = list(group), []
    while remaining and len(chosen) < 3:
        games = {_game(r) for r in chosen}
        outcomes = {r["won"] for r in chosen}

        def priority(r):
            new_map = _game(r) not in games
            return (len(games) < 2 and new_map, r["won"] not in outcomes, new_map, not r["won"],
                    min(r["score_before"], r["opp_score_before"]), r["round_no"])

        best = max(remaining, key=priority)
        chosen.append(best)
        remaining.remove(best)
        if len(chosen) == 2 and all(_game(r) in {_game(c) for c in chosen}
                                    and r["won"] in {c["won"] for c in chosen} for r in remaining):
            break
    return chosen


def _contrast(topic, group, zh):
    """A descriptive split within the same situation, never a claim of causality."""
    split = defaultdict(list)
    if topic in ("retake", "postplant"):
        for row in group:
            first = next((e for e in row["duels"] if e["elapsed_ms"] > row["plant_ms"]), None)
            if first:
                split[first["ours"]].append(row)
        title = "下包后第一次击杀" if zh else "first kill after plant"
        labels = ("我方先击杀", "对手先击杀") if zh else ("us", "them")
    elif topic.endswith(("_open", "_recovery")):
        for row in group:
            pairs = trade_events(row)
            if not pairs:
                continue
            killer = pairs[0][0]["killer_id"]
            traded = False
            for e, delay in pairs[1:]:
                if e["elapsed_ms"] - pairs[0][0]["elapsed_ms"] > 5000 or e["killer_id"] == killer:
                    break
                if e["victim_id"] == killer:
                    traded = delay is not None
                    break
            split[traded].append(row)
        title = "首杀后补枪" if zh else "opening kill traded"
        labels = ("首杀者被补", "未计补枪") if zh else ("within 5s", "not credited")
    else:
        for row in group:
            if row["first_kill"] is not None:
                split[row["first_kill"]].append(row)
        title = "首杀归属" if zh else "opening kill"
        labels = ("我方首杀", "对手首杀") if zh else ("us", "them")
    if not split[True] or not split[False]:
        return ""
    parts = [f"{label} {sum(r['won'] for r in split[flag])}/{len(split[flag])}"
             for flag, label in zip((True, False), labels)]
    missing = len(group) - len(split[True]) - len(split[False])
    text = ("。按" + title + "分组（我方胜局/局数）" if zh else ". Our wins by " + title + " ") + " · ".join(parts)
    if missing:
        text += f"。未分组 {missing} 局" if zh else f". Unclassified: {missing}"
    return text


def _cases(rows, games, zh):
    """Screen descriptive review opportunities, keeping denominators independent of sampling."""
    candidates = []
    for topic, cn, en, eligible in _TOPICS:
        group = [r for r in rows if eligible(r)]
        if not group:
            continue
        split = defaultdict(list)
        for r in group:
            split[_game(r)].append(r)
        n = len(group)
        wins = sum(r["won"] for r in group)
        losses = n-wins
        title = cn if zh else en
        observation = (f"{title}，我方胜{wins}/{n}，负{losses}/{n}" if zh
                       else f"{title}: we won {wins}/{n}, lost {losses}/{n}")
        if len(games) > 1:
            parts = []
            for i, (key, game) in enumerate(games.items(), 1):
                if key in split:
                    sample = split[key]
                    parts.append(f"#{i} {_name(game[0]['map_name'], zh)} "
                                 f"{sum(r['won'] for r in sample)}/{len(sample)}")
            observation += ("。分图胜局 " if zh else ". Wins by map ") + " · ".join(parts)
        observation += _contrast(topic, group, zh)
        # Prefer repeated, specific problems. A lost numerical advantage has higher
        # review priority than a failed recovery. No estimated win probability.
        general = topic in ("attack", "defense")
        weight = 1 if topic in ("attack_recovery", "defense_recovery", "retake") else 2
        rank = (bool(losses), not general, min(losses, 10)*weight, bool(wins), len(split), n)
        card = dict(topic=topic, title=title, observation=observation)
        candidates.append((rank, len(split), card, group))
    candidates.sort(key=lambda c: c[0], reverse=True)
    if len(games) > 1:
        first = next((i for i, c in enumerate(candidates) if c[1] > 1), None)
        if first is not None:
            candidates.insert(0, candidates.pop(first))
    return [(card, _examples(group)) for _, _, card, group in candidates[:5]]


def _plant(r, zh):
    if r["plant_ms"] is None:
        return "未下包" if zh else "No plant"
    if r["planted"]:
        return "我方下包" if zh else "Team planted"
    return "对手下包" if zh else "Enemy planted"


def _roster(row, enemy):
    people = row["players"] + enemy.get("players", [])
    return {p["player_id"]: p for p in people}


def _state(r, zh):
    side = ("攻" if zh else "ATK") if r["side"] == "attacker" else ("防" if zh else "DEF")
    win = ("胜" if zh else "W") if r["won"] else ("负" if zh else "L")
    return f"{side} {win}"


def _life(events, roster, own):
    """Reconstruct from feed order only. Drop the entire count track on a contradiction."""
    if len(roster) != 10 or len(own) != 5:
        return {}
    alive = set(roster)
    counts = {}
    for e in events:
        k = e["kind"]
        pid = e.get("target_id")
        if k.endswith("killed-player"):
            if pid not in alive or e.get("actor_id") not in roster:
                return {}
            alive.remove(pid)
        elif k.endswith("revived-player"):
            if pid in alive or pid not in roster:
                return {}
            alive.add(pid)
        counts[id(e)] = f"{len(alive & own)}v{len(alive - own)}"
    return counts


def _one_round(scout, row, enemy, zh, add):
    roster = _roster(row, enemy)
    holders = []
    for r, label in [(row, "我" if zh else "Us"), (enemy, "敌" if zh else "Them")]:
        for p in r.get("players", ()):
            if p.get("start_operator"):
                holders.append(label + " " + _person(p["player_id"], None, roster, zh))
    header = _opening(row, zh)
    if holders:
        header += ("，开局持狙 " if zh else ", Op starts ") + ", ".join(holders)
    add(row, 0, header, "start")
    events = []
    if callable(getattr(scout, "replay", None)):
        events = [e for e in scout.replay(row["rid"])["events"] if e["phase"] == "live"]
        events.sort(key=lambda e: (e["seq"], e["event_index"]))
    life = _life(events, roster, {p["player_id"] for p in row["players"]})
    indexed = defaultdict(list)
    for e in events:
        if e["kind"] == "player-killed-player":
            indexed[e["actor_id"], e["target_id"], e["elapsed_ms"]].append(e)
    facts = []
    duel_order = {id(e): i for i, e in enumerate(row.get("duels") or ())}
    for e, delay in trade_events(row) or ():
        matches = indexed[e["killer_id"], e["victim_id"], e["elapsed_ms"]]
        match = matches.pop(0) if matches else None
        index = duel_order[id(e)]
        facts.append((e["elapsed_ms"], _duel(e, delay, index == 0, roster, zh), match, "kill", index))
    if row["plant_ms"] is not None:
        plant = next((e for e in events if e["kind"].endswith("-completed-plantBomb")
                      and e["elapsed_ms"] == row["plant_ms"]), None)
        facts.append((row["plant_ms"], _plant(row, zh), plant, "plant", 0))
    for e in events:
        k = e["kind"]
        if k.endswith("revived-player"):
            label = "复活" if zh else "Revived"
        elif k in ("player-teamkilled-player", "player-selfkilled-player"):
            label = "友伤死亡" if k == "player-teamkilled-player" else "自杀"
            if not zh:
                label = "Friendly-fire death" if k == "player-teamkilled-player" else "Self-kill"
        elif k == "player-completed-defuseBomb":
            label = "完成拆包" if zh else "Defused"
        else:
            continue
        pid = e["actor_id"] if k == "player-completed-defuseBomb" else e["target_id"]
        facts.append((e["elapsed_ms"], f"{label} {_person(pid, None, roster, zh)}", e, None, 0))
    state = _state(row, zh)
    for t, text, event, kind, order in sorted(facts, key=lambda f: (f[0], (f[2] or {}).get("seq", 0),
                                                                 (f[2] or {}).get("event_index", 0))):
        count = life.get(id(event))
        if count:
            text += ("，事后人数我/敌 " if zh else ", alive us/them ") + count
        add(row, t, f"{state} · {text}", kind, order)
    for r, label in ((row, "我方" if zh else "Team"), (enemy, "对手" if zh else "Enemy")):
        combo = _combo(r, zh)
        if combo:
            add(row, combo[0], f"{state} · {label} " + combo[1])
        # Keep a phase-spanning sample near decisions, rather than a dump of the first casts.
        casts = sorted(r.get("casts", ()), key=lambda e: e["elapsed_ms"])
        if not casts:
            continue
        points = [0, row["first_kill_ms"], row["plant_ms"], row["duration_ms"]]
        chosen = {}
        for t in points:
            if t is not None:
                closest = min(casts, key=lambda e: abs(e["elapsed_ms"]-t))
                chosen[id(closest)] = closest
        for e in sorted(chosen.values(), key=lambda x: x["elapsed_ms"]):
            add(row, e["elapsed_ms"], f"{state} · {label} " + _cast(e, zh),
                "cast" if r is row else None, e["elapsed_ms"])
    add(row, row["duration_ms"], f"{state} · {_plant(row, zh)} · " +
        ("回合结束" if zh else "Round ended"), "end")
    return bool(life)


def _round_card(r, enemy, zh):
    pairs = trade_events(r) or []
    text = _opening(r, zh)
    t = r["first_kill_ms"]
    if pairs:
        first = pairs[0][0]
        text += " · " + _duel(first, None, True, _roster(r, enemy), zh)
        for e, delay in pairs[1:]:
            if e["killer_id"] == first["killer_id"]:
                break  # Any later trade belongs to the next victim.
            if e["victim_id"] == first["killer_id"]:
                if delay is not None:
                    who = _text(e.get("killer_name") or e["killer_id"])
                    team = ("对手" if zh else "enemy") if first["ours"] else ("我方" if zh else "our")
                    text += (f"，{team}{who}在{delay/1000:g}秒后补枪" if zh
                             else f", traded by {team} {who} after {delay/1000:g}s")
                break
    else:
        text += " · " + ("无对敌击杀" if zh else "No enemy kills")
    text += " · " + _plant(r, zh)
    if r["plant_ms"] is not None:
        text += f" {r['plant_ms']/1000:g}s"
    return t if t is not None else r["plant_ms"], text


def build_evidence(scout, rid, scope, lang):
    """Create localized, round-addressable evidence independent of the UI filters."""
    if scope not in ("round", "map", "series") or lang not in ("zh", "en"):
        raise ValueError("Invalid coach scope or language")
    anchor = scout.rows[rid]
    zh = lang == "zh"
    rows = _scope(scout, anchor, scope)
    games = defaultdict(list)
    for row in rows:
        games[_game(row)].append(row)
    sid = anchor["series_id"]
    opponents = {(_game(r), r["round_no"]): r for r in scout.by_team.get(anchor["opponent_id"], ())
                 if r["series_id"] == sid and r["opponent_id"] == anchor["team_id"]}
    evidence = {}
    cases = []
    indices = {kind: [] for kind in ("start", "kill", "plant", "end", "cast")}

    def add(r, ms, fact, kind=None, order=0):
        if len(evidence) >= 24 and kind != "end" and scope == "round":
            return
        if len(evidence) >= 25:
            return
        ref = f"E{len(evidence)+1}"
        evidence[ref] = dict(rid=r["rid"], map_name=r["map_name"],
                             round_no=r["round_no"], elapsed_ms=ms, fact=fact)
        if kind:
            indices[kind].append((order, ref))
        return ref

    limits = [
        "装备是开局持有。补枪按5秒内另一队友击杀原击杀者，只计最近死者。人数由事件推算。"
        if zh else "Gear is starting inventory. A teammate killing the killer within 5s trades only the latest death. Alive counts are event-derived.",
        "施法时间相近不证明配合或命中。证据为节选，不能推断意图、视野或落点。"
        if zh else "Nearby casts do not establish coordination or hits. Selected events cannot prove intent, vision or landing spots.",
    ]
    if scope == "round":
        enemy = opponents.get((_game(anchor), anchor["round_no"]), {})
        if not _one_round(scout, anchor, enemy, zh, add):
            limits.append("人数变化无法完整核验。" if zh else "Alive counts could not be verified.")
    else:
        picks = _cases(rows, games, zh)
        selected = {anchor["rid"]: anchor}
        for _, examples in picks:
            for r in examples:
                selected.setdefault(r["rid"], r)
        for game in games.values():
            selected.setdefault(game[-1]["rid"], game[-1])
        refs = {}
        for r in selected.values():
            enemy = opponents.get((_game(r), r["round_no"]), {})
            refs[r["rid"]] = add(r, *_round_card(r, enemy, zh))
        for card, examples in picks:
            cases.append(dict(**card, refs=[refs[r["rid"]] for r in examples]))
        for r in selected.values():
            combo = _combo(r, zh)
            if combo:
                add(r, combo[0], _state(r, zh) + (" · 我方 " if zh else " · Team ") + combo[1])
    if scope == "series":
        excluded = sum(bool(s.get("excluded_reason")) for s in getattr(scout, "info", {}).get("sessions", ())
                       if s["series_id"] == sid)
        if excluded:
            limits.append(f"排除 {excluded} 个异常数据会话，仅统计可核验地图局。" if zh
                          else f"{excluded} invalid feed sessions excluded. Only verified maps counted.")
    events = {kind: [ref for _, ref in sorted(pairs, key=lambda p: p[0])] for kind, pairs in indices.items()}
    return dict(team=anchor["team_name"], opponent=anchor["opponent_name"], series_id=sid,
                maps=len(games), rounds=len(rows), context=_context(rows, games, scope, zh),
                evidence=evidence, limitations=limits, cases=cases, events=events)
