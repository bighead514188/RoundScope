"""Evidence selection and barrier-relative timing for replay playlists."""

from copy import deepcopy
from unittest import TestCase

import orjson

from scout.clips import clips
from tests.test_prep import PARAMS, sample, snapshot


class ClipTests(TestCase):
    def setUp(self):
        self.rows = sample("B")
        for i, row in enumerate(self.rows):
            row.update(won=i % 2 == 0, live_start=f"2026-01-01T00:{i:02}:00+00:00")
        self.scout = snapshot(sample("A", 3, side="attacker") + self.rows)

    def report(self, **opts):
        return clips(self.scout, PARAMS | opts)

    def test_selection_and_scope(self):
        before = deepcopy(self.rows)
        result = self.report()
        self.assertEqual(result["card"], result["cards"][0])
        self.assertEqual(result, self.report(card=""))
        self.assertTrue(orjson.dumps(result))
        self.assertEqual(self.rows, before)
        by_id = {r["rid"]: r for r in self.rows}
        for card in result["cards"]:
            report = self.report(card=card["id"])
            items = report["clips"]
            self.assertEqual(report["card"], card)
            self.assertEqual(len(items), min(6, card["n"]))
            self.assertEqual(len({c["rid"] for c in items}), len(items))
            self.assertEqual(report["total_ms"], sum(c["end_ms"] - c["start_ms"] for c in items))
            self.assertGreater(len({by_id[c["rid"]]["series_id"] for c in items}), 1)
            for c in items:
                row = by_id[c["rid"]]
                self.assertEqual(c["live_start"], row["live_start"])
                self.assertEqual(c["won"], row["won"])
                self.assertIn(c["rid"], card["rids" if c["hit"] else "counter_rids"])
                self.assertLess(c["start_ms"], c["end_ms"])
                self.assertLessEqual(c["end_ms"], row["duration_ms"])
                if c["hit"]:
                    self.assertLessEqual(c["start_ms"], c["focus_ms"])
                    self.assertLessEqual(c["focus_ms"], c["end_ms"])
                else:
                    self.assertIsNone(c["focus_ms"])
                    self.assertIsNone(c["point"])
                for key in ("reason", "note"):
                    self.assertEqual(set(c[key]), {"zh", "en"})

    def test_typical_latest_outcomes_and_counter(self):
        for i, r in enumerate(self.rows[:16]):
            r["casts"][0]["elapsed_ms"] = 8000 + i * 100
        items = self.report(card="opening-cypher-spycam")["clips"]
        self.assertEqual(items[0]["focus_ms"], 8800)  # tie for 8750, prefer newer
        self.assertEqual({c["won"] for c in items if c["hit"]}, {True, False})
        self.assertTrue({"B-15", "B-23"} <= {c["rid"] for c in items})
        miss = next(c for c in items if not c["hit"])
        self.assertEqual((miss["start_ms"], miss["end_ms"]), (0, 10000))

    def test_buy_time_and_other_zone(self):
        for r in self.rows:
            r["casts"] = []
        items = self.report(card="setup-prep-cypher-trapwire-A")["clips"]
        self.assertTrue(all(c["phase"] == "buy" and c["start_ms"] < 0 for c in items))
        self.assertEqual(items[0]["focus_ms"], -300)
        self.assertEqual(items[0]["point"]["ability"], "trapwire")
        miss = next(c for c in items if not c["hit"])
        self.assertEqual((miss["end_ms"], miss["focus_ms"], miss["point"]), (0, None, None))

    def test_pair_operator_and_duel(self):
        pair = self.report(card="tempo-pair")["clips"][0]
        self.assertEqual(pair["focus_ms"], 9999)
        self.assertEqual(pair["point"]["name"], "Q")
        self.assertIsNone(pair["point"]["xy"])
        self.assertIn("缺少位置", pair["note"]["zh"])
        op = self.report(card="operator-start")["clips"][0]
        self.assertEqual((op["focus_ms"], op["point"]), (0, None))
        for r in self.rows:
            r["duration_ms"] = 11500
        pistol = self.report(card="economy-pistol")["clips"][0]
        self.assertEqual((pistol["focus_ms"], pistol["end_ms"]), (11000, 11500))
        for r in self.rows:
            r["first_kill_ms"] = None
        self.assertIsNone(self.report(card="economy-pistol")["clips"][0]["focus_ms"])

    def test_empty_and_invalid_card(self):
        report = self.report(patch="missing")
        self.assertEqual((report["card"], report["clips"], report["total_ms"]), (None, [], 0))
        for opts in (dict(card="unknown"), dict(card="operator-start", patch="missing"),
                     dict(card=4), dict(rid="A-2")):
            with self.assertRaises(ValueError):
                self.report(**opts)
