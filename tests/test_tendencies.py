"""Synthetic opening opportunities, including no-cast and missing-cast rounds."""

from copy import deepcopy
from unittest import TestCase

from scout.tendencies import tendencies


def sample(team, hits, n=10, **fields):
    e = dict(agent="omen", ability="smoke", elapsed_ms=9999)
    return [dict(team_id=team, opponent_id="X", rid=f"{team}-{i}", side="attacker",
                 patch="10", map_name="lotus", players=[dict(agent="omen")],
                 casts=[e, e] if i < hits else [], duration_ms=10000) | fields for i in range(n)]


class TendencyTests(TestCase):
    def test_comparable_evidence_only(self):
        rows = sample("A", 9)
        rows[-1]["casts"] = [dict(agent="omen", ability="smoke", elapsed_ms=10000)]
        controls = sample("B", 1) + sample("C", 2)
        universe = rows + controls
        for i, change in enumerate([dict(opponent_id="A"), dict(side="defender"),
                                    dict(patch="11"), dict(map_name="haven"),
                                    dict(players=[dict(agent="sage")]), dict(casts=None),
                                    dict(duration_ms=9999), dict(opponent_id=None)]):
            universe += sample(f"extra{i}", 10, **change)
        before = deepcopy(universe)
        result, = tendencies(rows + rows, universe + controls)
        self.assertEqual(universe, before)
        self.assertEqual((result["n"], result["hits"], result["peer_n"], result["peer_hits"]),
                         (10, 9, 20, 3))
        self.assertEqual(result["counter_rids"], ["A-9"])
        self.assertEqual(result["rids"], [r["rid"] for r in rows[:-1]])
        self.assertEqual(result["peer_rids"], [r["rid"] for r in controls])
        self.assertEqual(result["peer_teams"], 2)
        self.assertLessEqual(len(result["detail"]), 90)

    def test_overlap_weak_or_unstable_controls(self):
        rows = sample("A", 5)
        for peers in [sample("B", 0, 24), sample("B", 0) + sample("C", 0, 9),
                      sample("B", 0) + sample("C", 6), sample("B", 4) + sample("C", 5),
                      sample("B", 0, 20, opponent_id="A") + sample("C", 0)]:
            self.assertEqual(tendencies(rows, rows + peers), [])
        self.assertEqual(tendencies(rows[:9], sample("B", 0) + sample("C", 0)), [])
        self.assertEqual(tendencies([], []), [])

    def test_non_use_and_top_four(self):
        rows = sample("A", 0)
        controls = sample("B", 10) + sample("C", 10)
        for i, r in enumerate(controls):
            r["casts"] += [dict(agent="omen", ability=str(j), elapsed_ms=0)
                           for j in range(1, 6) if i >= j]
        out = tendencies(rows, controls)
        self.assertEqual(len(out), 4)
        self.assertEqual(out[0]["ability"], "smoke")
        self.assertEqual(out[0]["rids"], [])
        self.assertEqual(len(out[0]["counter_rids"]), 10)
