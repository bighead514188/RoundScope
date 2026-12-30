"""Two editable counterplay drills tied to a current, server-selected evidence card."""

from collections import Counter

from .intelligence import _links, _opening
from .match_scope import select_match
from .prep import _text, prepare


def _sources(row, card):
    params = card["map_params"]
    if card["kind"] == "operator":
        yield from (e for e in row.get("op", ()) if e["elapsed_ms"] == 0 and e.get("alive") is True
                    and e["quality"] in ("at_cutoff", "carried"))
    elif card["id"] == "tempo-pair":
        for first, second, _ in _links(_opening(row)):
            yield first
            yield second
    elif card["kind"] in ("opening", "setup"):
        events = row["pre"] if params["window"] == "prep" else _opening(row) or ()
        for e in events:
            if (e["agent"] == params["hero"] and e["ability"] == params["ability"]
                    and ("zone" not in card or e["zone"] == card["zone"])):
                yield e


def _focus(rows, card):
    """One observed example per matching round. No projected routes or impact points."""
    by_id = {r["rid"]: r for r in rows}
    samples = []
    for rid in card["rids"]:
        for e in _sources(by_id[rid], card):
            xy = e["xy"]
            if not xy or len(xy) != 2 or not all(0 <= v <= 1 for v in xy):
                continue
            if card["kind"] != "operator" and e["quality"] != "ok":
                continue
            samples.append(dict(xy=xy, zone=e["zone"] or "未分区", rid=rid, t=e["elapsed_ms"]))
            break
    if not samples:
        return None
    zones = Counter(s["zone"] for s in samples if s["zone"] != "未分区")
    if not zones:
        return samples[0]
    zone = zones.most_common(1)[0][0]
    return next(s for s in samples if s["zone"] == zone)


def _role(lineup, choices, fallback):
    for agent, name in choices.items():
        if agent in lineup:
            return _text(name, agent.title())
    return fallback


def _step(title, note, utility="target", xy=None):
    return dict(title=title, note=note, utility=utility, xy=xy)


def _cue(card):
    if card["kind"] == "setup":
        return (_text("排查装置", "Check for devices"),
                _text("先确认装置再清除。历史标记只表示施法者位置，需逐角检查入口。",
                      "Confirm the device before clearing it. The marker only shows a past caster position. "
                      "Check the entrance angle by angle."),
                _text("让首位在掩体边缘试探装置，第二人观察是否有人借机反拉。",
                      "Probe for the device from cover while the second player watches for a swing."))
    if card["kind"] == "operator":
        return (_text("限制远线", "Deny the long angle"),
                _text("听到狙声或确认长枪后先断远线。开局持枪位置不能确定开镜方向。",
                      "Deny the long angle on a confirmed rifle or shot. Starting positions do not reveal aim."),
                _text("留一人从掩体后观察狙击手是否换位，其他人避开同一条长线。",
                      "Leave one player in cover to watch for a reposition. Keep others off the same long line."))
    if card["kind"] == "opening":
        skill = card["map_params"]["ability"].replace("-", " ").title()
        at = card["median_ms"] / 1000
        return (_text("读首轮技能", "Read the first cast"),
                _text(f"在命中回合，{skill} 首次释放的中位时间约为开局后 {at:.1f} 秒。看到技能再核实跟进人数。",
                      f"Median first {skill} at {at:.1f}s in matching rounds. Confirm follow-up numbers on the cast."),
                _text(f"等对方交出 {skill}，再用小组接触判断是否有人跟进。只见技能时不追。",
                      f"Wait for {skill}. Probe in pairs for a follow-up. Do not chase on the cast alone."))
    if card["id"] == "tempo-pair":
        return (_text("拆开两波技能", "Separate two casts"),
                _text("第一轮技能出现时先贴掩体，三秒内再有另一名对手施法就报第二次接触。",
                      "Tuck on the first cast. Call the second cue if another opponent casts within three seconds."),
                _text("只让一人试探首轮技能，另一人等第二次施法结束后再接管该枪线。",
                      "Let one player draw the first cast. The partner takes the angle after the second cast ends."))
    if card["kind"] == "economy":
        return (_text("手枪局接触", "Pistol contact"),
                _text("手枪局优先确认近角和补枪距离，第一人不独自追残血。",
                      "On pistols check close angles and trading distance. Do not chase a wounded opponent alone."),
                _text("手枪局只给一个短探信号，第二人守住敌方追击路线。",
                      "Show one quick peek on pistols. The partner holds the chase route."))
    return (_text("控制首次交火", "Control first contact"),
            _text("前 10 秒只试探一条枪线，先报人数再接枪。",
                  "Probe one angle in the first 10s. Call numbers before taking the fight."),
            _text("开局前 10 秒让出首条枪线，等对方越过掩体再报接触。",
                  "Give up the first angle for 10s. Call contact when opponents cross cover."))


def _plans(card, composition, focus, attacking):
    lineup = composition.split("+")
    scout = _role(lineup, {"sova": "猎枭", "fade": "黑梦", "skye": "斯凯", "gekko": "盖可"},
                  _text("信息位", "The scout"))
    cover = _role(lineup, {"omen": "幽影", "brimstone": "炼狱", "astra": "星礈", "clove": "暮蝶",
                           "viper": "蝰蛇", "harbor": "海神"}, None)
    lead = _role(lineup, {"jett": "捷风", "raze": "雷兹", "neon": "霓虹", "phoenix": "不死鸟",
                          "iso": "壹决", "yoru": "夜露", "reyna": "芮娜", "waylay": "幻棱"},
                 _text("首位", "The lead"))
    cue, read, wait = _cue(card)
    xy = focus["xy"] if focus else None
    reference = (_text(f"优先复核 {focus['zone']} 附近。", f"Review the area near {focus['zone']} first.")
                 if focus and focus["zone"] != "未分区" else _text("", ""))
    probe = _text(f"{scout['zh']}负责确认。{reference['zh']}{read['zh']}",
                  f"{scout['en']} checks first. {reference['en']} {read['en']}".replace("  ", " "))
    block = (_text(f"{cover['zh']}有烟时封住第二条枪线。", f"{cover['en']} blocks the second angle if smoke is available.")
             if cover else _text("第二人先架住侧线。", "The second player holds the flank."))
    pair = _text(f"{block['zh']}搭档报能补枪后，{lead['zh']}才探到下一处掩体。",
                 f"{block['en']} {lead['en']} peeks to the next cover only on a trade-ready call.")
    regroup = (_text("若包手落后或有人被隔断，立刻退回集结，确认剩余时间后再决定换点。",
                     "If the carrier trails or anyone is isolated, regroup and check the clock before rotating.")
               if attacking else
               _text("若交叉火力被切断，收回第二线等支援。未确认多人进点前，弱侧留人。",
                     "If the crossfire breaks, fall back and wait for help. Keep the far anchor until multiple entries."))
    alternative = (_text(f"确认对方增援后，{lead['zh']}与包手改走另一条已清路线，信息位断后。",
                         f"On confirmed reinforcements, {lead['en']} takes the carrier down a cleared alternate route. "
                         "The scout covers behind.")
                   if attacking else
                   _text(f"只在确认多人越线后让{lead['zh']}补位，另一侧留人观察转点。",
                         f"Send {lead['en']} to help only on multiple confirmed entries. Leave a watcher on the far side."))
    return [
        dict(title=_text("主动确认，双人接触", "Confirm and contest in pairs"), steps=[
            _step(cue, probe, "recon", xy),
            _step(_text("交叉掩护", "Cover the approach"), pair, "smoke" if cover else "target"),
            _step(_text("失去掩护就撤", "Break off on lost cover"), regroup),
        ]),
        dict(title=_text("延迟接触，保留第二路线", "Delay and keep a second route"), steps=[
            _step(_text("诱出反应", "Draw a response"), wait, "target", xy),
            _step(_text("确认后再转移", "Shift on confirmation"), alternative),
            _step(_text("取消条件", "Abort condition"),
                  _text("若另一侧有接触或队友失联，取消转移，退到最近的双人掩护位并重报人数。",
                        "On opposite-side contact or a lost teammate call, cancel the shift. Fall back to paired cover "
                        "and recount.")),
        ]),
    ]


def counter(scout, params):
    own, rows, _ = select_match(scout, params, {"card", "composition"})
    report = prepare(scout, {k: v for k, v in params.items() if k not in ("card", "composition")})
    counts = Counter(r["composition"] for r in own if r["composition"])
    compositions = sorted(counts, key=lambda c: (-counts[c], c))
    composition = params.get("composition") or next(iter(compositions), "")
    if composition and composition not in counts:
        raise ValueError("Lineup unavailable for this scope")
    selected = params.get("card")
    card = next((c for c in report["cards"] if not selected or c["id"] == selected), None)
    if selected and not card:
        raise ValueError("Card unavailable for this scope")
    focus = _focus(rows, card) if card else None
    plans = _plans(card, composition, focus, params["side"] == "attacker") if card else []
    return dict(report, compositions=compositions, composition=composition, card=card, focus=focus, plans=plans)
