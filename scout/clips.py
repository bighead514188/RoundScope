"""Deterministic opponent clips, in milliseconds relative to the barrier drop."""

from statistics import median

from .counter import _sources
from .match_scope import select_match
from .prep import _text, prepare
from .tendencies import EARLY_MS


def _clip(row, card, hit):
    prep = card["map_params"].get("window") == "prep"
    phase = "buy" if prep else "live"
    duration = row["duration_ms"]
    if not duration or duration <= 0:
        return None
    point = focus = None
    start, end = 0, min(duration, EARLY_MS)
    if not hit:
        note = _text("未命中该习惯，只显示观察窗口。", "Observation window only. The cue did not occur.")
        if prep:
            # The setup denominator requires a classified cast of this ability elsewhere.
            alt = {k: v for k, v in card.items() if k != "zone"}
            times = [e["elapsed_ms"] for e in _sources(row, alt)
                     if e["xy"] and e["zone"] not in (None, "", "未分区") and e["elapsed_ms"] is not None]
            if not times:
                return None
            start, end = min(times) - 4000, 0
            note = _text("准备期在其他分区施法，观察至屏障落下。",
                         "The cast was in another zone. Watch up to the barrier drop.")
        elif card["kind"] == "economy":
            t = row.get("first_kill_ms")
            if t is not None and 0 <= t <= duration:
                start, end = max(0, t - 4000), min(duration, t + 6000)
                note = _text("手枪局首杀归属相反，观察首杀前后。",
                             "The other side took first blood. Review the exchange.")
    elif card["kind"] == "economy" or card["id"] == "tempo-duel":
        focus = row.get("first_kill_ms")
        note = _text("按首杀时间定位，未标注交火位置。", "First blood time only. No duel location marked.")
    else:
        events = _sources(row, card)
        if card["id"] == "tempo-pair":
            next(events, None)  # The second cast establishes the pair.
        event = next(events, None)
        if event:
            point = dict(t=event["elapsed_ms"], phase=phase, ability=event.get("ability", "operator"),
                         name=event["player_name"], agent=event["agent"], xy=event["xy"],
                         zone=event["zone"], q=event["quality"])
            focus = point["t"]
        if card["kind"] == "operator":
            focus = 0
            note = _text("开局背包记录，后续架点未知。", "Starting inventory only. Later angles are unknown.")
        elif card["id"] == "tempo-pair":
            note = _text("定位到衔接的第二次施法。", "Focus on the second cast in the pair.")
        else:
            note = _text("首次匹配施法，位置仅代表施法者。", "First matching cast. Position denotes the caster only.")
        if not point or not point["xy"]:
            note = _text(note["zh"] + "缺少位置。", note["en"] + " Position unavailable.")
    if hit:
        if focus is None or not (focus <= 0 if prep else 0 <= focus <= duration):
            point = focus = None
            note = _text("缺少有效触发时间，只显示开局观察窗口。",
                         "Trigger time unavailable. Showing the opening window only.")
        else:
            start = focus - 4000 if prep else max(0, focus - 4000)
            end = min(duration, focus + 6000)
    return dict(rid=row["rid"], live_start=row["live_start"], hit=hit, won=row["won"],
                start_ms=start, end_ms=end, focus_ms=focus, phase=phase, point=point, note=note)


def clips(scout, params):
    _, rows, _ = select_match(scout, params, {"card"})
    report = prepare(scout, {k: v for k, v in params.items() if k != "card"})
    key = params.get("card")
    card = next((c for c in report["cards"] if not key or c["id"] == key), None)
    if key and not card:
        raise ValueError("Card unavailable for this scope")
    if not card:
        return dict(report, card=None, clips=[], total_ms=0)

    by_id = {r["rid"]: r for r in rows}
    hits = [c for rid in card["rids"] if (c := _clip(by_id[rid], card, True))]
    misses = [c for rid in card["counter_rids"] if (c := _clip(by_id[rid], card, False))]
    chosen, series = {}, set()

    def add(pool, zh, en):
        for c in pool:
            rid = c["rid"]
            if rid not in chosen and len(chosen) < 6:
                chosen[rid] = dict(c, reason=_text(zh, en))
                series.add(by_id[rid]["series_id"])
                break

    # Both pools are newest first, also breaking ties for typical timing.
    timed = [c for c in hits if c["focus_ms"] is not None]
    if timed:
        center = median(c["focus_ms"] for c in timed)
        add(sorted(timed, key=lambda c: abs(c["focus_ms"] - center)),
            f"最接近命中时间中位数 {center / 1000:g} 秒", f"Closest to median cue time ({center / 1000:g}s)")
    for won, zh, en in ((True, "命中且敌方获胜", "Cue in an opponent win"),
                        (False, "命中且敌方落败", "Cue in an opponent loss")):
        if not any(c["won"] is won for c in chosen.values()):
            add((c for c in hits if c["won"] is won), zh, en)
    add(misses[:1], "最近反例", "Latest counterexample")
    add(hits[:1], "最近命中", "Latest hit")
    for pool, zh, en in ((hits, "命中", "Hit"), (misses, "反例", "Counterexample")):
        for c in pool:
            if by_id[c["rid"]]["series_id"] not in series:
                add([c], "另一系列赛 · " + zh, en + " from another series")
    for c in hits + misses:
        if len(chosen) == 6:
            break
        add([c], "补充近期样本", "Additional recent example")
    selected = list(chosen.values())
    return dict(report, card=card, clips=selected, total_ms=sum(c["end_ms"] - c["start_ms"] for c in selected))
