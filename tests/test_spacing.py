"""Synthetic snapshots of simultaneous, stale and missing positions."""

from unittest import TestCase

import duckdb

from scout.spacing import spacing


class SpacingTests(TestCase):
    def setUp(self):
        self.db = duckdb.connect()
        self.addCleanup(self.db.close)
        self.db.execute("""
            CREATE TABLE player_slices(series_id VARCHAR, session_no INTEGER,
               game_id VARCHAR, round_no INTEGER, team_id VARCHAR, start_ms BIGINT,
               player_id VARCHAR, alive BOOLEAN, position_status VARCHAR, x_cm DOUBLE, y_cm DOUBLE)
        """)
        self.row = dict(team_id="t", series_id="s", session_no=1, game_id="g", round_no=1,
                        rid="r", players=[dict(player_id=p, player_name=p.upper()) for p in "ab"])

    def point(self, player, ms, x, y, alive=True, status="at_cutoff", rnd=1):
        self.db.execute("INSERT INTO player_slices VALUES ('s', 1, 'g', ?, 't', ?, ?, ?, ?, ?, ?)",
                        [rnd, ms, player, alive, status, x, y])

    def test_distance_and_window(self):
        for ms in [0, 1000, 2000, 3000, 4000, 20000]:
            self.point("a", ms, 0, 0)
        self.point("b", 0, 600, 800, status="carried")
        self.point("b", 1000, -1200, 0)
        self.point("b", 2000, 0, 0, status="stale")
        self.point("b", 3000, 0, 0, alive=False)
        self.point("b", 4000, None, 0)
        self.point("b", 20000, 0, 0)
        self.point("b", 4000, 0, 0, rnd=2)
        card, = spacing(self.db, [self.row, self.row])
        self.assertEqual((card["value"], card["hits"], card["n"]), (.5, 1, 2))
        self.assertEqual(card["label"], "A × B")
        self.assertEqual(card["rids"], ["r"])
        self.assertIn("2/4", card["detail"])
        self.assertIn("11.0 米", card["detail"])

    def test_no_location_and_order(self):
        for p in "abc":
            self.point(p, 0, 0 if p != "b" else None, 0)
        first, second, last = spacing(self.db, [self.row])
        self.assertEqual(first["value"], 1)
        for card in (second, last):
            self.assertIsNone(card["value"])
            self.assertEqual((card["n"], card["hits"]), (0, 0))
            self.assertIn("低覆盖", card["detail"])
            self.assertEqual(card["rids"], ["r"])

    def test_no_common_tick(self):
        self.point("a", 0, 0, 0)
        self.point("b", 1000, 0, 0)
        self.assertEqual(spacing(self.db, [self.row]), [])
        self.assertEqual(spacing(self.db, []), [])
