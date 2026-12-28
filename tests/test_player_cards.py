"""Synthetic tests for the player-card and radar data contract."""
from contextlib import closing
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

from scout.intelligence import analyze
from scout.player_cards import build_reference, percentile, player_profiles
from scout.service import Scout
from tests.test_intelligence import duel, sample
from tests.test_timeline import sample as feed, write_stream
from valprep.build import build


def round_row(rid, *, team="A", pid="p", duels=(), **stats):
    p = dict(player_id=pid, kills=0, damages=0, first_kill=None, assists=0, deaths=0)
    return sample(str(rid), team_id=team, duels=duels, players=[p | stats])


class PlayerCardTests(TestCase):
    def test_report_joins_each_card_to_the_right_player_and_perspective(self):
        root = Path(self.enterContext(TemporaryDirectory()))
        for folder in ("val", "meta"):
            (root / folder).mkdir()
        write_stream(root / "val/events_1_grid.jsonl.zst", feed())
        (root / "meta/games.csv").write_text(
            "title,series_id,session,game_id,session_valid,finished,team1_id,team1_score,team2_id,team2_score\n"
            "val,1,1,g,True,True,0,1,1,0\n", encoding="utf-8")
        db = root / "test.duckdb"
        build(root, ["1"], db)
        scout = self.enterContext(closing(Scout(db)))
        for team in ("0", "1"):
            report = scout.report({"team": team})
            rid = report["rounds"][0]["rid"]
            self.assertEqual(len(report["players"]), 5)
            for player in report["players"]:
                profile = player["profile"]
                self.assertTrue(profile["small"])
                self.assertIsNone(profile["overall"])  # The synthetic feed omits assists.
                kills, _, first, assists, survival, _ = profile["metrics"]
                self.assertEqual(kills["total"], player["kills"])
                self.assertEqual(kills["reference_n"], 10)
                self.assertEqual(first["hit_rids"], [rid] if player["id"] == "p10" else [])
                self.assertEqual(assists["rids"], [])
                self.assertEqual(survival["value"], int(player["id"] not in ("p00", "p11")))

    def test_midpoint_ties_rounding_and_bounds(self):
        self.assertEqual(percentile(1, [1, 1, 1]), 50)
        self.assertEqual(percentile(1, [0, 1, 1, 2]), 50)
        self.assertEqual(percentile(0, [0, 1, 2, 3]), 13)
        self.assertEqual(percentile(0, [1, 2]), 0)
        self.assertEqual(percentile(3, [1, 2]), 99)
        self.assertIsNone(percentile(1, [1]))
        self.assertIsNone(percentile(None, [1, 2]))

    def test_filtered_appearances_use_fixed_player_team_reference(self):
        rows = [round_row(i, team="A", kills=int(i < 15)) for i in range(30)]
        # One player on another team is a separate profile. Unequal exposure has equal weight.
        rows += [round_row(i, team="B", kills=2) for i in range(30, 100)]
        rows += [round_row(i, team="C", kills=4) for i in range(100, 129)]
        before = deepcopy(rows)
        baseline = build_reference(rows)
        self.assertEqual(baseline[0], 30)
        self.assertEqual(baseline[1]["kpr"], [0.5, 2])
        full = player_profiles(rows[:30], baseline)["p"]
        self.assertFalse(full["small"])
        self.assertEqual(full["metrics"][0]["score"], 25)
        self.assertEqual(full["overall"], 46)
        partial = player_profiles(rows[:4], baseline)["p"]
        self.assertTrue(partial["small"])
        self.assertEqual(partial["metrics"][0]["score"], 50)
        self.assertEqual(partial["metrics"][0]["reference_n"], 2)
        self.assertEqual(partial["metrics"][0]["rids"], ["0", "1", "2", "3"])
        self.assertEqual(player_profiles([], baseline), {})
        self.assertEqual(rows, before)

    def test_unknown_values_are_excluded_per_axis(self):
        rows = [round_row("a", kills=2, assists=1, damages=120, first_kill=True),
                round_row("b", kills=0, assists=None, damages=None, deaths=2, duels=None),
                round_row("c", deaths=1)]
        baseline = build_reference(rows + [round_row("d", pid="q")])
        profile = player_profiles(rows, baseline)["p"]
        self.assertEqual(profile["min_rounds"], 1)
        self.assertEqual([m["key"] for m in profile["metrics"]],
                         ["kpr", "adr", "opening", "apr", "survival", "trade"])
        kills, damage, first, assists, survival, trade = profile["metrics"]
        self.assertEqual(kills["value"], 2 / 3)
        self.assertEqual(kills["hit_rids"], ["a"])
        self.assertEqual(damage["value"], 60)
        self.assertEqual(assists["value"], 0.5)
        self.assertEqual(first["value"], 1 / 3)
        self.assertEqual(survival["value"], 1 / 3)
        self.assertEqual(trade["value"], 0)
        self.assertEqual(trade["hit_rids"], [])
        for metric in (assists, damage, trade):
            self.assertEqual(metric["rids"], ["a", "c"])
            self.assertEqual(metric["n"], 2)
        missing = player_profiles(rows[1:2], baseline)["p"]
        self.assertIsNone(missing["overall"])
        for i in (1, 3, 5):
            m = missing["metrics"][i]
            self.assertEqual((m["value"], m["total"], m["score"], m["n"]), (None, None, None, 0))

    def test_trade_rounds_are_credited_to_the_return_killer_once(self):
        rows = [
            round_row("two", duels=[duel("x", "a", 1, False), duel("x", "b", 2, False),
                                    duel("p", "x", 5002, True), duel("z", "c", 6000, False),
                                    duel("p", "z", 6000, True)]),
            round_row("late", duels=[duel("x", "a", 0, False), duel("p", "x", 5001, True)]),
            round_row("ally", duels=[duel("x", "a", 1, False), duel("q", "x", 2, True)]),
            round_row("self", duels=[duel("x", "p", 1, False), duel("p", "x", 2, True)]),
            round_row("invalid", duels=[duel("p", "x", -1, True)]),
        ]
        team = analyze(rows, rows)["metrics"][0]
        self.assertEqual((team["hits"], team["n"]), (3, 6))
        profile = player_profiles(rows, build_reference(rows))["p"]
        trade = profile["metrics"][-1]
        self.assertEqual((trade["total"], trade["n"], trade["value"]), (1, 4, 0.25))
        self.assertEqual(trade["hit_rids"], ["two"])
        self.assertIsNone(trade["score"])
        self.assertIsNone(profile["overall"])
