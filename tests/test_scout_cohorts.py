"""Synthetic regressions for map drill-downs and player profiles."""

from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

from scout.analytics import economy, players
from scout.service import Scout
from scout.spatial import spatial
from scout.tendencies import tendencies
from tests.test_tendencies import sample as openings
from tests.test_timeline import sample, write_stream
from valprep.build import build


class CohortTests(TestCase):
    def test_card_keeps_full_window_and_deduplicates_rounds(self):
        rows = openings("A", 1, n=11)
        rows[-1].update(duration_ms=9999, casts=rows[0]["casts"])
        for row in rows:
            row["players"][0]["player_id"] = "p"
            for event in row["casts"]:
                event.update(player_id="p", player_name="P", xy=None, zone=None, quality="unmatched")
        card, = tendencies(rows, openings("B", 10) + openings("C", 10))
        params = dict(hero=card["agent"], ability=card["ability"])
        full = spatial(rows, dict(params, window="early_full"))
        self.assertEqual((card["hits"], card["n"]), (1, 10))
        self.assertEqual((full["rids"], full["eligible"]), (card["rids"], card["n"]))
        self.assertEqual(len(full["events"]), 2)
        ordinary = spatial(rows, dict(params, window="early"))
        self.assertEqual((len(ordinary["rids"]), ordinary["eligible"]), (2, 11))

    def test_phase_is_not_inferred_from_time(self):
        event = dict(player_id="p", player_name="P", agent="yoru", ability="gatecrash",
                     elapsed_ms=0, xy=None, zone=None, quality="unmatched")
        row = dict(rid="r", players=[dict(player_id="p")], pre=[event], casts=[event])
        for window, phase in [("prep", "buy"), ("early", "live")]:
            point, = spatial([row], dict(window=window))["events"]
            self.assertEqual((point["t"], point["phase"]), (0, phase))

    def test_operator_agents_and_all_opening_weapons(self):
        rows = []
        for i, weapon in enumerate(("vandal", "vandal", "operator", "shorty")):
            p = dict(player_id="p", player_name="P", agent="neon" if i == 2 else "raze",
                     primary_weapon=weapon, sidearm="shorty", start_operator=i == 2,
                     kills=0, deaths=0, assists=0, damages=0, first_kill=None,
                     first_death=None, planted=False, defused=False)
            rows.append(dict(rid=str(i), players=[p], side="defender", loadout=1000, won=False,
                             operators=int(i == 2), first_kill=None, composition="x", buy="eco", opp_buy="full"))
        profile, = players(rows)
        self.assertEqual(profile["op_agents"], [("neon", 1)])
        self.assertEqual(profile["agents"][0], ("raze", 3))
        self.assertEqual(dict(profile["weapons"]), {"shorty": 4, "operator": 1, "vandal": 2})
        self.assertEqual({item["key"]: item["n"] for item in economy(rows)["weapons"]},
                         {"shorty": 1, "operator": 1, "vandal": 2})

    def test_unavailable_operator_tick_is_not_zero_holders(self):
        root = Path(self.enterContext(TemporaryDirectory()))
        for folder in ("val", "meta"):
            (root / folder).mkdir()
        stream = sample()
        teams = stream[3]["events"][0]["seriesState"]["games"][0]["teams"]
        teams[0]["players"][0]["inventory"] = {"items": [{"id": "operator"}]}
        write_stream(root / "val/events_1_grid.jsonl.zst", stream)
        (root / "meta/games.csv").write_text(
            "title,series_id,session,game_id,session_valid,finished,team1_id,team1_score,team2_id,team2_score\n"
            "val,1,1,g,True,True,0,1,1,0\n", encoding="utf-8")
        path = root / "step2.duckdb"
        build(root, ["1"], path, step_ms=2000)
        scout = self.enterContext(closing(Scout(path)))
        self.assertEqual(scout.catalog()["settings"]["op_times"], [0, 10, 20, 30, 40])
        missing = scout.report(dict(team="0", layer="op", mode="spatial", at="5"))
        self.assertFalse(missing["sampled"])
        self.assertIsNone(missing["eligible"])
        self.assertIsNone(missing["located"])
        actual = scout.report(dict(team="0", layer="op", at="10"))["spatial"]
        self.assertTrue(actual["sampled"])
        self.assertEqual([e["t"] for e in actual["events"]], [10000])
        empty = scout.report(dict(team="1", layer="op", at="10"))["spatial"]
        self.assertEqual((empty["sampled"], empty["eligible"], empty["events"]), (True, 1, []))
