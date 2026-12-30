"""Read-only, single-snapshot coaching service. All filters target immutable round records."""

from collections import defaultdict, Counter
from contextlib import closing
from functools import lru_cache
from pathlib import Path

import duckdb

from .analytics import economy, first_casts, players, splits, summary
from .intelligence import analyze
from .player_cards import build_reference, player_profiles, team_profile
from .profiles import operators, review_cards
from .spacing import spacing
from .setups import setups
from .tendencies import tendencies
from .spatial import group_rows, locate, markers, project, spatial, WINDOWS

K = ("series_id", "session_no", "game_id", "round_no")
FIELDS = {"team": "team_id", "map": "map_name", "side": "side", "against": "opponent_id",
          "patch": "patch", "buy": "buy", "series": "series_id", "composition": "composition",
          "weapon": "weapons"}
SLICE_TIMES = (0, 5, 10, 15, 20, 30, 40)
MAP_OPTIONS = {"window", "caster", "hero", "ability", "layer", "at"}
PROFILE_FIELDS = ("id", "name", "n", "agents", "rids", "profile")
BRIEF = (*K, "rid", "team_id", "team_name", "opponent_name", "map_name", "live_start", "patch",
         "score_before", "opp_score_before", "side", "won", "buy", "opp_buy", "first_kill",
         "first_kill_ms", "duration_ms", "plant_ms", "loadout", "opp_loadout", "operators",
         "kills", "deaths", "composition")


def records(db, sql, args=()):
    cur = db.execute(sql, args)
    columns = [c[0] for c in cur.description]
    while chunk := cur.fetchmany(2048):
        for row in chunk:
            yield dict(zip(columns, row))


def key(row):
    return tuple(row[k] for k in K)


def brief(row):
    return {k: row[k] for k in BRIEF}


def matches(r, criteria):
    return all((value in r["weapons"] if k == "weapon" else r[FIELDS[k]] == value)
               for k, value in criteria)


def load_rows(db):
    rows = {}
    lookup = {}
    for r in records(db, "SELECT * FROM team_rounds ORDER BY live_start, team_id"):
        rid = ".".join(map(str, (*key(r), r["team_id"])))
        r.update(rid=rid, live_start=r["live_start"].isoformat(), players=[], casts=[], pre=[], duels=[], op=[])
        rows[rid] = r
        lookup[key(r), r["team_id"]] = r
    people = {}
    for p in records(db, """SELECT * EXCLUDE (first_kill_event_id, plant_event_id, start_inventory)
                            FROM player_rounds ORDER BY player_id"""):
        r = lookup[key(p), p["team_id"]]
        p["player_name"] = p["player_name"] or p["player_id"]
        people[key(p), p["player_id"]] = (p, r)
        r["players"].append({k:v for k,v in p.items() if k not in K})
    for e in records(db, """
        SELECT series_id, session_no, game_id, round_no, actor_id, target_id, elapsed_ms, phase,
               kind, cast_x_cm, cast_y_cm, cast_quality
        FROM round_events WHERE (kind='player-used-ability' AND phase IN ('buy','live'))
            OR (kind='player-killed-player' AND phase='live')
        ORDER BY seq, event_index
    """):
        p, r = people[key(e), e["actor_id"]]
        if e["kind"] == "player-used-ability":
            xy, zone = locate(r["map_name"], e["cast_x_cm"], e["cast_y_cm"])
            r["pre" if e["phase"] == "buy" else "casts"].append(dict(
                player_id=p["player_id"], player_name=p["player_name"], agent=p["agent"],
                ability=e["target_id"], elapsed_ms=e["elapsed_ms"], quality=e["cast_quality"],
                xy=xy, zone=zone))
        else:
            victim, enemy = people[key(e), e["target_id"]]
            duel = dict(killer_id=e["actor_id"], victim_id=e["target_id"],
                        killer_name=p["player_name"], victim_name=victim["player_name"], elapsed_ms=e["elapsed_ms"])
            r["duels"].append(dict(duel, ours=True))
            enemy["duels"].append(dict(duel, ours=False))
    for s in records(db, """
        SELECT s.series_id, s.session_no, s.game_id, s.round_no, s.player_id, s.start_ms,
               s.position_status, s.alive, s.x_cm, s.y_cm
        FROM player_slices s JOIN round_players p USING(series_id,session_no,game_id,round_no,player_id)
        WHERE p.start_operator AND s.start_ms IN (SELECT unnest(?::INTEGER[]))
        ORDER BY s.start_ms
    """, [[t * 1000 for t in SLICE_TIMES]]):
        p, r = people[key(s), s["player_id"]]
        xy, zone = locate(r["map_name"], s["x_cm"], s["y_cm"])
        r["op"].append(dict(player_id=p["player_id"], player_name=p["player_name"], agent=p["agent"],
                            elapsed_ms=s["start_ms"], xy=xy, zone=zone, quality=s["position_status"], alive=s["alive"]))
    for r in rows.values():
        r["weapons"] = {w for p in r["players"] for w in (p["primary_weapon"], p["sidearm"]) if w}
    return rows


def team_catalog(rows):
    result = []
    for tid, team in group_rows(rows, "team_id"):
        maps = []
        for name, group in group_rows(team, "map_name"):
            games = []
            for _, match in group_rows(group, "game_id"):
                r = match[0]
                games.append(dict(series=r["series_id"], opponent=r["opponent_id"], name=r["opponent_name"],
                                  patch=r["patch"], date=r["live_start"][:10], n=len(match),
                                  wins=sum(v["won"] for v in match), composition=r["composition"]))
            maps.append(dict(id=name, n=len(group), weapons=sorted({w for r in group for w in r["weapons"]}),
                             games=sorted(games, key=lambda e: e["date"], reverse=True),
                             wins=sum(r["won"] for r in group)))
        result.append(dict(id=tid, name=team[-1]["team_name"], n=len(team), maps=maps))
    return result


class Scout:
    def __init__(self, path: Path):
        self.db = duckdb.connect(str(path), read_only=True)
        self.db.execute("SET TimeZone='UTC'")
        self.db.execute("SET threads=4")
        self.rows = load_rows(self.db)
        self.universe = list(self.rows.values())
        if not self.rows:
            self.close()
            raise ValueError("数据库内没有通过校验的比赛")
        self.teams = team_catalog(self.universe)
        self.by_team = dict(group_rows(self.universe, "team_id"))
        self._player_reference = build_reference(self.universe)
        self._team_reference = build_reference(self.universe, team=True)
        self.settings = next(records(self.db, "SELECT * FROM settings"))
        self.settings["op_times"] = [t for t in SLICE_TIMES if t * 1000 % self.settings["step_ms"] == 0]
        self.info = dict(teams=self.teams, maps={m:markers(m) for m in {r["map_name"] for r in self.universe}},
                         sessions=list(records(self.db, "SELECT * FROM sessions ORDER BY series_id, session_no")),
                         settings=self.settings, version="1.7.0", start=self.universe[0]["live_start"][:10],
                         end=self.universe[-1]["live_start"][:10],
                         stats=next(records(self.db, """
                         SELECT count(DISTINCT series_id) AS series, count(DISTINCT game_id) AS games,
                                count(*) AS rounds, (SELECT count(*) FROM player_slices) AS slices,
                                (SELECT count(*) FROM casts) AS casts,
                                (SELECT count(cast_x_cm) FROM casts) AS located FROM rounds
                         """)))
        self._report = lru_cache(maxsize=24)(self._compute)
        self._replay = lru_cache(maxsize=32)(self._read_replay)

    def close(self):
        self.db.close()

    def catalog(self):
        return self.info

    def report(self, params):
        if set(params) - FIELDS.keys() - MAP_OPTIONS - {"mode"}:
            raise ValueError("未知筛选项")
        filters = {k:v for k,v in params.items() if v}
        if any(len(v)>180 for v in filters.values()):
            raise ValueError("筛选值过长")
        team = filters.setdefault("team", "79" if "79" in self.by_team else self.teams[0]["id"])
        if team not in self.by_team:
            raise ValueError("未知战队")
        source = self.by_team[team]
        filters.setdefault("map", Counter(r["map_name"] for r in source).most_common(1)[0][0])
        if filters.get("window", "opening") not in WINDOWS or filters.get("at","0") not in set(map(str,SLICE_TIMES)):
            raise ValueError("未知时间窗")
        mode = filters.get("mode", "full")
        if filters.get("layer", "utility") not in ("utility", "op") or mode not in ("full", "spatial", "profiles"):
            raise ValueError("未知分析方式")
        main = tuple((k,filters[k]) for k in FIELDS if k in filters)
        if mode == "profiles":
            if filters.get("layer") != "op" and filters.get("ability") and not filters.get("hero"):
                raise ValueError("筛选技能时请指定英雄")
            return self._report(main, profiles_only=True)
        rows = [r for r in source if matches(r, main)]
        result = spatial(rows, filters, step_ms=self.settings["step_ms"])
        result["setups"] = setups(rows, result)
        if mode == "spatial":
            return result
        return dict(self._report(main), spatial=result)

    def _compute(self, main, *, profiles_only=False):
        args = dict(main)
        rows = [r for r in self.by_team[args["team"]] if matches(r, main)]
        roster = players(rows)
        profiles = player_profiles(rows, self._player_reference)
        for p in roster:
            p["profile"] = profiles[p["id"]]
        result = dict(scope=args, n=len(rows), rounds=[brief(r) for r in reversed(rows)],
                      players=roster, team_profile=team_profile(rows, self._team_reference))
        if profiles_only:
            result["players"] = [{k: p[k] for k in PROFILE_FIELDS} for p in roster]
            return result

        intel = analyze(rows, self.universe)
        intel["tendencies"] = review_cards(tendencies(rows, self.universe), rows)
        with closing(self.db.cursor()) as con:
            intel["spacing"] = spacing(con, rows)
        peer_ids = {rid for card in intel["benchmarks"] + intel["tendencies"] for rid in card["peer_rids"]}
        abilities = sorted({(e["agent"], e["ability"]) for r in rows for e in r["casts"] + r["pre"]})
        return dict(result, games=len({r["game_id"] for r in rows}),
                    series=len({r["series_id"] for r in rows}),
                    peers=[brief(self.rows[rid]) for rid in sorted(peer_ids)],
                    kpis=summary(rows), intelligence=intel,
                    economy=economy(rows), openings=first_casts(rows), skills=abilities, operators=operators(rows),
                    opponents=splits(rows, "opponent_name"), patches=splits(rows, "patch"))

    def replay(self, rid):
        if rid not in self.rows:
            raise KeyError(rid)
        return self._replay(rid)

    def _read_replay(self, rid):
        from .replay_positions import add_estimates

        row = self.rows[rid]
        name = row["map_name"]
        enemy = self.rows[".".join(map(str, (*key(row), row["opponent_id"])))]
        with closing(self.db.cursor()) as con:
            frames = defaultdict(list)
            for p in records(con, """
                SELECT start_ms, player_id, alive, health, x_cm, y_cm, position_status, position_age_ms
                FROM player_slices WHERE (series_id, session_no, game_id, round_no)=(?,?,?,?)
                ORDER BY start_ms, player_id
            """, key(row)):
                p["xy"] = project(name, p.pop("x_cm"), p.pop("y_cm"))
                frames[p.pop("start_ms")].append(p)
            events = list(records(con, """
                SELECT event_id, elapsed_ms, seq, event_index, phase, kind, actor_id, target_id,
                       cast_x_cm, cast_y_cm, cast_quality, enemy_damage, assist_ids
                FROM round_events WHERE (series_id, session_no, game_id, round_no)=(?,?,?,?)
                  AND (kind LIKE 'player-%' OR kind LIKE 'team-%' OR kind = 'round-ended-freezetime')
                ORDER BY elapsed_ms, seq, event_index
            """, key(row)))
            for e in events:
                e["xy"], e["zone"] = locate(name, e.pop("cast_x_cm"), e.pop("cast_y_cm"))
            updates = records(con, """
                SELECT player_id, available_ms, position_ms, x_cm, y_cm, alive
                FROM player_updates WHERE (series_id, session_no, game_id, round_no)=(?,?,?,?)
                ORDER BY available_ms
            """, key(row))
            add_estimates(name, frames, events, updates)
        return dict(round=brief(row), players=row["players"] + enemy["players"], events=events,
                    frames=[dict(t=t,players=ps) for t,ps in frames.items()])
