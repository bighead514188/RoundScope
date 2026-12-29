"""Synthetic replays only. Validate scope boundaries, round facts and attribution."""

from copy import deepcopy
from types import SimpleNamespace
from unittest import TestCase

from scout.coach_evidence import build_evidence


def row(i, session=1, series="1", enemy="B", won=False):
    return dict(rid=f"{series}.{session}.g.{i}.A", series_id=series, session_no=session,
                game_id="g", round_no=i, team_id="A", opponent_id=enemy,
                team_name="Alpha", opponent_name="Beta", live_start=f"2026-01-0{session}T00:{i:02d}:00Z",
                map_name="lotus", patch="11.00", side="defender", won=won, buy="full", opp_buy="light",
                score_before=i//2, opp_score_before=(i-1)//2, loadout=21000, opp_loadout=13000,
                first_kill=None, first_kill_ms=None, plant_ms=None, planted=False, operators=0,
                duration_ms=30000, players=players("a"), duels=[], casts=[])


def players(team):
    return [dict(player_id=f"{team}{i}", player_name=f"{team}{i}", agent="omen") for i in range(5)]


def fake(rows, events=()):
    enemies = [dict(r, team_id="B", opponent_id="A", players=players("b"), casts=[]) for r in rows]
    return SimpleNamespace(rows={r["rid"]: r for r in rows}, by_team={"A": rows, "B": enemies},
                           info=dict(sessions=[dict(series_id="1", excluded_reason="invalid")]),
                           replay=lambda rid: dict(events=events))


def event(i, k, actor, target, time=2000):
    return dict(seq=1, event_index=i, elapsed_ms=time, kind=k, phase="live",
                actor_id=actor, target_id=target)


def kill(ours, actor, target, t):
    return dict(killer_id=actor, victim_id=target, ours=ours, elapsed_ms=t)


class EvidenceTests(TestCase):
    def test_scope_and_limit_across_sessions(self):
        first = [row(i, won=i <= 13) for i in range(1, 24)]
        second = [row(i, session=2, won=i <= 9) for i in range(1, 23)]
        scout = fake(second + first + [row(25, series="2"), row(26, enemy="other")])
        rid = first[1]["rid"]
        original = deepcopy(scout.by_team)
        series = build_evidence(scout, rid, "series", "en")
        self.assertEqual((series["maps"], series["rounds"]), (2, 45))
        self.assertIn("13–10", series["context"])
        self.assertIn("9–13", series["context"])
        self.assertIn("1–1", series["context"])
        self.assertIn("1 invalid", series["limitations"][-1])
        self.assertLessEqual(len(series["evidence"]), 25)
        self.assertEqual(series["evidence"]["E1"]["rid"], rid)
        self.assertTrue(any(e["rid"] == second[-1]["rid"] for e in series["evidence"].values()))
        game = build_evidence(scout, rid, "map", "zh")
        self.assertEqual((game["maps"], game["rounds"]), (1, 23))
        self.assertTrue(all(e["rid"] in {r["rid"] for r in first} for e in game["evidence"].values()))
        self.assertEqual(original, scout.by_team)

    def test_life_by_feed_order_and_trade(self):
        r = row(1)
        r.update(first_kill=False, first_kill_ms=2000, plant_ms=2000,
                 duels=[kill(False, "b0", "a0", 2000), kill(True, "a1", "b0", 7000)],
                 casts=[dict(player_id="a2", agent="omen", ability="dark-cover", elapsed_ms=0),
                        dict(player_id="a3", agent="sage", ability="slow-orb", elapsed_ms=3000)])
        events = [event(1, "player-killed-player", "b0", "a0"),
                  event(2, "player-selfkilled-player", "a2", "a2"),
                  event(3, "team-completed-plantBomb", "B", "spike"),
                  event(4, "player-revived-player", "a3", "a0"),
                  event(5, "player-killed-player", "a1", "b0", 7000)]
        scout = fake([r], events[::-1])
        out = build_evidence(scout, r["rid"], "round", "en")
        self.assertEqual(out["rounds"], 1)
        facts = list(out["evidence"].values())
        self.assertIn("Enemy b0(Omen) killed our a0(Omen) for first blood", facts[1]["fact"])
        self.assertIn("4v5", facts[1]["fact"])
        self.assertIn("Enemy planted, alive us/them 3v5", facts[3]["fact"])
        self.assertIn("trade after 5s, alive us/them 4v4", facts[5]["fact"])
        self.assertEqual(facts[5]["elapsed_ms"], 7000)
        self.assertTrue(any("3s apart" in e["fact"] for e in facts))
        self.assertIn("Retake W 0/1", out["context"])
        self.assertIn("1/1 / 0/1", out["context"])
        self.assertTrue(all(set(e) == {"rid", "map_name", "round_no", "elapsed_ms", "fact"}
                            for e in facts))
        self.assertEqual(out["cases"], [])
        idx = out["events"]
        self.assertEqual(idx["kill"], ["E2", "E6"])
        self.assertEqual(idx["plant"], ["E4"])
        self.assertEqual(idx["start"], ["E1"])
        self.assertEqual(idx["end"], [f"E{len(facts)}"])
        self.assertEqual([out["evidence"][ref]["elapsed_ms"] for ref in idx["cast"]], [0, 3000])
        chinese = build_evidence(scout, r["rid"], "round", "zh")
        self.assertIn("首杀：对手b0(幽影)击杀我方a0(幽影)", chinese["evidence"]["E2"]["fact"])

    def test_separate_opening_sides_and_opposite_results(self):
        rows = []
        for i in range(8):
            ours = i % 4 < 2
            r = row(i+1, won=bool(i % 2))
            r.update(side="attacker" if i < 4 else "defender", buy="full", opp_buy="full",
                     first_kill=ours, first_kill_ms=3000,
                     duels=[kill(ours, "a1", "b1", 3000) if ours else kill(ours, "b1", "a1", 3000)])
            rows.append(r)
        scout = fake(rows)
        out = build_evidence(scout, rows[0]["rid"], "map", "zh")
        topics = {c["topic"]: c for c in out["cases"]}
        for side in ("attack", "defense"):
            for result in ("open", "recovery"):
                case = topics[f"{side}_{result}"]
                self.assertIn("我方胜1/2，负1/2", case["observation"])
                refs = [scout.rows[out["evidence"][ref]["rid"]] for ref in case["refs"]]
                self.assertEqual({r["won"] for r in refs}, {True, False})
                self.assertEqual({r["first_kill"] for r in refs}, {result == "open"})
                self.assertEqual({r["side"] for r in refs}, {"attacker" if side == "attack" else "defender"})

    def test_series_case_prioritizes_cross_map_examples(self):
        rows = [row(i, session=s, won=s == 2) for s in (1, 2) for i in range(1, 5)]
        for r in rows:
            if r["session_no"] == 2:
                r.update(map_name="bind", buy="full", opp_buy="full")
            r["plant_ms"] = 12300
        for lang, names in (("zh", ("莲华古城", "源工重镇")), ("en", ("Lotus", "Bind"))):
            out = build_evidence(fake(rows), rows[0]["rid"], "series", lang)
            case = out["cases"][0]
            self.assertEqual(case["topic"], "retake")
            self.assertLessEqual(len(out["cases"]), 5)
            self.assertEqual({out["evidence"][e]["map_name"] for e in case["refs"]}, {"lotus", "bind"})
            self.assertIn(names[0]+" 0/4", case["observation"])
            self.assertIn(names[1]+" 4/4", case["observation"])
            for c in out["cases"]:
                self.assertTrue(1 <= len(c["refs"]) <= 3)
                self.assertTrue(set(c["refs"]) <= set(out["evidence"]))

    def test_third_reference_keeps_only_win_on_first_map(self):
        rows = [row(3, won=False), row(1, won=True), row(1, session=2), row(1, session=3)]
        for r in rows:
            r.update(plant_ms=12000, opp_buy="full")
        scout = fake(rows)
        out = build_evidence(scout, rows[0]["rid"], "series", "en")
        case = next(c for c in out["cases"] if c["topic"] == "retake")
        selected = [scout.rows[out["evidence"][ref]["rid"]] for ref in case["refs"]]
        self.assertEqual(len(selected), 3)
        self.assertEqual({r["won"] for r in selected}, {False, True})
        self.assertEqual(len({r["session_no"] for r in selected}), 2)

    def test_contradictory_life_history_suppressed(self):
        r = row(1)
        events = [event(i, "player-selfkilled-player", "a1", "a1") for i in (0, 1)]
        out = build_evidence(fake([r], events), r["rid"], "round", "zh")
        self.assertFalse(any("事后人数" in e["fact"] for e in out["evidence"].values()))
        self.assertIn("无法完整核验", out["limitations"][-1])
        self.assertNotIn("首死后胜率", out["context"])

    def test_invalid_request(self):
        scout = fake([row(1)])
        with self.assertRaises(KeyError):
            build_evidence(scout, "unknown", "round", "zh")
        for scope, lang in (("all", "zh"), ("series", "ja")):
            with self.assertRaises(ValueError):
                build_evidence(scout, row(1)["rid"], scope, lang)
