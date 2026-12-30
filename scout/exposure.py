"""Self-scouting. Discover repeatable cues on earlier series, then check a held-out series."""

from collections import defaultdict

from .intelligence import _bounds, _links, _opening, _stamp
from .match_scope import select_match
from .prep import _text
from .service import brief
from .setups import _PLACEABLE
from .tendencies import EARLY_MS, _wilson, complete_opening


def _split(rows, universe):
    """Use whole-series bounds, including unselected maps, opponents and sides."""
    bounds = _bounds(universe)
    dated = [r for r in rows if bounds[r["series_id"]][0] != -float("inf")]
    if dated:
        sid = max(dated, key=_stamp)["series_id"]
        history = [r for r in dated if bounds[r["series_id"]][1] < bounds[sid][0]]
        if history:
            return history, [r for r in dated if r["series_id"] == sid], sid
    # No independent split. Only descriptive frequencies may be displayed.
    return rows, [], None


def _index(rows):
    """Each cue has a denominator shared by its alternatives, and at most one hit per round."""
    eligible, hits = defaultdict(set), defaultdict(set)
    for r in rows:
        rid = r["rid"]
        if r["operators"]:
            for p in r["players"]:
                group = ("operator", p["player_id"])
                eligible[group].add(rid)
                if p["start_operator"]:
                    hits[group, "start"].add(rid)
        windows = [("prep", r["pre"])]
        if complete_opening(r):
            early = [e for e in r["casts"] if e["elapsed_ms"] < EARLY_MS]
            windows.append(("early_full", early))
            for p in r["players"]:
                eligible["opening", p["agent"]].add(rid)
            for e in early:
                group = ("opening", e["agent"])
                if rid in eligible[group]:
                    hits[group, e["ability"]].add(rid)
            ordered = _opening(r)
            if ordered is not None:
                eligible[("tempo",)].add(rid)
                if any(_links(ordered)):
                    hits[("tempo",), "pair"].add(rid)
        for window, events in windows:
            for e in events:
                if (e["ability"] in _PLACEABLE.get(e["agent"], ()) and e["xy"] and
                        e["zone"] and e["zone"] != "未分区"):
                    group = ("setup", window, e["agent"], e["ability"])
                    eligible[group].add(rid)
                    hits[group, e["zone"]].add(rid)
    return eligible, hits


def _describe(group, cue, names):
    if group[0] == "operator":
        name = names[group[1]]
        return (_text("固定持狙人选", "Recurring Operator holder"),
                _text(f"在 {name} 出场且全队背包已知的持狙回合里，检查其开局是否持有冥驹。后续持枪情况未知。",
                      f"When {name} played and complete inventories showed an Operator, "
                      "check whether this player started with one. Later possession is unknown."),
                _text("保持持枪人不变，交替演练两条首轮枪线。让陪练报出预判方向并记录猜中次数。",
                      "Keep the same holder and alternate two opening angles. Have the practice squad "
                      "predict the angle and count correct calls."),
                dict(layer="op", at="0", caster=group[1]))
    if group[0] == "setup":
        _, window, hero, ability = group
        title = _text("准备期布防", "Pre-round setup") if window == "prep" else _text("前 10 秒布防", "First 10s setup")
        return (title,
                _text(f"有具名分区记录的回合中，我们曾从 {cue} 附近释放该技能。实际落点未知。",
                      f"We cast near {cue} in rounds with a named caster zone. The device location is unknown."),
                _text("保持防守目标不变，交替从两个位置布置。让陪练按旧路线清点，复查是否仍能覆盖关键入口。",
                      "Cover the same entrance from two different setups. Have scrim partners clear the old "
                      "route and verify that both setups still cover the entrance."),
                dict(layer="utility", window=window, hero=hero, ability=ability))
    if group[0] == "opening":
        return (_text("固定开局技能", "Recurring opening cast"),
                _text("在该英雄出场且开局记录完整的回合里，我们在前 10 秒交出此技能。",
                      "We used this ability in the first 10s, counting complete openings with this agent."),
                _text("同阵容交替演练立即施放和等接触再交两种开局，记录队友是否有掩护、对手何时转点。",
                      "Keep the lineup and alternate an immediate cast with a contact-triggered cast. "
                      "Track teammate cover and when opponents rotate."),
                dict(layer="utility", window="early_full", hero=group[1], ability=cue))
    return (_text("双人开局节奏", "Paired opening rhythm"),
            _text("在完整开局的前 10 秒内，我方两名选手连续施法，间隔不超过 3 秒。",
                  "In complete openings, two teammates cast consecutively within 3s during the first 10s."),
            _text("保持首个技能不变，第二人交替练习立即跟进和等确认再跟进。复查第二次施法是否过早暴露意图。",
                  "Keep the first cast constant. Alternate an immediate follow-up and one on confirmation. "
                  "Review whether the second cast gives the plan away."),
            dict(layer="utility", window="early_full"))


def _shortlist(rows, eligible, hits):
    # Select and order without consulting any held-out data, including its agent lineup.
    series = {r["rid"]: r["series_id"] for r in rows}

    def rank(key):
        support = len({series[rid] for rid in hits[key]})
        lower, _ = _wilson(len(hits[key]), len(eligible[key[0]]))
        return -lower, -support, key

    ranked = sorted((k for k, ids in hits.items() if len(ids) >= 2), key=rank)
    kinds = {}
    for key in ranked:
        kinds.setdefault(key[0][0], key)
    picked = list(kinds.values())
    return sorted((picked + [k for k in ranked if k not in picked])[:5], key=rank)


def _sample(rows, eligible, hits):
    return dict(n=len(eligible), hits=len(hits),
                rids=[r["rid"] for r in reversed(rows) if r["rid"] in hits],
                counter_rids=[r["rid"] for r in reversed(rows) if r["rid"] in eligible and r["rid"] not in hits])


def _priority(train, test):
    if train["n"] >= 10 and test["n"] >= 5 and all(s["hits"] * 5 >= 3 * s["n"] for s in (train, test)):
        return "high"
    if train["n"] >= 5 and test["n"] >= 3 and all(s["hits"] * 5 >= 2 * s["n"] for s in (train, test)):
        return "medium"
    return "watch"


def exposure(scout, params):
    own, enemy, side = select_match(scout, params, {"composition"})
    composition = params.get("composition")
    options = dict(compositions=sorted({r["composition"] for r in own if r["composition"]}))
    rows = [r for r in own if not composition or r["composition"] == composition]
    history, recent, holdout = _split(rows, scout.universe)
    names = {p["player_id"]: p["player_name"] for r in history for p in r["players"]}
    eligible, hits = _index(history)
    choices = _shortlist(history, eligible, hits)
    occasions, repeats = _index(recent)
    cards = []
    for group, cue in choices:
        train = _sample(history, eligible[group], hits[group, cue])
        test = _sample(recent, occasions[group], repeats[group, cue])
        positive = set(train["rids"] + test["rids"])
        title, finding, action, map_params = _describe(group, cue, names)
        cards.append(dict(kind=group[0], id="-".join((*group, cue)), title=title, finding=finding, action=action,
                          priority=_priority(train, test), map_params=map_params, train=train, test=test,
                          series=len({r["series_id"] for r in rows if r["rid"] in positive}),
                          n=train["n"] + test["n"], hits=len(positive), rids=test["rids"] + train["rids"],
                          counter_rids=test["counter_rids"] + train["counter_rids"]))
    return dict(own_n=len(rows), n=len(enemy), side=side, options=options, holdout=holdout,
                train_n=len(history), test_n=len(recent), excluded_n=len(rows) - len(history) - len(recent),
                series=len({r["series_id"] for r in rows}),
                games=len({(r["series_id"], r["session_no"], r["game_id"]) for r in rows}),
                rounds=[brief(r) for r in reversed(rows)], cards=cards)
