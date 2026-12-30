"""Out-of-series validation for self-scouted opening signals."""

from copy import deepcopy
from unittest import TestCase

import orjson

from scout.exposure import exposure
from tests.test_prep import PARAMS, sample, snapshot


class ExposureTests(TestCase):
    def setUp(self):
        self.rows = sample("A", hits=24, side="attacker")
        for i, row in enumerate(self.rows):
            row.update(live_start=f"2025-01-0{1 + i // 6}T12:{i:02}:00Z",
                       composition="cypher+omen" if i < 18 else "cypher+omen+jett")
        self.other = sample("B", 2, area="haven")
        for row in self.other:
            row["series_id"] = "different"

    def report(self, **params):
        return exposure(snapshot(self.rows + self.other), PARAMS | params)

    def test_own_scope_and_no_test_leakage(self):
        before = deepcopy(self.rows)
        result = self.report()
        self.assertEqual(self.rows, before)
        self.assertTrue(orjson.dumps(result))
        self.assertEqual((result["own_n"], result["n"], result["side"]), (24, 0, "defender"))
        self.assertTrue(all(r["team_id"] == "A" for r in result["rounds"]))
        self.assertEqual((result["holdout"], result["train_n"], result["test_n"]), ("3", 18, 6))
        cards = result["cards"]
        self.assertEqual({c["kind"] for c in cards}, {"setup", "tempo", "opening", "operator"})
        self.assertEqual(next(c for c in cards if c["kind"] == "opening")["priority"], "high")
        for row in self.rows[-6:]:
            row["casts"] = [dict(row["casts"][-1], ability="new")]
        changed = self.report()["cards"]
        self.assertEqual([(c["id"], c["train"]) for c in cards], [(c["id"], c["train"]) for c in changed])
        for card in changed:
            if card["kind"] == "opening":
                self.assertEqual((card["test"]["n"], card["test"]["hits"], card["priority"]), (6, 0, "watch"))
                self.assertEqual(len(card["counter_rids"]), 6)
            self.assertEqual(card["n"], len(set(card["rids"] + card["counter_rids"])))

    def test_full_series_bounds_and_missing_times(self):
        # One later map outside the selected scope overlaps the start of the held-out series.
        self.rows.append(dict(self.rows[12], map_name="haven", rid="other", live_start="2025-01-04T12:17:50Z"))
        self.rows[0]["live_start"] = None
        report = self.report()
        self.assertEqual((report["train_n"], report["test_n"], report["excluded_n"]), (6, 6, 12))
        for item in report["cards"]:
            self.assertTrue(set(item["train"]["rids"]) <= {r["rid"] for r in self.rows[6:12]})
            self.assertNotEqual(item["priority"], "high")

    def test_per_cue_eligibility(self):
        # Only the pre-round trap has known coordinates, so the setup denominator
        # is independent of complete live openings.
        for row in self.rows:
            for event in row["casts"]:
                event["xy"] = None
        self.rows[-1]["duration_ms"] = 9999
        self.rows[-2]["casts"] = [dict(self.rows[-2]["casts"][-1], elapsed_ms=10000)]
        self.rows[-3]["operators"] = None
        self.rows[-4]["pre"] = [dict(self.rows[-4]["pre"][0], xy=None)]
        selected = {c["kind"]: c["test"] for c in self.report()["cards"]}
        self.assertEqual((selected["opening"]["hits"], selected["opening"]["n"]), (4, 5))
        self.assertEqual((selected["operator"]["hits"], selected["operator"]["n"]), (1, 1))
        self.assertEqual((selected["setup"]["hits"], selected["setup"]["n"]), (5, 5))

    def test_single_series_is_descriptive(self):
        report = self.report(composition="cypher+omen+jett")
        self.assertEqual((report["own_n"], report["test_n"], report["holdout"]), (6, 0, None))
        self.assertEqual(len(report["options"]["compositions"]), 2)
        self.assertTrue(report["cards"])
        self.assertTrue(all(c["priority"] == "watch" for c in report["cards"]))
        self.assertEqual(self.report(composition="unobserved")["cards"], [])
        with self.assertRaises(ValueError):
            self.report(unknown="1")
