"""Synthetic rounds independent of the GRID archive."""

import unittest

import duckdb

from valprep.build import PACKAGE, insert_batch
from valprep.grid import assist_ids, opening_kit


class MetricsTests(unittest.TestCase):
    def setUp(self):
        self.db = self.enterContext(duckdb.connect())
        self.sql("schema")
        self.db.execute("INSERT INTO settings VALUES (1000, 2000)")

    def sql(self, name):
        self.db.execute((PACKAGE / f"{name}.sql").read_text(encoding="utf8"))

    def load(self, values, events=()):
        for number, value in enumerate(values, 1):
            key = dict(series_id="s", session_no=1, game_id="g", round_no=number)
            players = []
            for team, side in (("a", "attacker"), ("b", "defender")):
                for i in range(5):
                    player = dict(key, team_id=team, side=side, player_id=f"{team}{i}", agent=str(i),
                                  start_money=200, start_loadout=value if i == 0 else 0)
                    items = [{"id": "operator"}, {"id": "classic"}] if team == "b" and i == 2 else []
                    players.append(player | opening_kit({"inventory": {"items": items}}))
            insert_batch(self.db, dict(
                rounds=[dict(key, winner_team_id="a", end_exclusive_ms=2001, duration_ms=2000)],
                round_players=players))
        for i, (kind, actor, target, extra) in enumerate(events):
            event = dict(key, kind="player-" + kind, actor_id=actor, target_id=target,
                         seq=1, event_index=i, elapsed_ms=1234, phase="live", event_id=str(i))
            insert_batch(self.db, {"round_events": [event | extra]})
        self.sql("timeline")
        self.sql("metrics")

    def test_economy_score_and_unknown_first_kill(self):
        self.load([100, 7499, 7500, 14999, 15000, 18999, 19000, None] + [20000] * 5)
        rows = self.db.sql("""
            SELECT buy, score_before, opp_score_before, operators, opp_operators, first_kill
            FROM team_rounds WHERE team_id='a' ORDER BY round_no""").fetchall()
        labels = ["pistol", "eco", "light", "light", "mixed", "mixed", "full", "unknown",
                  "full", "full", "full", "full", "pistol"]
        self.assertEqual(rows, [(buy, i, 0, 0, 1, None) for i, buy in enumerate(labels)])

    def test_live_only_and_feed_order(self):
        self.load([3000], [
            ("pickedUp-item", "a1", "operator", {}),
            ("teamkilled-player", "b1", "b2", {}),
            ("damaged-player", "b3", "a0", {"enemy_damage": 31}),
            ("killed-player", "b1", "a0", {"assist_ids": ["b3"]}),
            ("killed-player", "a1", "b1", {"assist_ids": []}),
            ("revived-player", "a3", "a0", {}),
            ("killed-player", "b3", "a0", {"assist_ids": []}),
            ("completed-plantBomb", "a1", "bomb", {}),
            ("killed-player", "a1", "b3", {"phase": "post"}),
        ])
        self.assertEqual(self.db.sql("""
            SELECT kills, deaths, first_kill, first_kill_event_id, operators, planted, plant_ms,
                   assists, damages FROM team_rounds ORDER BY team_id""").fetchall(), [
            (1, 2, False, "3", 0, True, 1234, 0, 0), (2, 2, True, "3", 1, False, 1234, 1, 31)])
        self.assertEqual(self.db.sql("""
            SELECT player_id, deaths FROM player_rounds WHERE first_death""").fetchall(), [("a0", 2)])

    def test_team_plant_no_player_credit_and_no_double_count(self):
        self.load([20000], [
            ("completed-plantBomb", "a", "bomb", {"kind": "team-completed-plantBomb"}),
            ("completed-plantBomb", "a2", "bomb", {}),
        ])
        self.assertEqual(self.db.sql("""
            SELECT team_id, planted, plant_ms, plant_event_id FROM team_rounds
            ORDER BY team_id""").fetchall(), [("a", True, 1234, "0"), ("b", False, 1234, "0")])
        self.assertEqual(self.db.execute("SELECT count(*) FROM player_rounds WHERE planted").fetchone(), (0,))

    def test_missing_delta_and_inventory(self):
        self.assertIsNone(assist_ids({}, "g"))
        game = {"id": "g", "teams": [{"players": [{"id": "x", "killAssistsGiven": 1}]}]}
        self.assertEqual(assist_ids({"seriesStateDelta": {"games": [game]}}, "g"), ["x"])
        self.assertIsNone(opening_kit({})["start_operator"])
        kit = opening_kit({"inventory": {"items": [
            {"id": "operator", "quantity": 0}, {"id": "bandit"}, {"id": "odin"}]}})
        self.assertEqual((kit["primary_weapon"], kit["sidearm"], kit["start_operator"]),
                         ("odin", "bandit", False))
        self.load([3000], [("damaged-player", "a2", "b1", {}), ("killed-player", "a2", "b1", {})])
        self.assertEqual(self.db.sql("""
            SELECT assists, damages FROM team_rounds WHERE team_id='a'""").fetchall(), [(None, None)])
