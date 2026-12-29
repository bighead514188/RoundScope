"""Descriptive player and team profiles, each with a fixed snapshot-wide reference."""

from bisect import bisect_left, bisect_right
from collections import defaultdict

from .intelligence import trade_events


PLAYER_DETAILS = {
    "kpr": ("kill_round", "multi_kill"),
    "adr": ("damage_pressure", "damage_burst"),
    "opening": ("fast_opening", "opening_win"),
    "apr": ("assist_round", "multi_assist"),
    "survival": ("clean_kill", "clean_win"),
    "trade": ("fast_trade", "trade_win"),
}
TEAM_DETAILS = PLAYER_DETAILS | {"survival": ("deathless_three", "deathless_five")}
KEYS = tuple(PLAYER_DETAILS)
MIN_ROUNDS = 30


def _detail_keys(team):
    details = TEAM_DETAILS if team else PLAYER_DETAILS
    return [key for primary in KEYS for key in (primary, *details[primary])]


def _counts(value, first, second):
    if value is None:
        return None, None, None
    return value, value >= first, value >= second


def _both(a, b):
    return None if a is None or b is None else a and b


def _observations(r, team):
    """A raw count and two indicators per dimension, in _detail_keys order."""
    events = trade_events(r)
    traders, fast = set(), set()
    for e, delay in events or ():
        if e["ours"] and delay is not None:
            traders.add(e["killer_id"])
            if delay <= 2000:
                fast.add(e["killer_id"])

    won = r.get("won")
    for subject in (r,) if team else r["players"]:
        uid = subject["team_id" if team else "player_id"]
        kills = subject["kills"]
        # A null first_kill means nobody made an enemy kill. It counts as an appearance.
        first = bool(subject["first_kill"])
        ms = subject.get("first_kill_ms", r.get("first_kill_ms"))
        early = first and (None if ms is None else 0 <= ms < 10000)
        if team:
            # Count people, not five minus deaths: a revived player can die twice.
            deaths = [p["deaths"] for p in r["players"]]
            survivors = deaths.count(0) if len(deaths) == 5 and None not in deaths else None
            survival = _counts(survivors, 3, 5)
        else:
            alive = None if subject["deaths"] is None else subject["deaths"] == 0
            survival = alive, _both(alive, None if kills is None else kills > 0), _both(alive, won)
        traded = quick = None
        if events is not None:
            traded = bool(traders) if team else uid in traders
            quick = bool(fast) if team else uid in fast
        yield uid, (
            r["rid"],
            *_counts(kills, 4 if team else 1, 5 if team else 2),
            *_counts(subject["damages"], 500 if team else 100, 750 if team else 150),
            first, early, _both(first, won),
            *_counts(subject["assists"], 2 if team else 1, 4 if team else 2),
            *survival,
            traded, quick, _both(traded, won),
        )


def _measures(rows, *, team, evidence):
    keys = _detail_keys(team)
    groups = defaultdict(list)
    for r in rows:
        for uid, sample in _observations(r, team):
            groups[r.get("team_id"), uid].append(sample)
    for (_, uid), samples in groups.items():
        rids, *columns = zip(*samples)
        metrics = {}
        for key, values in zip(keys, columns, strict=True):
            known = [v for v in values if v is not None]
            total = sum(known) if known else None
            item = dict(key=key, total=total, n=len(known), value=total / len(known) if known else None)
            if evidence:
                item["rids"] = [rid for rid, v in zip(rids, values) if v is not None]
                item["hit_rids"] = [rid for rid, v in zip(rids, values) if v]
            metrics[key] = item
        yield uid, metrics


def build_reference(rows, *, team=False):
    """One observation per team or per (team, player), independent of UI filters."""
    groups = [metrics for _, metrics in _measures(rows, team=team, evidence=False)]
    threshold = MIN_ROUNDS if sum(g["kpr"]["n"] >= MIN_ROUNDS for g in groups) >= 2 else 1
    reference = {key: [] for key in _detail_keys(team)}
    for metrics in groups:
        for m in metrics.values():
            if m["n"] >= threshold:
                reference[m["key"]].append(m["value"])
    for values in reference.values():
        values.sort()
    return threshold, reference


def percentile(value, reference):
    """Mid-distribution percentile, ties split equally. Round halves up and cap at 99."""
    n = len(reference)
    if value is None or n < 2:
        return None
    ranks = bisect_left(reference, value) + bisect_right(reference, value)
    return min(99, (100 * ranks + n) // (2 * n))


def _score(items):
    scores = [m["score"] for m in items]
    return None if None in scores else (sum(scores) + len(scores) // 2) // len(scores)


def _profile(measures, baseline, dimensions):
    threshold, reference = baseline
    metrics = []
    for primary, extras in dimensions.items():
        details = [measures[k] for k in (primary, *extras)]
        for d in details:
            values = reference[d["key"]]
            d.update(score=percentile(d["value"], values), reference_n=len(values))
        metric = dict(details[0], details=details, score=_score(details))
        # Omitted arrays inherit the dimension's evidence. Keep explicit empty overrides.
        for d in details:
            for field in ("rids", "hit_rids"):
                if d[field] == metric[field]:
                    del d[field]
        metrics.append(metric)
    return dict(overall=_score(metrics), metrics=metrics, min_rounds=threshold,
                small=any(d["n"] < MIN_ROUNDS for d in measures.values()))


def player_profiles(rows, baseline):
    """One team's selected rounds, grouped by player."""
    return {pid: _profile(measures, baseline, PLAYER_DETAILS)
            for pid, measures in _measures(rows, team=False, evidence=True)}


def team_profile(rows, baseline):
    """One team's selected rounds, measured directly against the team reference."""
    if not rows:
        return None
    (_, measures), = _measures(rows, team=True, evidence=True)
    return _profile(measures, baseline, TEAM_DETAILS)
