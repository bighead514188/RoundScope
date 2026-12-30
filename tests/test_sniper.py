"""Independent synthetic rounds for starting Operators, positions and timing."""

from copy import deepcopy
from types import SimpleNamespace
from unittest import TestCase

import orjson

from scout.service import BRIEF, SLICE_TIMES
from scout.sniper import sniper

FILTERS = dict(team="A", opponent="B", map="lotus", side="attacker")


def tick(t, pid="p", xy=(.5, .5), zone="A", alive=True, quality="at_cutoff"):
    return dict(player_id=pid, elapsed_ms=t * 1000, xy=xy, zone=zone, alive=alive, quality=quality)


def row(i, holders="p", *ticks, **changes):
    players = [dict(player_id=pid, player_name=pid.upper(), agent=hero, start_operator=pid in holders)
               for pid, hero in (("p", "jett"), ("q", "raze"))]
    return dict.fromkeys(BRIEF) | dict(team_id="B", map_name="lotus", patch="10", side="defender",
                                      rid=str(i), series_id="s", session_no=1, game_id="g", round_no=i,
                                      players=players, operators=len(holders), op=ticks,
                                      duration_ms=40000, buy="full") | changes


def report(rows, times=SLICE_TIMES, **params):
    scout = SimpleNamespace(by_team={"A": [], "B": rows}, settings={"op_times": list(times)})
    return sniper(scout, FILTERS | params)


class SniperTests(TestCase):
    def test_rounds_not_ticks_and_endpoints(self):
        rows = [row(1, "pq", tick(0), tick(0, "q"), tick(5), tick(20, zone="B"), tick(40, zone="C")),
                row(2, "p", tick(10, zone="B"), tick(20, zone="B"), duration_ms=19000)]
        before = deepcopy(rows)
        r = report(rows)
        self.assertEqual(rows, before)
        self.assertTrue(orjson.dumps(r))
        self.assertEqual((r["total"], r["located"], r["unknown"], r["eligible"]), (12, 4, 8, 2))
        zone = r["zones"][0]
        self.assertEqual((zone["hits"], zone["n"], zone["events"]), (1, 2, 3))
        self.assertEqual((zone["rids"], zone["counter_rids"]), (["1"], ["2"]))
        self.assertEqual([part["located"] for part in r["periods"]], [4, 1])
        self.assertEqual(report(rows, window="middle")["zones"][0]["zone"], "B")
        self.assertEqual(report(rows, window="40")["zones"][0]["zone"], "C")

    def test_exclude_dead_stale_and_unknown_life(self):
        rows = [row(1, "p", tick(0, alive=False), tick(5, alive=None), tick(10, quality="stale"),
                    tick(15, quality="carried", zone="未分区"))]
        r = report(rows)
        self.assertEqual((r["dead"], r["unknown"], r["located"], r["unclassified"]), (1, 2, 1, 1))
        self.assertEqual([e["xy"] for e in r["events"][:3]], [None] * 3)
        self.assertFalse(r["zones"])
        self.assertFalse(report(rows, times=[0, 10], window="5")["sampled"])
        self.assertFalse(report(rows, times=[0, 10], window="middle")["sampled"])

    def test_inventory_ownership_and_adjacency(self):
        rows = [row(1), row(2, "q"), row(3, "pq"), row(4), row(5, "", buy="eco"),
                row(6, "p", tick(0), operators=None), row(7, "q"), row(9), row(10, "q", game_id="other")]
        r = report(rows)
        self.assertEqual((r["n"], r["known"], r["hits"]), (9, 8, 7))
        self.assertEqual(r["counter_rids"], ["5"])
        self.assertEqual([(o["hits"], o["n"]) for o in r["owners"]], [(4, 8), (4, 8)])
        self.assertEqual((r["switches"]["before"], r["switches"]["after"]), (["1"], ["2"]))
        self.assertEqual(r["switches"]["n"], 1)
        self.assertEqual({e["buy"]: e["hits"] for e in r["economy"]}, {"full": 7, "eco": 0})
        self.assertEqual(report(rows, caster="p", hero="jett")["hits"], 4)
        self.assertEqual(report(rows, caster="p", hero="raze")["known"], 0)
        self.assertEqual(report(rows, buy="eco")["options"], r["options"])
        self.assertFalse(report(rows, buy="eco")["events"])

    def test_spawn_axis_uses_same_player_and_two_valid_positions(self):
        # On Lotus the direction toward attacker spawn is predominantly down on the projected map.
        rows = [row(1, "pq", tick(0), tick(20, xy=(.5, .6)), tick(0, "q"), tick(20, "q", xy=(.5, .4))),
                row(2, "pq", tick(0), tick(20, "q")), row(3, "p", tick(0), tick(20, alive=False)),
                row(4, "p", tick(0), tick(20))]
        m = report(rows)["movement"]
        self.assertEqual((m["n"], m["forward"], m["back"], m["steady"]), (3, 1, 1, 1))
        self.assertEqual(m["steady_rids"], ["4"])
        for params in (dict(window="25"), dict(buy="bogus"), dict(ability="x")):
            with self.assertRaises(ValueError):
                report(rows, **params)
