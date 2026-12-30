"""Independent synthetic series for the pre-match evidence contract."""

from copy import deepcopy
from types import SimpleNamespace
from unittest import TestCase

import orjson

from scout.prep import prepare
from scout.service import BRIEF
from scout.spatial import group_rows

PARAMS = dict(team="A", opponent="B", map="lotus", side="attacker")


def sample(team, n=24, *, hits=16, area="lotus", side="defender", against="X"):
    rows = []
    for i in range(n):
        p = dict(player_id="p", player_name="P", agent="cypher", start_operator=i % 3 == 0)
        q = dict(player_id="q", player_name="Q", agent="omen", start_operator=False)
        pre = dict(p, ability="trapwire", elapsed_ms=-300, xy=[.3, .7], zone="A" if i < hits else "B",
                   quality="ok")
        spell = dict(q, ability="dark-cover", elapsed_ms=9999, xy=None, zone=None, quality="no_file")
        casts = [dict(pre, ability="spycam", elapsed_ms=9000), spell, spell] if i < hits else []
        rows.append(dict.fromkeys(BRIEF) | dict(
            rid=f"{team}-{i}", series_id=str(i // 6), session_no=1, game_id=str(i // 3),
            team_id=team, side=side, map_name=area, patch="10.06", opponent_id=against,
            players=[p, q], casts=casts, pre=[pre, pre], duration_ms=25000, operators=int(p["start_operator"]),
            buy="pistol" if i % 4 == 0 else "full", first_kill=i < hits, first_kill_ms=11000))
    return rows


def snapshot(rows):
    return SimpleNamespace(universe=rows, by_team=dict(group_rows(rows, "team_id")),
                           info={"maps": {r["map_name"] for r in rows}})


class PreparationTests(TestCase):
    def setUp(self):
        self.rows = sample("A", 3, area="haven", side="attacker") + sample("B")
        self.scout = snapshot(self.rows)

    def test_scope_and_balanced_shortlist(self):
        self.rows.extend(sample("B", 2, side="attacker") + sample("B", 1, area="haven"))
        before = deepcopy(self.rows)
        result = prepare(snapshot(self.rows), PARAMS)
        self.assertEqual((result["n"], result["games"], result["series"], result["own_n"], result["side"]),
                         (24, 8, 4, 0, "defender"))
        self.assertEqual(self.rows, before)
        self.assertTrue(orjson.dumps(result))
        rids = {r["rid"] for r in result["rounds"]}
        self.assertEqual(len(rids), 24)
        cards = result["cards"]
        self.assertEqual(len(cards), 5)
        self.assertEqual({c["kind"] for c in cards}, {"setup", "opening", "tempo", "operator", "economy"})
        for card in cards:
            self.assertEqual(card["hits"], len(set(card["rids"])))
            self.assertEqual(card["hits"] + len(card["counter_rids"]), card["n"])
            self.assertFalse(set(card["rids"]) & set(card["counter_rids"]))
            self.assertTrue(set(card["rids"] + card["counter_rids"]) <= rids)
            for field in ("title", "finding", "action"):
                self.assertEqual(set(card[field]), {"zh", "en"})
        by_kind = {c["kind"]: c for c in cards}
        self.assertEqual(by_kind["operator"]["hits"], 8)
        self.assertEqual(by_kind["economy"]["priority"], "watch")
        self.assertEqual(by_kind["tempo"]["hits"], 16)
        # The latest series contains no hits, despite a high aggregate frequency.
        self.assertEqual(by_kind["opening"]["priority"], "medium")
        fresh = prepare(snapshot(sample("A", 1) + sample("B", hits=20)), PARAMS)
        self.assertEqual(next(c for c in fresh["cards"] if c["kind"] == "opening")["priority"], "high")

    def test_missing_evidence_and_boundary(self):
        rows = self.scout.by_team["B"]
        rows[0]["pre"] = []
        rows[1]["pre"] = [dict(rows[1]["pre"][0], xy=None)]
        rows[2]["pre"] = [dict(rows[2]["pre"][0], zone="未分区")]
        rows[3]["operators"] = None
        rows[4]["duration_ms"] = 9999
        rows[5]["casts"] = [dict(e, elapsed_ms=10000) for e in rows[5]["casts"]]
        for r in rows:
            for e in r["casts"]:
                e["xy"] = None
        by_kind = {c["kind"]: c for c in prepare(self.scout, PARAMS)["cards"]}
        setup = by_kind["setup"]
        self.assertEqual((setup["hits"], setup["n"], setup["map_params"]["window"]), (13, 21, "prep"))
        self.assertEqual((by_kind["operator"]["hits"], by_kind["operator"]["n"]), (7, 23))
        self.assertEqual((by_kind["opening"]["hits"], by_kind["opening"]["n"]), (14, 23))

    def test_peer_scope_and_patch(self):
        for r in self.scout.by_team["B"][-6:]:
            r["patch"] = "10.07"
        controls = sample("C", 10, hits=2) + sample("D", 10, hits=1) + sample("E", 10, against="B")
        result = prepare(snapshot(self.rows + controls), PARAMS)
        opening = next(c for c in result["cards"] if c["kind"] == "opening")
        self.assertEqual((opening["peer_hits"], opening["peer_n"], opening["peer_teams"]), (3, 20, 2))
        self.assertEqual(opening["n"], 18)
        self.assertEqual(opening["map_params"]["patch"], "10.06")
        other = prepare(self.scout, PARAMS | {"patch": "10.07"})
        self.assertEqual(other["n"], 6)
        self.assertTrue(all(c["priority"] == "watch" for c in other["cards"]))

    def test_validation_and_empty(self):
        for override in ({"map": ""}, {"team": "B"}, {"team": "missing"}, {"map": "wrong"},
                         {"side": "both"}, {"extra": ""}, {"patch": "x" * 181}, {"patch": None}):
            with self.subTest(override=override), self.assertRaises(ValueError):
                prepare(self.scout, PARAMS | override)
        for missing in PARAMS:
            with self.assertRaises(ValueError):
                prepare(self.scout, {k: v for k, v in PARAMS.items() if k != missing})
        result = prepare(self.scout, PARAMS | {"map": "haven", "patch": ""})
        self.assertEqual((result["n"], result["own_n"], result["cards"], result["rounds"]), (0, 3, [], []))
