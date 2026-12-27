"""Opening-ability screening for review, never a test of tactical intent."""

from collections import Counter, defaultdict
from math import sqrt

EARLY_MS = 10_000


def complete_opening(row):
    """Shared eligibility for a tendency card and its map drill-down."""
    if (row.get("duration_ms") or 0) < EARLY_MS or row.get("casts") is None:
        return False
    for event in row["casts"]:
        ms = event.get("elapsed_ms")
        if ms is None or ms < 0:
            return False
        if ms < EARLY_MS and (not event.get("agent") or not event.get("ability")):
            return False
    return True


def _wilson(hits, n):
    p, z = hits / n, 1.96
    scale = 1 + z * z / n
    center = (p + z * z / (2 * n)) / scale
    radius = z * sqrt((p * (1 - p) + z * z / (4 * n)) / n) / scale
    return center - radius, center + radius


def _cohorts(rows, wanted=None):
    # Per hero and round, store each opening ability only once.
    groups = defaultdict(dict)
    for row in rows:
        ctx = (row.get("map_name"), row.get("side"), row.get("patch"))
        if not all(ctx) or not row.get("rid"):
            continue
        agents = {p.get("agent") for p in row.get("players") or [] if p.get("agent")}
        if wanted is not None:
            agents = {a for a in agents if (*ctx, a) in wanted}
        if not agents or not complete_opening(row):
            continue
        used = defaultdict(set)
        for e in row["casts"]:
            if e["elapsed_ms"] < EARLY_MS:
                used[e["agent"]].add(e["ability"])
        for agent in agents:
            groups[*ctx, agent][row["rid"]] = (row["team_id"], used[agent])
    return groups


def tendencies(rows, universe):
    """Return up to four stable deviations against non-head-to-head peers."""
    teams = {r.get("team_id") for r in rows}
    if len(teams) != 1 or not all(teams):
        return []
    target = next(iter(teams))
    focal = {k: v for k, v in _cohorts(rows).items() if len(v) >= 10}
    if not focal:
        return []
    peers = _cohorts((r for r in universe if r.get("team_id") and r.get("opponent_id")
                      and target not in (r["team_id"], r["opponent_id"])), focal)
    candidates = []
    for key, control in peers.items():
        map_name, side, patch, agent = key
        ours = focal[key]
        n, m = len(ours), len(control)
        sizes = Counter(team for team, _ in control.values())
        if m < 20 or sum(size >= 5 for size in sizes.values()) < 2:
            continue
        abilities = {a for group in (ours, control) for _, used in group.values() for a in used}
        for ability in sorted(abilities):
            positive = [rid for rid, (_, used) in ours.items() if ability in used]
            hits = len(positive)
            by_team = Counter(t for t, used in control.values() if ability in used)
            peer_hits = sum(by_team.values())
            diff = hits / n - peer_hits / m
            if 100 * abs(hits * m - peer_hits * n) < 15 * n * m:
                continue
            # A single peer must not be responsible for the direction of the difference.
            if any(diff * (hits / n - (peer_hits - by_team[t]) / (m - size)) <= 0
                   for t, size in sizes.items()):
                continue
            lo, hi = _wilson(hits, n)
            pl, ph = _wilson(peer_hits, m)
            margin = max(lo - ph, pl - hi)
            note = (f"{map_name} 同版本同攻防同英雄前10秒 · 排除直接交手 · "
                    f"相差 {diff * 100:+.1f} 个百分点 · 经济与阵容未控制，仅供复查")
            card = dict(agent=agent, ability=ability, side=side, patch=patch, hits=hits, n=n,
                        value=hits / n, peer_hits=peer_hits, peer_n=m, peer_value=peer_hits / m,
                        peer_teams=len(sizes), rids=positive, delta_pp=100 * diff,
                        counter_rids=[rid for rid, (_, used) in ours.items() if ability not in used],
                        peer_rids=list(control), detail=note[:90])
            candidates.append((margin, abs(diff), card))
    candidates.sort(key=lambda x: (-x[0], -x[1], x[2]["agent"], x[2]["ability"],
                                   x[2]["side"], x[2]["patch"], x[2]["detail"]))
    return [card for _, _, card in candidates[:4]]
