"""Build external prompts from typed observations, never from display or replay text."""

from collections import defaultdict

from .coach_evidence import _TOPICS, _contrast, _game, _names, _scope, _stats
from .intelligence import trade_events
from .spatial import MAPS


_ELIGIBLE = {topic: eligible for topic, _, _, eligible in _TOPICS}
_GEAR = {"full": "全装", "mixed": "混装", "light": "轻装", "eco": "节省", "pistol": "手枪"}


def _time(ms, zh):
    # Preserve the tactical window without sending the exact event timestamp.
    if type(ms) is not int or not 0 <= ms <= 300_000:
        return "时间未知" if zh else "time unknown"
    start = ms // 5000 * 5
    return f"{start}–{start + 5}" + ("秒" if zh else "s")


def _label(token, zh):
    # Unknown tokens may contain arbitrary source text. Never use a raw fallback.
    if token not in _names():
        return "未知" if zh else "unknown"
    return _names()[token] if zh else token.replace("-", " ").title()


def _situation(row, zh):
    def gear(key):
        value = row.get(key)
        if value not in _GEAR:
            return "未知" if zh else "unknown"
        return _GEAR[value] if zh else value

    side = {"attacker": "进攻" if zh else "ATK", "defender": "防守" if zh else "DEF"}
    result = ("胜" if zh else "win") if row["won"] else ("负" if zh else "loss")
    return f"{side.get(row['side'], '?')} {result} · {gear('buy')} / {gear('opp_buy')}"


def _kill(event, delay, first, zh):
    actor = ("我方" if zh else "us") if event["ours"] else ("对手" if zh else "them")
    action = ("首杀" if zh else "first kill") if first else ("击杀" if zh else "kill")
    text = f"{_time(event['elapsed_ms'], zh)} {actor} {action}"
    if delay is not None:
        text += "（5秒内补枪）" if zh else " (trade within 5s)"
    return text


def _plant(row, zh):
    if row["plant_ms"] is None:
        return "未下包" if zh else "no plant"
    actor = ("我方" if zh else "we") if row["planted"] else ("对手" if zh else "they")
    return _time(row["plant_ms"], zh) + " " + actor + ("下包" if zh else " planted")


def _round_samples(row, cases, pack, zh):
    # Local reference keys identify the relevant duels, even with simultaneous kills.
    keys = pack["events"]
    facts = {}
    for i, (ref, (event, delay)) in enumerate(zip(keys["kill"], trade_events(row) or ())):
        facts[ref] = _kill(event, delay, i == 0, zh)
    for ref in keys["plant"]:
        facts[ref] = _plant(row, zh)
    for ref in keys["cast"]:
        ms = pack["evidence"][ref]["elapsed_ms"]
        cast = next((c for c in row["casts"] if c["elapsed_ms"] == ms), None)
        if cast:
            facts[ref] = " ".join((_time(ms, zh), "我方" if zh else "our",
                                    _label(cast.get("agent"), zh), _label(cast.get("ability"), zh)))
    result = {}
    for key, case in cases.items():
        observed = _situation(row, zh)
        if case["topic"] == "contact":
            observed += " · 对手5秒内连续击杀" if zh else " · consecutive enemy kills within 5s"
        refs = [facts[r] for r in case["refs"] if r in facts]
        result[key] = dict(observed=observed, examples=refs)
    return result


def external_context(scout, rid, scope, lang, cases, pack):
    """Return only case-local facts. IDs, scores, player names and exact times stay local."""
    zh = lang == "zh"
    anchor = scout.rows[rid]
    rows = _scope(scout, anchor, scope)
    games = defaultdict(list)
    for row in rows:
        games[_game(row)].append(row)
    labels = {}
    for i, (game, group) in enumerate(games.items(), 1):
        name = group[0]["map_name"]
        labels[game] = _label(name, zh) if name in MAPS else (f"地图{i}" if zh else f"Map {i}")
    order = "装备按我方/对手。时间为区间。" if zh else "Gear: us/them. Times are windows."
    if scope == "round":
        aggregate = " · ".join((order, labels[_game(anchor)], _situation(anchor, zh), _plant(anchor, zh)))
        return aggregate, _round_samples(anchor, cases, pack, zh)

    lines = [order, "攻防按胜局/回合统计，—表示无样本。" if zh else "ATK/DEF: wins/rounds. Dash = no sample."]
    for game, group in games.items():
        lines.append(labels[game] + " · " + _stats(group, zh))
    by_id = {r["rid"]: r for r in rows}
    samples = {}
    for key, case in cases.items():
        eligible = _ELIGIBLE[case["topic"]]
        group = [r for r in rows if eligible(r)]
        counts = []
        for game, game_rows in games.items():
            subset = [r for r in game_rows if eligible(r)]
            if subset:
                counts.append(f"{labels[game]} {sum(bool(r['won']) for r in subset)}/{len(subset)}")
        observed = ("我方胜局/局数 " if zh else "Our wins/rounds ") + " · ".join(counts)
        observed += _contrast(case["topic"], group, zh)
        examples = []
        for ref in case["refs"]:
            row = by_id[pack["evidence"][ref]["rid"]]
            facts = [labels[_game(row)], _situation(row, zh), _plant(row, zh)]
            for i, (event, delay) in enumerate((trade_events(row) or ())[:2]):
                facts.append(_kill(event, delay, i == 0, zh))
            examples.append(" · ".join(facts))
        samples[key] = dict(observed=observed, examples=examples)
    return "\n".join(lines), samples
