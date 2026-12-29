"""Synthetic tests for player and team profiles, including round evidence."""
from contextlib import closing
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

from scout.intelligence import analyze
from scout.player_cards import build_reference, percentile, player_profiles, team_profile
from scout.service import Scout
from tests.test_intelligence import duel, sample
from tests.test_timeline import sample as feed, write_stream
from valprep.build import build


def round_row(rid, *, team="A", pid="p", duels=(), **stats):
    p = dict(player_id=pid, kills=0, damages=0, first_kill=None, assists=0, deaths=0)
    return sample(str(rid), team_id=team, duels=duels, players=[p | stats])


def team_row(rid, *, team="A", deaths=(0, 0, 0, 0, 0), **stats):
    roster = [dict(player_id=pid, deaths=d) for pid, d in zip("pqrst", deaths, strict=True)]
    return sample(str(rid), team_id=team, players=roster, kills=0, damages=0,
                  assists=0, first_kill=None) | stats


def details(profile):
    """Resolve inherited evidence as a client would, indexed by component name."""
    return {d["key"]: dict(rids=m["rids"], hit_rids=m["hit_rids"]) | d
            for m in profile["metrics"] for d in m["details"]}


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
            squad = report["team_profile"]
            self.assertIsNone(squad["overall"])
            self.assertTrue(squad["small"])
            self.assertEqual(squad["min_rounds"], 1)
            items = details(squad)
            self.assertEqual(len(items), 18)
            self.assertEqual(items["kpr"]["reference_n"], 2)
            self.assertEqual(items["kill_round"]["hit_rids"], [])
            self.assertEqual(items["survival"]["total"], 4)
            self.assertEqual(items["fast_opening"]["hit_rids"], [rid] if team == "1" else [])
            self.assertEqual(items["opening_win"]["hit_rids"], [])
            self.assertEqual(items["assist_round"]["n"], 0)
            self.assertEqual(items["damage_pressure"]["reference_n"], 1)
            self.assertIsNone(items["damage_pressure"]["score"])
            self.assertEqual(scout.report({"team": team, "hero": "a0"})["team_profile"], squad)
            self.assertIsNone(scout.report({"team": team, "weapon": "absent"})["team_profile"])
            for card in [squad] + [p["profile"] for p in report["players"]]:
                for m in card["metrics"]:
                    primary, _, _ = m["details"]
                    for field in ("key", "value", "n", "total", "reference_n"):
                        self.assertEqual(primary[field], m[field])
                    for d in m["details"]:
                        for field in ("rids", "hit_rids"):
                            if field in d:
                                self.assertNotEqual(d[field], m[field])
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
        survival = full["metrics"][4]
        self.assertEqual([d["score"] for d in survival["details"]], [50, 25, 50])
        self.assertEqual(survival["score"], 42)
        self.assertEqual(full["overall"], 45)  # (25 + 50 + 50 + 50 + 42 + 50) / 6
        partial = player_profiles(rows[:4], baseline)["p"]
        self.assertTrue(partial["small"])
        self.assertEqual(partial["metrics"][0]["score"], 50)
        self.assertEqual([d["score"] for d in partial["metrics"][0]["details"]], [50, 75, 25])
        self.assertEqual(partial["metrics"][0]["reference_n"], 2)
        self.assertEqual(partial["metrics"][0]["rids"], ["0", "1", "2", "3"])
        self.assertEqual(player_profiles([], baseline), {})
        self.assertEqual(rows, before)

    def test_components_are_occurrences_per_appearance(self):
        rows = [
            round_row("a", kills=2, assists=2, damages=150, first_kill=True, first_kill_ms=0),
            round_row("b", kills=1, assists=1, damages=100, first_kill=True, first_kill_ms=9999),
            round_row("c", kills=1, assists=0, damages=99, first_kill=True, first_kill_ms=10000, deaths=1),
            round_row("d"),
        ]
        rows[0]["won"] = rows[2]["won"] = True
        cards = player_profiles(rows, build_reference(rows + [round_row("e", pid="q")]))
        items = details(cards["p"])
        for key in ("kill_round", "damage_pressure", "fast_opening", "assist_round", "clean_kill"):
            hits = ["a", "b", "c"] if key == "kill_round" else ["a", "b"]
            self.assertEqual(items[key]["hit_rids"], hits)
            self.assertEqual(items[key]["value"], len(hits) / 4)
        for key in ("multi_kill", "damage_burst", "multi_assist", "clean_win"):
            self.assertEqual(items[key]["hit_rids"], ["a"])
            self.assertEqual(items[key]["value"], 0.25)
        self.assertEqual(items["opening_win"]["hit_rids"], ["a", "c"])
        self.assertEqual(items["opening_win"]["value"], 0.5)
        self.assertEqual(items["survival"]["value"], 0.75)

    def test_single_missing_component_prevents_composite(self):
        rows = [round_row("a", first_kill=True, first_kill_ms=None), round_row("b")]
        baseline = build_reference(rows + [round_row("c", pid="q")])
        profile = player_profiles(rows[:1], baseline)["p"]
        opening = profile["metrics"][2]
        self.assertEqual(opening["rids"], ["a"])
        self.assertEqual(opening["details"][1]["rids"], [])
        self.assertEqual([d["score"] for d in opening["details"]], [99, None, 50])
        self.assertIsNone(opening["score"])
        self.assertIsNone(profile["overall"])
        whole = player_profiles(rows, baseline)["p"]
        self.assertEqual(details(whole)["fast_opening"]["rids"], ["b"])
        self.assertIsNotNone(whole["overall"])

    def test_team_totals_survivors_and_missing_values(self):
        rows = [
            team_row("a", kills=5, damages=750, assists=4),
            team_row("b", kills=4, damages=500, assists=2, deaths=(2, 1, 0, 0, 0)),
            team_row("c", kills=3, damages=499, assists=1, deaths=(0, 0, 1, 1, 1)),
            team_row("d", kills=None, damages=None, assists=None, deaths=(0, 0, 0, None, 0)),
        ]
        baseline = build_reference(rows + [team_row("e", team="B")], team=True)
        profile = team_profile(rows, baseline)
        items = details(profile)
        self.assertEqual([m["total"] for m in profile["metrics"]], [12, 1749, 0, 7, 10, 0])
        for key in ("kill_round", "damage_pressure", "assist_round", "deathless_three"):
            self.assertEqual(items[key]["hit_rids"], ["a", "b"])
            self.assertEqual(items[key]["value"], 2 / 3)
        for key in ("multi_kill", "damage_burst", "multi_assist", "deathless_five"):
            self.assertEqual(items[key]["hit_rids"], ["a"])
            self.assertEqual(items[key]["value"], 1 / 3)
        self.assertIsNotNone(profile["overall"])
        self.assertIsNone(team_profile([], baseline))

    def test_team_reference_is_fixed_per_team_and_has_its_own_threshold(self):
        rows = [team_row(i, kills=5 if i < 15 else 1) for i in range(30)]
        rows += [team_row(i, team="B", kills=4) for i in range(30, 59)]
        self.assertEqual(build_reference(rows, team=True)[0], 1)
        rows += [team_row(i, team="C", kills=2) for i in range(59, 100)]
        baseline = build_reference(rows, team=True)
        self.assertEqual(baseline[0], 30)
        self.assertEqual(baseline[1]["kpr"], [2, 3])
        self.assertEqual(baseline[1]["multi_kill"], [0, 0.5])
        self.assertFalse(team_profile(rows[:30], baseline)["small"])
        filtered = team_profile(rows[:2], baseline)
        self.assertTrue(filtered["small"])
        self.assertEqual(filtered["metrics"][0]["score"], 99)
        self.assertEqual(details(filtered)["multi_kill"]["reference_n"], 2)
        self.assertEqual(details(filtered)["multi_kill"]["hit_rids"], ["0", "1"])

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

    def test_trade_delay_boundary_and_team_deduplication(self):
        events = [
            [duel("x", "r", 0, False), duel("p", "x", 2000, True),
             duel("y", "s", 3000, False), duel("q", "y", 3001, True)],
            [duel("x", "r", 0, False), duel("p", "x", 2001, True)],
            [duel("x", "r", 0, False), duel("q", "x", 5000, True)],
            [], None,
        ]
        players = [round_row(i, duels=e) | {"won": i != 1} for i, e in enumerate(events)]
        teams = [team_row(i, duels=e, won=i != 1) for i, e in enumerate(events)]
        player = details(player_profiles(players, build_reference(players))["p"])
        squad = details(team_profile(teams, build_reference(teams, team=True)))
        for profile in (player, squad):
            self.assertEqual(profile["fast_trade"]["hit_rids"], ["0"])
            self.assertEqual(profile["fast_trade"]["value"], 0.25)
            self.assertEqual(profile["trade_win"]["rids"], ["0", "1", "2", "3"])
        self.assertEqual(player["trade"]["hit_rids"], ["0", "1"])
        self.assertEqual(player["trade_win"]["value"], 0.25)
        self.assertEqual(squad["trade"]["hit_rids"], ["0", "1", "2"])
        self.assertEqual(squad["trade_win"]["value"], 0.5)
