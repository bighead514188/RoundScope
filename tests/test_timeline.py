"""All fixtures are synthetic, including the supplement and the score index."""

import csv
import unittest
from compression import zstd
from datetime import datetime, timedelta, timezone
from pathlib import Path
from tempfile import TemporaryDirectory

import duckdb
import orjson

from valprep.build import build


def timestamp(ms):
    dt = datetime(2025, 1, 1, tzinfo=timezone.utc) + timedelta(milliseconds=ms)
    return dt.isoformat(timespec="milliseconds")


def roster():
    return [
        dict(id=str(team), name=f"team-{team}", side=side, players=[
            dict(id=f"p{team}{i}", alive=True, character={"id": f"a{i}"},
                 position=dict(x=i, y=i), currentHealth=100, maxHealth=100)
            for i in range(5)])
        for team, side in enumerate(("defender", "attacker"))
    ]


def sample():
    stream = []

    def add(ms, kind, actor="p00", target="smoke", teams=None, **changes):
        seq = len(stream) + 1
        if changes:
            teams = [{"id": "0", "players": [dict(id="p00", **changes)]}]
        game = dict(id="g", map={"name": "test"}, teams=teams or [])
        event = dict(id=str(seq), type=kind, actor=dict(id=actor),
                     target=dict(id=target, state=dict(sequenceNumber=1)),
                     seriesState=dict(valid=True, games=[game]),
                     includesFullState=kind == "round-ended-freezetime")
        stream.append(dict(seriesId="1", sequenceNumber=seq, events=[event], occurredAt=timestamp(ms)))

    add(-5000, "grid-started-feed")
    add(-4000, "game-started-round", "g", "r")
    add(-100, "player-used-ability")
    add(0, "round-ended-freezetime", "r", "freeze", teams=roster())
    add(1100, "player-damaged-player", currentHealth=75, position=dict(x=10, y=10))
    add(900, "player-completed-captureUltimateOrb", position=dict(x=12, y=10))
    add(3000, "player-killed-player", "p10", "p00", alive=False, currentHealth=0)
    add(4000, "player-revived-player", "p01", "p00", alive=True, currentHealth=100)
    add(5000, "player-used-ability", position=dict(x=50, y=0))
    add(9999, "player-used-ability", position=dict(x=50, y=0))
    add(10000, "player-used-ability", position=dict(x=60, y=0))
    add(20000, "player-killed-player", "p00", "p11")
    add(20000, "team-won-round", "0", "r")
    add(20001, "player-used-ability")
    add(23000, "game-ended-round", "g", "r")
    add(24000, "grid-ended-feed")
    return stream


def write_stream(path, rows):
    path.write_bytes(zstd.compress(b"".join(orjson.dumps(r) + b"\n" for r in rows)))


class TimelineTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(TemporaryDirectory()))
        for folder in ("val", "meta", "val-ability-supplements"):
            (self.root / folder).mkdir()
        self.feed = self.root / "val/events_1_grid.jsonl.zst"
        self.supp = self.root / "val-ability-supplements/1.jsonl.zst"
        self.dbfile = self.root / "test.duckdb"
        write_stream(self.feed, sample())
        self.index = self.root / "meta/games.csv"
        with self.index.open("w", newline="") as f:
            writer = csv.writer(f)
            writer.writerow("title series_id session game_id session_valid finished team1_id team1_score team2_id team2_score".split())
            writer.writerow(["val", "1", 1, "g", True, True, "0", 1, "1", 0])

    def load(self, **options):
        build(self.root, ["1"], self.dbfile, **options)
        return self.enterContext(duckdb.connect(str(self.dbfile), read_only=True))

    def test_state_availability_death_revive_and_staleness(self):
        db = self.load()
        ticks = db.execute("""
            SELECT start_ms, alive, health, x_cm, position_status
            FROM player_slices WHERE player_id='p00'
            ORDER BY start_ms
        """).fetchall()
        self.assertEqual(len(ticks), 21)
        self.assertEqual(ticks[1], (1000, True, 100, 0, "carried"))
        self.assertEqual(ticks[2], (2000, True, 75, 12, "carried"))
        self.assertEqual(ticks[3], (3000, False, 0, None, "dead"))
        self.assertEqual(ticks[4], (4000, True, 100, None, "unknown"))
        self.assertEqual(ticks[7][3], 50)
        self.assertEqual(ticks[8][-2:], (None, "stale"))
        self.assertEqual(ticks[10][3], 60)
        self.assertEqual(db.execute("SELECT clock_regressions FROM sessions").fetchone(), (1,))
        self.assertEqual(db.execute("SELECT count(*) FROM team_slices").fetchone(), (42,))

    def test_half_open_windows_and_terminal_event(self):
        db = self.load(step_ms=3000)
        rows = db.execute("""
            SELECT from_ms, cast_count, hit, located_casts FROM opening_windows('a0','smoke',10000,2)
            WHERE side='defender' ORDER BY from_ms
        """).fetchall()
        self.assertEqual(rows, [(0, 2, True, 0), (10000, 1, True, 0)])
        self.assertEqual(db.execute("SELECT count(*) FROM casts WHERE cast_quality='no_file'").fetchone(), (5,))
        self.assertEqual(db.execute("SELECT start_ms FROM live_events WHERE elapsed_ms=20000").fetchall(), [(18000,)])
        self.assertEqual(db.execute("SELECT count(*) FROM opening_windows('a0','smoke',10000,3)").fetchone(), (0,))

    def test_supplement_quality_and_later_frame(self):
        row = dict(series_id="1", in_grid=True, grid_event_id="10", game_id="g",
                   player_id="p00", ability="smoke", occurred_at=timestamp(9999), quality="ok",
                   interpolated={"position": dict(x=123, y=4, z=5)}, frame_after={"offset_ms": 250})
        write_stream(self.supp, [row, dict(row, in_grid=False, grid_event_id=None),
                                dict(row, grid_event_id="11", occurred_at=timestamp(10000), quality="gap_exceeded")])
        db = self.load()
        self.assertEqual(db.execute("""
            SELECT event_id, cast_x_cm, cast_position_available_ms FROM casts
            WHERE event_id IN ('10','11') ORDER BY event_id
        """).fetchall(), [("10", 123, 10249), ("11", None, None)])
        self.assertEqual(db.execute("SELECT outside_grid,unused_links FROM sources").fetchone(), (1, 0))
        self.assertEqual(db.execute("SELECT count(*) FROM casts").fetchone(), (5,))

    def test_second_session_and_rollback_are_isolated(self):
        rollback = sample()
        rollback[-2]["events"][0]["type"] = "game-!started-round"
        write_stream(self.feed, sample() + rollback)
        db = self.load()
        rows = db.execute("SELECT session_no,excluded_reason FROM sessions ORDER BY 1").fetchall()
        self.assertEqual(rows[0], (1, None))
        self.assertIn("rollback", rows[1][1])
        self.assertEqual(db.execute("SELECT count(*) FROM rounds").fetchone(), (1,))

    def test_same_envelope_uses_last_event_and_masks_impossible_health(self):
        stream = sample()
        events = stream[10]["events"]
        events.append(dict(events[0], id="another", type="player-damaged-player",
                           seriesState={"games": [{"id": "g", "teams": [{"id": "0",
                               "players": [dict(id="p00", currentHealth=-10, position=dict(x=62, y=0))]}]}]}))
        write_stream(self.feed, stream)
        db = self.load()
        self.assertEqual(db.execute("""
            SELECT x_cm, health, alive, state_event_id FROM player_slices
            WHERE player_id='p00' AND start_ms=10000
        """).fetchone(), (62, None, True, "another"))

    def test_failed_rebuild_preserves_snapshot(self):
        build(self.root, ["1"], self.dbfile)
        original = self.dbfile.read_bytes()
        for mutation in ("score", "truncated", "duplicate"):
            with self.subTest(mutation=mutation):
                stream = sample()
                if mutation == "score":
                    stream[12]["events"][0]["actor"]["id"] = "1"
                elif mutation == "truncated":
                    stream.pop()
                else:
                    stream[8]["events"][0]["id"] = "4"
                write_stream(self.feed, stream)
                with self.assertRaises(ValueError):
                    build(self.root, ["1"], self.dbfile)
                self.assertEqual(self.dbfile.read_bytes(), original)
