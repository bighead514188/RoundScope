"""M04–M06. Pure functions over ordered team-round evidence."""

from collections import Counter, defaultdict
from datetime import datetime
from statistics import mean, median


def _card(label, rows, hits=None, *, value=None, detail="", n=None):
    n = len(rows) if n is None else n
    if hits is not None and n:
        value = hits / n
    return dict(label=label, value=value, n=n, hits=hits,
                detail=detail + (" · 样本少" if n < 10 else ""),
                rids=list(dict.fromkeys(r["rid"] for r in rows)))


def _ordered(row, key, *required):
    events = row.get(key)
    if events is None or any(e.get("elapsed_ms") is None or e["elapsed_ms"] < 0
                             or any(e.get(k) is None for k in required) for e in events):
        return None
    return sorted(events, key=lambda e: e["elapsed_ms"])  # stable feed order on ties


def trade_events(row):
    """Pair each ordered kill with its trade delay, if any. Invalid feeds return None."""
    events = _ordered(row, "duels", "killer_id", "victim_id", "ours")
    if events is None:
        return None
    # One return kill credits only the most recent outstanding victim.
    last = {}
    result = []
    for e in events:
        prior = last.pop(e["victim_id"], None)
        delay = None
        if prior and prior["ours"] != e["ours"] and prior["victim_id"] != e["killer_id"]:
            elapsed = e["elapsed_ms"] - prior["elapsed_ms"]
            if elapsed <= 5000:
                delay = elapsed
        result.append((e, delay))
        last[e["killer_id"]] = e
    return result


def _trades(rows):
    chances = {True: [], False: []}
    delays = defaultdict(list)
    for row in rows:
        for e, delay in trade_events(row) or ():
            ours = e["ours"]
            chances[not ours].append(row)
            if delay is not None:
                delays[ours].append(delay)
    result = []
    for ours, label, unit in [(True, "我方 5 秒补枪", "我方被击杀"),
                              (False, "对手 5 秒补枪", "我方击杀")]:
        if chances[ours]:
            d = delays[ours]
            text = f"分母为{unit}次数，同一击杀只补最近一人"
            if d:
                text += f" · 成功间隔中位 {median(d) / 1000:.2f} 秒"
            result.append(_card(label, chances[ours], len(d), detail=text))
    return result


def _opening(row):
    events = _ordered(row, "casts", "player_id")
    if events is None:
        return None
    return [e for e in events if e["elapsed_ms"] < 10000]


def _links(events):
    for a, b in zip(events, events[1:]):
        delay = b["elapsed_ms"] - a["elapsed_ms"]
        if a["player_id"] != b["player_id"] and delay <= 3000:
            yield a, b, delay


def _patterns(rows, openings):
    names = {}
    present, pairs, sequences = defaultdict(list), defaultdict(list), defaultdict(list)
    for row in rows:
        events = openings[row["rid"]]
        for player in row.get("players") or []:
            pid = player.get("player_id")
            if pid is not None:
                present[pid].append(row)
        seen = set()
        for a, b, delay in _links(events):
            pair = (a["player_id"], b["player_id"])
            if pair not in seen:
                pairs[pair].append((row, delay))
                seen.add(pair)
                for e in (a, b):
                    names[e["player_id"]] = e.get("player_name") or str(e["player_id"])
        if len(events) >= 2 and all(e.get("agent") and e.get("ability") for e in events[:2]):
            prefix = " → ".join(f"{e['agent']}·{e['ability']}" for e in events[:2])
            sequences[prefix].append(row)
    result = []
    for (a, b), samples in sorted(pairs.items(), key=lambda p: -len(p[1]))[:6]:
        shared = {r["rid"] for r in present[a]} & {r["rid"] for r in present[b]}
        if any(r["rid"] not in shared for r, _ in samples):
            continue
        lag = median(t for _, t in samples) / 1000
        result.append(_card(f"{names[a]} → {names[b]}", [r for r, _ in samples],
                            len(samples), n=len(shared),
                            detail=f"同场回合中开局相邻施法 ≤3 秒 · 首次间隔中位 {lag:.2f} 秒"))
    prefixes = []
    for label, support in sorted(sequences.items(), key=lambda p: -len(p[1]))[:6]:
        if len(support) < 2:
            break
        games = len({r.get("series_id") for r in support})
        card = _card(label, support, len(support), n=len(rows),
                     detail=f"前 10 秒首两次施法 · {games} 场系列赛 · 分母含未施法回合")
        matching = set(card["rids"])
        card["counter_rids"] = [r["rid"] for r in rows if r["rid"] not in matching]
        prefixes.append(card)
    return result, prefixes


def _stamp(r):
    try:
        dt = datetime.fromisoformat(r["live_start"])
        return dt.timestamp() if dt.tzinfo else None
    except (KeyError, ValueError, TypeError):
        return None


def _bounds(universe):
    bounds = {}
    for r in universe:
        sid, start, duration = r.get("series_id"), _stamp(r), r.get("duration_ms")
        if start is None or not duration or duration < 0 or not sid:
            bounds[sid] = (-float("inf"), float("inf"))
            continue
        lo, hi = bounds.get(sid, (start, start))
        bounds[sid] = min(start, lo), max(start + duration / 1000, hi)
    return bounds


def _context(r):
    return tuple(r.get(k) for k in ("map_name", "side", "patch", "buy"))


def _predict(rows, bounds, linked):
    # Use only freeze-end covariates. Keep every map of the held-out series out of training.
    data = [r for r in rows if None not in _context(r) and r.get("series_id") in bounds
            and bounds[r["series_id"]][0] != -float("inf")]
    if not data:
        return []
    latest = max(data, key=_stamp)
    context = _context(latest)
    current = [r for r in data if _context(r) == context]
    total = sum(linked[r["rid"]] for r in data)
    estimate = (total + 1) / (len(data) + 2)
    successes = sum(linked[r["rid"]] for r in current)
    prob = (successes + 8 * estimate) / (len(current) + 8)
    sid = latest["series_id"]
    train = [r for r in data if bounds[r["series_id"]][1] < bounds[sid][0]]
    summary = f"{' / '.join(map(str, context))} · 命中 {successes}/{len(current)}，向筛选总体平滑"
    if not train:
        summary += " · 缺独立历史系列赛，未验证"
    result = [_card("同条件下一回合开局衔接估计", current, value=prob, detail=summary)]
    result[0]["prior_rids"] = [r["rid"] for r in data]
    if not train:
        return result
    test = [r for r in data if r["series_id"] == sid]
    counts = Counter(map(_context, train))
    hits = Counter(_context(r) for r in train if linked[r["rid"]])
    base = (sum(hits.values()) + 1) / (len(train) + 2)

    def score(r):
        k = _context(r)
        return (hits[k] + 8 * base) / (counts[k] + 8)

    note = f"历史 {len(train)} 回合，留出系列赛 {sid} · 越低越好"
    for label, fn in [("条件模型 Brier", score), ("历史基线 Brier", lambda r: base)]:
        loss = mean((fn(r) - linked[r["rid"]]) ** 2 for r in test)
        result.append(_card(label, test, value=loss, detail=note))
        result[-1]["train_rids"] = [r["rid"] for r in train]
    return result


def _changes(rows, universe, linked, bounds):
    def key(r):
        return (r.get("series_id"), r.get("session_no"), r.get("game_id"), r.get("team_id"))

    previous = {(key(r), r.get("round_no")): r for r in universe}
    groups = defaultdict(list)
    for r in rows:
        if not r.get("round_no") or None in key(r):
            continue
        p = previous.get((key(r), r["round_no"] - 1))
        if p and p.get("won") is not None and p.get("side") == r.get("side"):
            groups[p["won"]].append(r)
    result = []
    for won, label in [(False, "输后开局衔接"), (True, "赢后开局衔接")]:
        group = groups[won]
        if group:
            result.append(_card(label, group, sum(linked[r["rid"]] for r in group),
                                detail="同图同攻防紧邻上一回合 · 经济变化也可能影响结果"))
    by_series = defaultdict(list)
    for r in rows:
        if bounds.get(r.get("series_id"), (-float("inf"),))[0] > -float("inf"):
            by_series[r["series_id"]].append(r)
    if len(by_series) >= 2:
        for sid in sorted(by_series, key=lambda s: bounds[s][0], reverse=True)[:4]:
            group = by_series[sid]
            result.append(_card(f"对 {group[0].get('opponent_name') or sid} 的开局衔接",
                                group, sum(linked[r["rid"]] for r in group),
                                detail=f"系列赛 {sid} · 最近在前，阵容与对手未控制"))
    return result


def _benchmarks(rows, universe, team):
    groups = defaultdict(list)
    for r in rows:
        if None not in _context(r):
            groups[_context(r)].append(r)
    peers = defaultdict(list)
    for r in universe:
        if not r.get("team_id") or team in (r["team_id"], r.get("opponent_id")) or _context(r) not in groups:
            continue
        events = _opening(r)
        if events is not None:
            peers[_context(r)].append((r, any(_links(events))))
    return groups, peers


def analyze(rows, universe):
    """One focal team. All values are proportions or Brier losses in [0,1]."""
    out = {k: [] for k in ("metrics", "pairs", "sequences", "prediction", "adaptation", "benchmarks")}
    rows = list({r["rid"]: r for r in rows if r.get("rid")}.values())
    teams = {r.get("team_id") for r in rows}
    if len(teams) != 1 or None in teams:
        return out
    out["metrics"] = _trades(rows)
    openings = {r["rid"]: _opening(r) for r in rows}
    eligible = [r for r in rows if openings[r["rid"]] is not None]
    if not eligible:
        return out
    linked = {r["rid"]: any(_links(openings[r["rid"]])) for r in eligible}
    out["metrics"].append(_card("开局双人衔接", eligible, sum(linked.values()),
                                detail="前 10 秒相邻两次我方施法，选手不同，间隔 ≤3 秒"))
    out["pairs"], out["sequences"] = _patterns(eligible, openings)
    bounds = _bounds(universe)
    out["prediction"] = _predict(eligible, bounds, linked)
    out["adaptation"] = _changes(eligible, universe, linked, bounds)
    groups, peers = _benchmarks(eligible, universe, next(iter(teams)))
    for k in sorted(peers, key=lambda k: -len(groups[k]))[:6]:
        focal = groups[k]
        hits = sum(linked[r["rid"]] for r in focal)
        other = peers[k]
        count = sum(y for _, y in other)
        size = len({r["team_id"] for r, _ in other})
        rate = count / len(other)
        note = (f"其他 {size} 队开局衔接 {count}/{len(other)} ({rate:.1%}) · "
                f"本队差值 {(hits / len(focal) - rate) * 100:+.1f} 个百分点 · 赛区与阵容未控制")
        if size < 3 or len(other) < 10:
            note += " · 对照少"
        card = _card(" / ".join(map(str, k)), focal, hits, detail=note)
        card["peer_rids"] = [r["rid"] for r, _ in other if r.get("rid")]
        out["benchmarks"].append(card)
    return out
