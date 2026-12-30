"""Round-level route proximity with controlled metres, windows and missing observations."""

from copy import deepcopy
from unittest import TestCase
from unittest.mock import patch

import orjson

from scout.routes import evaluate, routes
from scout.spatial import MAPS
from tests.test_prep import PARAMS, sample, snapshot
from tests.test_sniper import tick

PATHS = {"A": [[.2, .5], [.4, .5], [.6, .5]], "B": [[.8, .8], [.8, .9]]}


class RouteTests(TestCase):
    def setUp(self):
        self.rows = sample("B", 4)
        self.scout = snapshot(sample("A", 3, side="attacker") + self.rows)
        for row in self.rows:
            row.update(pre=[], casts=[], op=[], duration_ms=45000)
        self.source = sample("B", 1)[0]["pre"][0]

    def cast(self, xy, ms=1000, **opts):
        return dict(self.source, elapsed_ms=ms, xy=xy, **opts)

    def test_scope_counts_and_overlap(self):
        a, b, c, d = self.rows
        a.update(pre=[self.cast([.4, .5], -1000)] * 3, casts=[self.cast([.4, .5])] * 4,
                 op=[tick(0, xy=[.4, .5]), tick(5, xy=[.39, .5])])
        b.update(casts=[self.cast([.8, .85])], series_id="second")
        c.update(casts=[self.cast(None)], pre=[self.cast([.2, .5], -900, quality="stale")])
        d.update(op=[tick(5, alive=False), tick(10, alive=None), tick(15, quality="stale")])
        before = deepcopy(self.rows)
        data = routes(self.scout, PARAMS)
        self.assertEqual((data["n"], data["eligible"], data["own_n"], data["side"]), (4, 2, 3, "defender"))
        self.assertEqual(data["window"], "opening")
        self.assertEqual(len(data["events"]), 10)
        self.assertEqual({e["rid"] for e in data["events"]}, {"B-0", "B-1"})
        result = evaluate(self.scout, PARAMS, PATHS, 3)
        self.assertTrue(orjson.dumps(result))
        self.assertEqual(before, self.rows)
        first, second = result["results"].values()
        self.assertEqual((first["n"], first["hits"], first["series"]), (2, 1, 1))
        self.assertEqual(first["rids"], ["B-0"])
        self.assertEqual(first["counter_rids"], second["rids"])
        self.assertEqual(second["n"], first["n"])
        self.assertEqual([s["hits"] for s in first["segments"]], [1, 1])
        self.assertEqual([s["zone"] for s in first["segments"]], ["A", "A"])
        self.assertEqual({k: (v["hits"], v["n"]) for k, v in first["layers"].items()},
                         {"utility": (1, 2), "setup": (1, 1), "operator": (1, 1)})

    def test_metric_projection_interior_caps_and_radius(self):
        # Horizontal unit = 100 m, vertical unit = 200 m. Points exactly 3 m away count.
        for r, xy in zip(self.rows, ([.3, .515], [.3, .5151], [.63, .5], [.64, .5])):
            r["casts"] = [self.cast(xy)]
        with patch.dict(MAPS, lotus=dict(transform=[.0001, -.00005, .2, .6], regions=[])):
            self.assertEqual(routes(self.scout, PARAMS)["scale"], [100, 200])
            first, second = evaluate(self.scout, PARAMS, PATHS, 3)["results"].values()
            self.assertEqual(first["rids"], ["B-2", "B-0"])
            self.assertEqual(first["counter_rids"], ["B-3", "B-1"])
            self.assertEqual((first["length_m"], second["length_m"]), (40, 20))
            self.assertEqual(evaluate(self.scout, PARAMS, PATHS, 4)["results"]["A"]["hits"], 4)

    def test_half_open_windows_and_short_round(self):
        self.rows[0].update(pre=[self.cast([.3, .5], -800)],
                            casts=[self.cast([.3, .5], t) for t in (-2, 0, 10000, 20000, 40000)],
                            op=[tick(0), tick(10), tick(20), tick(40)])
        self.rows[3].update(casts=[self.cast([.3, .5], 20100)], op=[tick(20)], duration_ms=19000)
        for window, times in (("early", [0]), ("opening", [0, 10000]), ("middle", [20000])):
            data = routes(self.scout, PARAMS | dict(window=window))
            self.assertEqual([e["t"] for e in data["events"]], [-800] + times + times)
        self.rows[0]["operators"] = None
        self.assertFalse(any(e["kind"] == "operator" for e in routes(self.scout, PARAMS)["events"]))

    def test_empty_is_unobserved_and_filters_are_strict(self):
        result = evaluate(self.scout, PARAMS, {"B": PATHS["B"]}, 15)["results"]
        self.assertEqual(set(result), {"B"})
        self.assertEqual((result["B"]["n"], result["B"]["counter_rids"]), (0, []))
        self.assertEqual(routes(self.scout, PARAMS | dict(patch="empty"))["n"], 0)
        for params in (dict(team="B"), dict(window="end"), dict(side="other"), dict(hero="cypher")):
            with self.assertRaises(ValueError):
                routes(self.scout, PARAMS | params)
        for radius in (True, None, 2, 16, 4.5, "5"):
            with self.assertRaises(ValueError):
                evaluate(self.scout, PARAMS, PATHS, radius)
        for paths in (None, {}, {"C": PATHS["A"]}, {"A": []}, {"A": [[0, 0]]},
                      {"B": [[i / 21, .5] for i in range(21)]}):
            with self.assertRaises(ValueError):
                evaluate(self.scout, PARAMS, paths, 5)
        for bad in ([0, 0], [None, 0], [0, True], [1.01, .1], [-.1, .1], [float("inf"), 1],
                    [1, float("nan")], [0, 1, 2], "xy", None):
            with self.assertRaises(ValueError):
                evaluate(self.scout, PARAMS, {"A": [[0, 0], bad]}, 3)
