"""Opening pair distances on the shared M01 clock, using only valid snapshots."""

_QUERY = """
WITH chosen AS (
    SELECT unnest(?::VARCHAR[]) AS series_id, unnest(?::INTEGER[]) AS session_no,
           unnest(?::VARCHAR[]) AS game_id, unnest(?::INTEGER[]) AS round_no,
           unnest(?::INTEGER[]) AS idx
), samples AS MATERIALIZED (
    SELECT idx, start_ms, player_id, x_cm, y_cm,
           position_status IN ('at_cutoff','carried')
           AND isfinite(x_cm) AND isfinite(y_cm) AS located
    FROM player_slices JOIN chosen USING (series_id, session_no, game_id, round_no)
    WHERE team_id = ? AND start_ms >= 0 AND start_ms < 20000 AND alive
), pairs AS (
    SELECT idx, a.player_id AS p, b.player_id AS q,
           CASE WHEN a.located AND b.located
                THEN sqrt((a.x_cm-b.x_cm)^2 + (a.y_cm-b.y_cm)^2) END AS cm
    FROM samples a JOIN samples b USING (idx, start_ms)
    WHERE a.player_id < b.player_id
)
SELECT p, q, count(*) AS total, count(cm) AS n, count_if(cm <= 1000) AS hits,
       median(cm), coalesce(list(DISTINCT idx ORDER BY idx) FILTER (WHERE cm IS NOT NULL),
                            list(DISTINCT idx ORDER BY idx))
FROM pairs GROUP BY p, q
ORDER BY count(cm)/count(*) DESC, n DESC, p, q LIMIT 10
"""


def spacing(db, rows):
    """Evidence lists located rounds, falling back to joint alive rounds if none located."""
    if not rows or not rows[0].get("team_id"):
        return []
    team = rows[0]["team_id"]
    keys = {}
    names = {}
    for idx, row in enumerate(rows):
        if row.get("team_id") != team:
            return []
        key = tuple(row.get(k) for k in ("series_id", "session_no", "game_id", "round_no"))
        if None in key or not row.get("rid"):
            continue
        keys.setdefault(key, idx)
        for player in row.get("players") or []:
            if player.get("player_name"):
                names[str(player["player_id"])] = player["player_name"]
    if not keys:
        return []
    params = [list(column) for column in zip(*keys)] + [list(keys.values()), team]
    cards = []
    for p, q, total, n, hits, cm, indices in db.execute(_QUERY, params).fetchall():
        coverage = n / total
        detail = (f"前 20 秒同存活切片定位覆盖 {n}/{total} ({coverage:.1%})"
                  + (" · 低覆盖" if coverage < .5 else ""))
        if n:
            detail += f" · 平面直线距 ≤10 米，中位 {cm/100:.1f} 米 · 定位缺失可能偏倚"
        else:
            detail += " · 无同时有效定位，无法判断间距"
        cards.append(dict(label=f"{names.get(p, p)} × {names.get(q, q)}",
                          value=hits/n if n else None, hits=hits or 0, n=n, detail=detail,
                          rids=[rows[i]["rid"] for i in indices or []]))
    return cards
