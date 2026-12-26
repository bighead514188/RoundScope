"""Synthetic team rounds. No GRID files or server required."""

from copy import deepcopy
from unittest import TestCase

from scout.intelligence import analyze


def cast(pid, at):
    return dict(player_id=pid, agent=pid, ability="smoke", elapsed_ms=at)


def duel(a, b, at, ours):
    return dict(killer_id=a, victim_id=b, elapsed_ms=at, ours=ours)


def sample(rid, day=1, **kw):
    return dict(rid=rid, team_id="T", series_id=str(day), session_no=1,
                game_id=str(day), round_no=1, side="defender", won=False,
                patch="10", map_name="Lotus", buy="full", duration_ms=60000,
                live_start=f"2025-01-{day:02d}T00:00:00Z", duels=[], casts=[],
                players=[dict(player_id=p) for p in "ab"]) | kw


LINK = [cast("a", 0), cast("b", 3000)]


class IntelligenceTests(TestCase):
    def test_trades(self):
        game = [sample("a", duels=[duel("c", "a", 0, False),
                                  duel("c", "b", 1, False),
                                  duel("d", "c", 5001, True),
                                  duel("e", "d", 10002, False)])]
        ours, theirs, _ = analyze(game, game)["metrics"]
        self.assertEqual((ours["hits"], ours["n"]), (1, 3))
        self.assertEqual((theirs["hits"], theirs["n"]), (0, 1))

    def test_boundaries_dedup_and_negative_evidence(self):
        rows = [sample("1", casts=LINK + [cast("a", 4000), cast("b", 5000)]),
                sample("2", casts=LINK), sample("3", casts=[cast("a", 7000), cast("b", 10000)]),
                sample("4", casts=None), sample("5")]
        before = deepcopy(rows)
        out = analyze(rows, rows)
        self.assertEqual(rows, before)
        self.assertEqual(out["metrics"][-1]["value"], 0.5)
        self.assertEqual(out["pairs"][0]["value"], 0.5)
        self.assertEqual(out["sequences"][0]["counter_rids"], ["3", "5"])
        self.assertEqual(len(out["prediction"]), 1)

    def test_hold_out_whole_series_and_overlap(self):
        rows = [sample("a", casts=LINK), sample("b", buy="eco"), sample("c", day=3),
                sample("d", day=3, casts=LINK, game_id="next"),
                sample("overlap", day=2, duration_ms=90000000)]
        _, model, base = analyze(rows, rows)["prediction"]
        self.assertEqual(model["train_rids"], ["a", "b"])
        self.assertEqual(model["rids"], ["c", "d"])
        self.assertAlmostEqual(model["value"], ((5/9)**2+(4/9)**2)/2)
        self.assertAlmostEqual(base["value"], 0.25)

    def test_peers_and_previous_round(self):
        row = sample("t", round_no=2, casts=LINK)
        full = [row, sample("p"), sample("other", team_id="B"),
                sample("direct_opponent", team_id="B", opponent_id="T"),
                sample("other_buy", team_id="C", buy="eco"),
                sample("other_version", team_id="D", patch="11")]
        out = analyze([row], full)
        self.assertEqual(out["benchmarks"][0]["peer_rids"], ["other"])
        self.assertEqual(out["adaptation"][0]["value"], 1)
        self.assertEqual(analyze([row], [row])["adaptation"], [])

    def test_empty_and_unknown(self):
        self.assertFalse(any(analyze([], []).values()))
        self.assertFalse(any(analyze([{"rid": "r", "team_id": "T"}], []).values()))
