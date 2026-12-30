"""Synthetic placement evidence with repeat casts and incomplete position data."""

from copy import deepcopy
from types import SimpleNamespace
from unittest import TestCase

import orjson

from scout.atlas import atlas
from scout.service import BRIEF

FILTERS = dict(team="A", opponent="B", map="lotus", side="attacker")


def cast(zone, ability="turret", agent="killjoy", pid="p", t=-50, xy=(.25, .5)):
    return dict(zone=zone, xy=xy, elapsed_ms=t, player_id=pid, player_name=pid.upper(),
                agent=agent, ability=ability, quality="ok" if xy else "no_file")


def row(i, *events, **fields):
    return dict.fromkeys(BRIEF) | dict(rid=str(i), series_id=str(i // 2), session_no=1,
                                     game_id=str(i), map_name="lotus", patch="10", team_id="B",
                                     side="defender", casts=[], pre=events) | fields


class AtlasTests(TestCase):
    def setUp(self):
        a = cast("A")
        b = cast("B", "trapwire", "cypher", "q")
        rows = [row(0, a, a, b, b), row(1, a, cast("C"), b), row(2, a, b), row(3, cast("C"), b),
                row(4, cast("A", xy=None), b), row(5, cast("未分区")), row(6, cast("A", "smoke", "omen"))]
        self.scout = SimpleNamespace(by_team={"A": [row(7, team_id="A", side="attacker")], "B": rows})

    def test_round_denominators(self):
        before = deepcopy(self.scout.by_team)
        result = atlas(self.scout, FILTERS)
        self.assertTrue(orjson.dumps(result))
        self.assertEqual(self.scout.by_team, before)
        self.assertEqual((result["n"], result["own_n"], result["side"], result["eligible"]), (7, 1, "defender", 5))
        self.assertEqual((result["total"], result["unknown"], result["unclassified"]), (14, 1, 1))
        zone = next(z for z in result["zones"] if z["zone"] == "A")
        self.assertEqual((zone["hits"], zone["n"], zone["events"], zone["series"]), (3, 5, 4, 2))
        self.assertEqual(zone["counter_rids"], ["4", "3"])
        spot = next(s for s in result["hotspots"] if s["zone"] == "A")
        self.assertEqual((spot["hits"], spot["n"], spot["counter_rids"]), (3, 4, ["3"]))
        self.assertEqual(len(result["combos"]), 2)
        combo = result["combos"][0]
        self.assertEqual((combo["a"]["zone"], combo["b"]["zone"]), ("B", "A"))
        self.assertEqual((combo["rids"], combo["counter_rids"]), (["2", "1", "0"], ["3"]))
        self.assertEqual((combo["hits"], combo["n"]), (3, 4))

    def test_options_independent_of_skill_filters(self):
        result = atlas(self.scout, FILTERS)
        for criteria in (dict(hero="killjoy"), dict(ability="turret"), dict(caster="p")):
            subset = atlas(self.scout, FILTERS | criteria)
            self.assertEqual(subset["options"], result["options"])
            self.assertEqual(subset["eligible"], 4)
            self.assertTrue(all(e["player_id"] == "p" for e in subset["events"]))
            self.assertFalse(subset["combos"])
        empty = atlas(self.scout, FILTERS | dict(hero="cypher", caster="p"))
        self.assertEqual((empty["events"], empty["eligible"], empty["zones"]), ([], 0, []))

    def test_phase_and_exclusive_upper_bounds(self):
        self.scout.by_team["B"] = [row(0, cast("C", t=0), casts=[
            cast("A", t=t) for t in (0, 9999, 10000, 19999, 20000)])]
        for window, count in (("prep", 1), ("early", 2), ("opening", 4), ("round", 5)):
            result = atlas(self.scout, FILTERS | {"window": window})
            self.assertEqual((result["total"], result["eligible"]), (count, 1))
            self.assertFalse(result["hotspots"])
            self.assertEqual(result["events"][0]["phase"], "buy" if window == "prep" else "live")

    def test_scope_and_validation(self):
        for bad in (dict(window="late"), dict(hero="omen"), dict(ability="smoke"), dict(layer="op"),
                    dict(hero="cypher", ability="turret"), dict(team="B"), dict(caster="x"*181)):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                atlas(self.scout, FILTERS | bad)
        for change in (dict(side="defender"), dict(map="haven"), dict(patch="11")):
            result = atlas(self.scout, FILTERS | change)
            self.assertEqual((result["n"], result["total"], result["combos"]), (0, 0, []))
