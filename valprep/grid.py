"""Stream GRID envelopes in feed order. Buffer only normalized records for one session."""

from collections import defaultdict
from compression import zstd
from datetime import datetime
from pathlib import Path

import orjson


PRIMARY = frozenset("stinger spectre bucky judge bulldog guardian phantom vandal "
                    "marshal outlaw operator ares odin".split())
SIDEARMS = frozenset("classic shorty frenzy ghost sheriff bandit".split())


def opening_kit(player):
    items = (player.get("inventory") or {}).get("items")
    if items is None:
        return dict(start_operator=None)
    ids = sorted({item["id"] for item in items if item.get("quantity", 1) > 0})
    primary = PRIMARY.intersection(ids)
    sidearm = SIDEARMS.intersection(ids)
    return dict(start_inventory=ids, start_operator="operator" in ids,
                primary_weapon=next(iter(primary)) if len(primary) == 1 else None,
                sidearm=next(iter(sidearm)) if len(sidearm) == 1 else None)


def assist_ids(event, game_id):
    # An empty list indicates no assist. Missing delta is unknown.
    for game in event.get("seriesStateDelta", {}).get("games", []):
        if game["id"] == game_id and "teams" in game:
            return [p["id"] for team in game["teams"] for p in team.get("players", [])
                    if p.get("killAssistsGiven", 0) > 0]
    return None


def records(path: Path):
    with zstd.open(path) as stream:
        for line in stream:
            yield orjson.loads(line)


def timestamp_ms(value: str) -> int:
    dt = datetime.fromisoformat(value)
    if dt.tzinfo is None:
        raise ValueError("Expected a timestamp with UTC offset")
    return round(dt.timestamp() * 1000)


class Supplements:
    """A GRID event is the counting unit. Unlinked supplemental rows never add casts."""

    def __init__(self, path: Path, sid: str):
        self.links = {}
        self.source = dict(series_id=sid, supplement_present=path.is_file(),
                           supplemental_casts=0, outside_grid=0)
        if not path.is_file():
            return
        for row in records(path):
            if row["series_id"] != sid:
                raise ValueError("Unexpected series in supplement")
            self.source["supplemental_casts"] += 1
            if not row["in_grid"]:
                self.source["outside_grid"] += 1
                continue
            key = row["grid_event_id"]
            if not key or key in self.links:
                raise ValueError(f"Missing or duplicated supplement link: {key}")
            self.links[key] = row

    def annotate(self, event: dict):
        row = self.links.pop(event["event_id"], None)
        if not row:
            event["cast_quality"] = "unmatched" if self.source["supplement_present"] else "no_file"
            return
        if (row["game_id"], row["player_id"], row["ability"], row["occurred_at"]) != (
            event["game_id"], event["actor_id"], event["target_id"], event["occurred_at"]
        ):
            event["cast_quality"] = "mismatch"
            return
        event["cast_quality"] = row["quality"]
        if row["quality"] == "ok":
            pos = row["interpolated"]["position"]
            event.update(cast_x_cm=pos["x"], cast_y_cm=pos["y"], cast_z_cm=pos["z"],
                         frame_after_ms=row["frame_after"]["offset_ms"])


class Round:
    def __init__(self, sid, session_no, event):
        self.round_id = event["target"]["id"]
        self.key = dict(series_id=sid, session_no=session_no, game_id=event["actor"]["id"],
                        round_no=event["target"]["state"]["sequenceNumber"])
        self.roster = {}
        self.state = {}
        self.updates = {}
        self.events = []
        self.start = self.outcome = self.watermark = None
        self.info = dict(self.key)

    def _open(self, game, at, ms):
        self.start = ms
        self.info.update(map_name=game["map"]["name"], patch=game.get("titleVersion", {}).get("name"),
                         live_start=at)
        for team in game["teams"]:
            for p in team["players"]:
                if p.get("participationStatus", "active") != "active":
                    continue
                self.roster[p["id"]] = dict(
                    **self.key, team_id=team["id"], team_name=team.get("name"), side=team["side"],
                    player_id=p["id"], player_name=p.get("name"), agent=p["character"]["id"],
                    start_money=p.get("money"), start_loadout=p.get("loadoutValue"),
                    start_armor=p.get("currentArmor"), **opening_kit(p),
                )

    def _update(self, game, event_id, available_ms, elapsed_ms):
        # Merge only fields that are actually in partial states. A repeated
        # coordinate does not prove a fresh movement sample.
        for team in game.get("teams", []):
            for p in team.get("players", []):
                pid = p["id"]
                if pid not in self.roster:
                    continue
                previous = self.state.get(pid, {})
                state = previous.copy()
                for src, dst in (("alive", "alive"), ("currentHealth", "reported_health"),
                                 ("maxHealth", "max_health"), ("currentArmor", "reported_armor")):
                    if src in p:
                        state[dst] = p[src]
                pos = p.get("position")
                if state.get("alive") is not True or ("position" in p and not pos):
                    state.update(x_cm=None, y_cm=None, position_ms=None, position_event_id=None)
                elif pos and (pos["x"], pos["y"]) != (state.get("x_cm"), state.get("y_cm")):
                    state.update(x_cm=pos["x"], y_cm=pos["y"], position_ms=elapsed_ms,
                                 position_event_id=event_id)
                if pid not in self.state or state != previous:
                    self.state[pid] = state
                    # At equal availability times retain the last update in feed order.
                    self.updates[pid, available_ms] = dict(**self.key, player_id=pid,
                        available_ms=available_ms, event_id=event_id, **state)

    def add(self, envelope, index, event, ms, supplement):
        kind, at = event["type"], envelope["occurredAt"]
        actor, target = event["actor"].get("id"), event["target"].get("id")
        games = event.get("seriesState", {}).get("games", [])
        game = next((g for g in games if g["id"] == self.key["game_id"]), {})
        if kind == "round-ended-freezetime":
            if actor != self.round_id or self.start is not None or not event.get("includesFullState") or not game:
                return "invalid_freeze_boundary"
            self._open(game, at, ms)
        if kind == "team-won-round":
            if target != self.round_id or self.outcome is not None:
                return "invalid_outcome"
            self.outcome = ms
            self.info["winner_team_id"] = actor
        if kind == "game-ended-round" and (actor != self.key["game_id"] or target != self.round_id):
            return "invalid_round_end"

        phase = "buy" if self.start is None else "live" if self.outcome is None else "post"
        self.watermark = max(ms, self.watermark or ms)
        item = dict(**self.key, event_id=event["id"], kind=kind, phase=phase,
                    seq=envelope["sequenceNumber"], event_index=index, occurred_at=at,
                    elapsed_ms=ms, available_ms=self.watermark, actor_id=actor, target_id=target)
        if kind == "player-used-ability":
            supplement.annotate(item)
        elif kind == "player-damaged-player":
            item["enemy_damage"] = event["actor"].get("stateDelta", {}).get("game", {}).get("damageDealt")
        elif kind == "player-killed-player":
            item["assist_ids"] = assist_ids(event, self.key["game_id"])
        self.events.append(item)
        if phase == "live":
            self._update(game, event["id"], self.watermark - self.start, ms - self.start)
        return None

    def finish(self, tables):
        if self.start is None or self.outcome is None or self.outcome <= self.start:
            return "missing_or_invalid_boundary"
        sides = [p["side"] for p in self.roster.values()]
        teams = {p["team_id"] for p in self.roster.values()}
        if (len(sides) != 10 or sides.count("attacker") != 5 or sides.count("defender") != 5
                or len({(p["team_id"], p["side"]) for p in self.roster.values()}) != 2
                or len(teams) != 2 or self.info["winner_team_id"] not in teams):
            return "invalid_roster"
        self.info["duration_ms"] = self.outcome - self.start
        self.info["end_exclusive_ms"] = self.info["duration_ms"]
        for item in self.events:
            item["elapsed_ms"] -= self.start
            item["available_ms"] -= self.start
            if item["phase"] == "live" and not 0 <= item["elapsed_ms"] <= self.info["duration_ms"]:
                return "event_outside_round"
            if item["phase"] == "live" and item["elapsed_ms"] == self.info["duration_ms"]:
                self.info["end_exclusive_ms"] = self.info["duration_ms"] + 1
        tables["rounds"].append(self.info)
        tables["round_players"].extend(self.roster.values())
        tables["player_updates"].extend(self.updates.values())
        tables["round_events"].extend(self.events)
        return None


class Session:
    """Quarantine an entire bad session rather than guessing how to reverse a partial state."""

    def __init__(self, sid, number):
        self.sid, self.number = sid, number
        self.tables = defaultdict(list)
        self.current = None
        self.errors = set()
        self.ids = set()
        self.last_ms = self.valid = None
        self.envelopes = self.events = self.regressions = 0
        self.started = self.ended = False

    def apply(self, envelope, supplement):
        ms = timestamp_ms(envelope["occurredAt"])
        if self.last_ms is not None and ms < self.last_ms:
            self.regressions += 1
        self.last_ms = ms
        self.envelopes += 1
        if envelope["sequenceNumber"] != self.envelopes:
            self.errors.add("sequence_gap")
        for index, event in enumerate(envelope["events"]):
            self.events += 1
            kind = event["type"]
            if event["id"] in self.ids:
                self.errors.add("duplicate_event")
            self.ids.add(event["id"])
            if self.ended:
                self.errors.add("event_after_end")
            if kind == "grid-started-feed" and self.events == 1:
                self.started = True
            if kind == "grid-ended-feed":
                self.ended = True
            if "!" in kind:
                self.errors.add("rollback")
            if "pause" in kind.lower():
                self.errors.add("pause")
            self.valid = event.get("seriesState", {}).get("valid", self.valid)
            if self.errors:
                continue
            if kind == "game-started-round":
                if self.current is not None:
                    self.errors.add("unclosed_round")
                    continue
                self.current = Round(self.sid, self.number, event)
            if self.current is None:
                if kind in {"round-ended-freezetime", "team-won-round", "game-ended-round"}:
                    self.errors.add("unbound_round")
                continue
            error = self.current.add(envelope, index, event, ms, supplement)
            if kind == "game-ended-round":
                error = error or self.current.finish(self.tables)
                self.current = None
            if error:
                self.errors.add(error)

    def finish(self):
        if not self.started or not self.ended or self.current:
            self.errors.add("incomplete_feed")
        if self.valid is not True:
            self.errors.add("invalid_feed")
        if not self.tables["rounds"]:
            self.errors.add("no_rounds")
        if self.errors:
            self.tables.clear()
        self.tables["sessions"].append(dict(
            series_id=self.sid, session_no=self.number, grid_valid=self.valid,
            envelopes=self.envelopes, events=self.events, clock_regressions=self.regressions,
            excluded_reason=",".join(sorted(self.errors)) or None))
        return self.tables


def parse_series(root: Path, sid: str):
    if not sid.isascii() or not sid.isdecimal():
        raise ValueError(f"Invalid series ID: {sid}")
    supplement = Supplements(root / "val-ability-supplements" / f"{sid}.jsonl.zst", sid)
    current = Session(sid, 1)
    for env in records(root / "val" / f"events_{sid}_grid.jsonl.zst"):
        if env["seriesId"] != sid:
            raise ValueError("Feed does not match requested series")
        if current.envelopes and env["events"][0]["type"] == "grid-started-feed":
            yield current.finish()
            current = Session(sid, current.number + 1)
        current.apply(env, supplement)
    yield current.finish()
    yield {"sources": [dict(supplement.source, unused_links=len(supplement.links))]}
