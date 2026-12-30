"""Exercise the complete feed -> snapshot -> reporting path without licensed data."""
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch
from concurrent.futures import ThreadPoolExecutor

import orjson

from scout.service import Scout
from scout.spatial import locate, project, MAPS
from scout.profiles import operators
from tests.test_timeline import sample, write_stream
from valprep.build import build


class ReportTests(TestCase):
    def setUp(self):
        root = Path(self.enterContext(TemporaryDirectory()))
        for name in ("meta", "val", "val-ability-supplements"):
            (root / name).mkdir()
        dbfile = root / "test.duckdb"
        stream = sample()
        players = stream[3]["events"][0]["seriesState"]["games"][0]["teams"][0]["players"]
        for p in players:
            p["inventory"] = {"items": []}
        players[0]["inventory"] = {"items": [{"id": "operator"}, {"id": "ghost"}]}
        write_stream(root / "val/events_1_grid.jsonl.zst", stream)
        (root / "meta/games.csv").write_text(
            "title,series_id,session,game_id,session_valid,finished,team1_id,team1_score,team2_id,team2_score\n"
            "val,1,1,g,True,True,0,1,1,0\n", encoding="utf-8")
        build(root, ["1"], dbfile)
        self.scout = self.enterContext(closing(Scout(dbfile)))

    def test_scouting_http_scope_and_evidence(self):
        from scout.server import create_app

        app = create_app(self.scout)

        def get(view, query):
            statuses = []
            body = b"".join(app(dict(PATH_INFO="/api/" + view, QUERY_STRING=query,
                                     HTTP_HOST="127.0.0.1", REQUEST_METHOD="GET"),
                                lambda status, headers: statuses.append(status)))
            return int(statuses[0][:3]), orjson.loads(body)

        query = "team=1&opponent=0&map=test&side=attacker"
        for view in ("prep", "atlas", "sniper", "exposure"):
            with self.subTest(view=view):
                status, data = get(view, query)
                self.assertEqual(status, 200)
                self.assertEqual((data["own_n"], data["n"], data["side"]), (1, 1, "defender"))
                self.assertEqual([r["team_id"] for r in data["rounds"]], ["1" if view == "exposure" else "0"])
                self.assertTrue(all(r["rid"] in self.scout.rows for r in data["rounds"]))
                if view == "sniper":
                    self.assertEqual((data["known"], data["hits"]), (1, 1))
                self.assertEqual(get(view, query + "&patch=other")[1]["n"], 0)
                self.assertEqual(get(view, query + "&side=attacker")[0], 400)
                self.assertEqual(get(view, query + "&extra=invalid")[0], 400)
                self.assertEqual(get(view, query.replace("opponent=0", "opponent=1"))[0], 400)

    def test_catalog_report_replay(self):
        self.assertEqual(self.scout.catalog()["stats"]["rounds"], 1)
        report = self.scout.report({"team": "0", "map": "test", "window": "early"})
        self.assertEqual((report["n"], report["games"], report["series"]), (1, 1, 1))
        self.assertEqual(report["kpis"][0]["hits"], 1)
        self.assertEqual(report["kpis"][1]["hits"], 0)
        self.assertEqual(report["kpis"][2]["value"], None)
        self.assertEqual(report["spatial"]["located"], 0)
        self.assertEqual([e["t"] for e in report["spatial"]["events"]], [5000, 9999])
        self.assertEqual(report["openings"][0]["median"], 5000)
        rid = report["rounds"][0]["rid"]
        self.assertEqual(report["spatial"]["rids"], [rid])
        replay = self.scout.replay(rid)
        self.assertEqual(len(replay["players"]), 10)
        self.assertEqual(len(replay["frames"]), 21)
        self.assertTrue(all(len(f["players"]) == 10 for f in replay["frames"]))
        self.assertTrue(orjson.dumps([report, replay, self.scout.info]))
        with self.assertRaises(KeyError):
            self.scout.replay("missing")

    def test_spatial_filter_cache_and_weapons(self):
        op = self.scout.report(dict(team="0", weapon="ghost", layer="op", at="5"))
        self.assertEqual(op["n"], 1)
        self.assertEqual(op["operators"]["owners"][0]["hits"], 1)
        self.assertEqual([m["t"] for m in op["spatial"]["events"]], [5000])
        empty = self.scout.report(dict(team="0", weapon="classic"))
        self.assertEqual((empty["n"], empty["rounds"], empty["players"]), (0, [], []))
        self.assertEqual(self.scout.report(dict(team="0", weapon="ghost"))["n"], 1)
        for window, times in {"late": [10000], "prep": [-100], "round": [5000, 9999, 10000]}.items():
            result = self.scout.report(dict(team="0", mode="spatial", window=window))
            self.assertEqual([e["t"] for e in result["events"]], times)
            self.assertNotIn("rounds", result)
        for query in (dict(team="bad"), dict(layer="bad"), dict(at="3"), dict(mode="bad"),
                      dict(wrong_key="y"), dict(ability="smoke"), dict(window="bad")):
            with self.assertRaises(ValueError):
                self.scout.report(query)

    def test_profiles_match_full_report_for_both_teams_and_filters(self):
        fields = ("id", "name", "n", "agents", "rids", "profile")
        queries = [
            {},
            dict(team="0", map="test", side="defender", weapon="ghost", series="1", against="1"),
            dict(team="1", side="attacker", window="late", hero="a0", ability="smoke"),
        ]
        for query in queries:
            with self.subTest(query=query):
                full = self.scout.report(query)
                comparison = self.scout.report(dict(query, mode="profiles"))
                self.assertEqual(comparison["n"], 1)
                self.assertEqual(len(comparison["players"]), 5)
                expected = {k: full[k] for k in ("scope", "n", "rounds", "team_profile")}
                expected["players"] = [{k: p[k] for k in fields} for p in full["players"]]
                self.assertEqual(comparison, expected)
                self.assertTrue(orjson.dumps(comparison))
                rid = comparison["rounds"][0]["rid"]
                self.assertEqual(self.scout.replay(rid)["round"], comparison["rounds"][0])
                self.assertTrue(all(p["rids"] == [rid] for p in comparison["players"]))

    def test_profiles_skip_unrelated_work_and_keep_full_cache_separate(self):
        with (patch("scout.service.spatial", side_effect=AssertionError),
              patch("scout.service.analyze", side_effect=AssertionError),
              patch("scout.service.spacing", side_effect=AssertionError)):
            selected = self.scout.report(dict(team="0", mode="profiles"))
            local = self.scout.report(dict(team="0", mode="profiles", layer="op", at="5", caster="p01"))
            self.assertEqual(selected, local)
        full = self.scout.report(dict(team="0"))
        self.assertIn("intelligence", full)
        self.assertIn("weapons", full["players"][0])
        self.assertEqual(selected["team_profile"], full["team_profile"])

    def test_profiles_empty_scope_and_validation(self):
        for query in (dict(team="1", weapon="ghost"), dict(team="0", side="attacker"),
                      dict(team="0", map="absent"), dict(team="0", against="0")):
            with self.subTest(query=query):
                full = self.scout.report(query)
                comparison = self.scout.report(dict(query, mode="profiles"))
                self.assertEqual(comparison, dict(scope=full["scope"], n=0, rounds=[],
                                                  players=[], team_profile=None))
                self.assertEqual(comparison, {k: full[k] for k in comparison})
        for query in (dict(team="absent"), dict(player="p01"), dict(ability="smoke"),
                      dict(layer="bad"), dict(window="bad"), dict(at="3")):
            with self.assertRaises(ValueError):
                self.scout.report(dict(query, mode="profiles"))

    def test_concurrent_reports_keep_perspective(self):
        def work(i):
            report = self.scout.report({"team": str(i % 2)})
            replay = self.scout.replay(report["rounds"][0]["rid"])
            return replay["round"]["won"]
        with ThreadPoolExecutor(4) as pool:
            self.assertEqual(list(pool.map(work, range(8))), [True, False] * 4)


class ProfileTests(TestCase):
    def test_operator_switch(self):
        def row(i, holder, side="defender", number=1):
            return dict(rid=str(i), operators=number, players=[dict(player_id=holder, player_name=holder,
                        start_operator=number == 1, agent="jett")], round_no=i, team_id="C", side=side,
                        series_id="1", session_no=1, game_id="x")
        r = operators([row(1, "A"), row(2, "A"), row(3, "B"), row(4, "A", number=0),
                       row(5, "B"), row(6, "A", "attacker"), row(8, "B", "attacker")])
        self.assertEqual((r["hits"], r["n"], r["before"], r["after"]), (1, 2, ["2"], ["3"]))
        self.assertEqual(sum(p["hits"] for p in r["owners"]), 6)

    def test_calibration(self):
        for name, m in MAPS.items():
            self.assertIsNone(project(name, 99999999, -99999999))
            self.assertIsNone(project(name, None, 100))
            for area, label, x, y in m["regions"]:
                if label == "Site":
                    xy, zone = locate(name, x, y)
                    self.assertTrue(all(0 <= v <= 1 for v in xy))
                    self.assertIn(label, zone)
        self.assertIsNone(project("unsupported", 0, 0))
