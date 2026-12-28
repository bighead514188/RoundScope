"""Descriptive player profiles. Current samples share a snapshot-wide reference."""

from bisect import bisect_left, bisect_right
from collections import defaultdict

from .intelligence import trade_events


KEYS = ("kpr", "adr", "opening", "apr", "survival", "trade")
MIN_ROUNDS = 30


def _measures(rows, *, evidence):
    groups = defaultdict(list)
    for r in rows:
        events = trade_events(r)
        traders = {e["killer_id"] for e, delay in events or () if e["ours"] and delay is not None}
        for p in r["players"]:
            pid = p["player_id"]
            # A null first_kill means the round had no enemy kills. It still counts as an appearance.
            groups[r.get("team_id"), pid].append((
                r["rid"], p["kills"], p["damages"], bool(p["first_kill"]), p["assists"],
                None if p["deaths"] is None else p["deaths"] == 0,
                None if events is None else pid in traders,
            ))
    for (_, pid), samples in groups.items():
        rids, *columns = zip(*samples)
        metrics = []
        for key, values in zip(KEYS, columns, strict=True):
            known = [v for v in values if v is not None]
            total = sum(known) if known else None
            item = dict(key=key, total=total, n=len(known), value=total / len(known) if known else None)
            if evidence:
                item["rids"] = [rid for rid, v in zip(rids, values) if v is not None]
                item["hit_rids"] = [rid for rid, v in zip(rids, values) if v]
            metrics.append(item)
        yield pid, metrics


def build_reference(rows):
    """Aggregate each team/player once across all appearances, independent of UI filters."""
    groups = [metrics for _, metrics in _measures(rows, evidence=False)]
    # Tiny demonstration snapshots may have fewer than two eligible players.
    threshold = MIN_ROUNDS if sum(g[0]["n"] >= MIN_ROUNDS for g in groups) >= 2 else 1
    reference = {key: [] for key in KEYS}
    for metrics in groups:
        for m in metrics:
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


def player_profiles(rows, baseline):
    """One team's selected rounds. Never impute missing dimensions in a composite."""
    threshold, reference = baseline
    profiles = {}
    for pid, metrics in _measures(rows, evidence=True):
        for m in metrics:
            values = reference[m["key"]]
            m.update(score=percentile(m["value"], values), reference_n=len(values))
        scores = [m["score"] for m in metrics]
        overall = None if None in scores else (sum(scores) + len(scores) // 2) // len(scores)
        profiles[pid] = dict(overall=overall, metrics=metrics, min_rounds=threshold,
                             small=any(m["n"] < MIN_ROUNDS for m in metrics))
    return profiles
