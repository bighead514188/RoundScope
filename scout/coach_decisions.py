"""Ground the coach's decisions in actual turning points, independently of narration."""

from .intelligence import trade_events


def round_cases(row, pack, lang):
    events = pack["events"]
    evidence = pack["evidence"]
    cases = []
    attack = row["side"] == "attacker"
    plant = row["plant_ms"]
    zh = lang == "zh"

    def tr(cn, en):
        return cn if zh else en

    def add(topic, title, observation, *refs):
        keys = list(dict.fromkeys(key for key in refs if key))
        if keys:
            cases.append(dict(topic=topic, title=title, observation=observation, refs=keys))

    def first(kind):
        return next(iter(events.get(kind, ())), None)

    duels = trade_events(row) or []
    keys = events.get("kill", [])
    duels = duels[:len(keys)]
    if plant is not None and first("plant"):
        later = [i for i, (event, _) in enumerate(duels) if event["elapsed_ms"] > plant]
        follow = ""
        if later:
            event = duels[later[0]][0]
            delta = (event["elapsed_ms"] - plant) / 1000
            who = tr("我方", "we") if event["ours"] else tr("对手", "they")
            follow = tr(f"{delta:g} 秒后，{who}取得下包后的第一次击杀。",
                        f"After the plant, {who} took the first kill {delta:g}s later. ")
        outcome = tr("我方赢下回合。", "We won.") if row["won"] else tr("我方失利。", "We lost.")
        actor = tr("我方", "We") if attack else tr("对方", "They")
        add("postplant" if attack else "retake",
            tr("下包后的接触顺序", "Contact after planting") if attack else tr("回防的第一波接触", "Retake contact"),
            tr(f"{actor}在 {plant/1000:g} 秒下包。", f"{actor} planted at {plant/1000:g}s. ") + follow + outcome,
            first("plant"), keys[later[0]] if later else None, first("end"))
    # Two consecutive opponent kills do not prove a double peek, spacing error or failed trade.
    runs = [(b["elapsed_ms"] - a["elapsed_ms"], i)
            for i, ((a, _), (b, _)) in enumerate(zip(duels, duels[1:]))
            if not a["ours"] and not b["ours"]]
    if runs and 0 <= min(runs)[0] <= 5000:
        gap, i = min(runs)
        start = duels[i][0]["elapsed_ms"]
        phase = tr("本回合", "In this round")
        if plant is not None and start > plant:
            phase = tr("下包后", "After plant")
        elif plant is not None and start + gap < plant:
            phase = tr("下包前", "Before plant")
        add("contact", tr("连续减员的窗口", "Back-to-back losses"),
            tr(f"{phase}，对手从 {start/1000:g} 秒开始，在 {gap/1000:g} 秒内连续拿到两次击杀。",
               f"{phase}, opponents made two consecutive kills {gap/1000:g}s apart starting at {start/1000:g}s."),
            keys[i], keys[i+1])
    if duels:
        opening = duels[0][0]
        ours = opening["ours"]
        phase = "attack" if attack else "defense"
        label = tr("进攻", "Attack") if attack else tr("防守", "Defense")
        title = label + (tr("首杀后的选择", " after the opening kill") if ours
                         else tr("首死后的应对", " after first death"))
        who = tr("我方", "We") if ours else tr("对手", "They")
        text = tr(f"{who}在 {opening['elapsed_ms']/1000:g} 秒拿到首杀。",
                  f"{who} took the opening kill at {opening['elapsed_ms']/1000:g}s. ")
        next_key = None
        if len(duels) > 1:
            next_duel, delay = duels[1]
            gap = (next_duel["elapsed_ms"] - opening["elapsed_ms"]) / 1000
            side = tr("我方", "us") if next_duel["ours"] else tr("对方", "them")
            text += tr(f"下一次击杀由{side}在 {gap:g} 秒后取得。", f"The next kill went to {side} {gap:g}s later.")
            if delay is not None:
                text += tr("符合补枪定义。", " It was a trade.")
            next_key = keys[1]
        if plant is None or opening["elapsed_ms"] < plant:
            add(phase + ("_open" if ours else "_recovery"), title, text, keys[0], next_key)
    if row["buy"] == "full" and row["opp_buy"] in ("light", "eco"):
        add("anti_eco", tr("装备优势局", "Equipment advantage"), evidence[first("start")]["fact"],
            first("start"), first("kill"))
    if first("cast"):
        key = first("cast")
        add("utility", tr("首段技能与接触", "Opening utility"), evidence[key]["fact"], key, first("kill"))
    if not cases:
        add("attack" if attack else "defense", tr("开局资源", "Opening resources"),
            evidence[first("start")]["fact"], first("start"), first("end"))
    return cases
