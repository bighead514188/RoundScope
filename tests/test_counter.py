"""Counterplay choices are bound to the current matchup, with no invented map points."""

from copy import deepcopy
from unittest import TestCase

import orjson

from scout.counter import counter
from tests.test_prep import PARAMS, sample, snapshot


class CounterTests(TestCase):
    def setUp(self):
        self.own = sample("A", 6, side="attacker")
        self.enemy = sample("B")
        for i, row in enumerate(self.own):
            row["composition"] = "jett+sova+omen+sage+raze" if i < 4 else "reyna+viper+skye+sage+raze"

    def report(self, **params):
        return counter(snapshot(self.own + self.enemy), PARAMS | params)

    def test_lineup_and_card_selection(self):
        original = deepcopy(self.enemy)
        result = self.report()
        self.assertEqual(self.enemy, original)
        self.assertTrue(orjson.dumps(result))
        self.assertEqual(result["composition"], self.own[0]["composition"])
        self.assertEqual(result["card"], result["cards"][0])
        self.assertEqual(len(result["plans"]), 2)
        for plan in result["plans"]:
            self.assertEqual(len(plan["steps"]), 3)
            for step in plan["steps"]:
                self.assertEqual(set(step["note"]), {"zh", "en"})
                self.assertIn(step["utility"], {"recon", "smoke", "target"})
        second = self.report(composition=self.own[-1]["composition"])
        self.assertEqual(second["cards"], result["cards"])
        self.assertIn("Skye", second["plans"][0]["steps"][0]["note"]["en"])
        self.assertIn("Viper", second["plans"][0]["steps"][1]["note"]["en"])
        self.assertEqual(self.report(card="", composition=""), result)

    def test_reference_is_a_matching_cast(self):
        for row in self.enemy:
            row["casts"] = [dict(e, xy=None) for e in row["casts"]]
        r = self.report()
        card = next(c for c in r["cards"] if c["kind"] == "setup")
        specific = self.report(card=card["id"])
        point = specific["focus"]
        self.assertIn(point["rid"], card["rids"])
        self.assertEqual((point["zone"], point["t"], point["xy"]), ("A", -300, [.3, .7]))
        self.assertTrue(all(p["steps"][0]["xy"] == point["xy"] for p in specific["plans"]))
        for row in self.enemy:
            row["pre"] = [dict(row["pre"][0], xy=None)]
        with self.assertRaises(ValueError):
            self.report(card=card["id"])

    def test_operator_and_unlocated_plans(self):
        for row in self.enemy:
            row["op"] = [dict(elapsed_ms=0, xy=[.7, .3], zone="C", alive=True, quality="at_cutoff"),
                         dict(elapsed_ms=5000, xy=[.8, .3], zone="B", alive=True, quality="at_cutoff")]
        self.assertEqual(self.report(card="operator-start")["focus"]["zone"], "C")
        for row in self.enemy:
            row["op"][0]["alive"] = False
        for key in ("operator-start", "economy-pistol"):
            result = self.report(card=key)
            self.assertIsNone(result["focus"])
            self.assertTrue(all(s["xy"] is None for plan in result["plans"] for s in plan["steps"]))

    def test_missing_scope_and_invalid_choices(self):
        for change in (dict(card="missing"), dict(composition="other"), dict(injected="1")):
            with self.subTest(change=change), self.assertRaises(ValueError):
                self.report(**change)
        empty = self.report(patch="other")
        self.assertEqual((empty["plans"], empty["card"], empty["focus"]), ([], None, None))
        for row in self.own:
            row["map_name"] = "haven"
        generic = self.report()
        self.assertEqual((generic["composition"], generic["own_n"]), ("", 0))
        self.assertIn("信息位", generic["plans"][0]["steps"][0]["note"]["zh"])
