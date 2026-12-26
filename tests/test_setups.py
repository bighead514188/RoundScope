from unittest import TestCase

from scout.setups import setups
from scout.spatial import spatial


def row(i, zone="A", side="defender", xy=(0.2, 0.3)):
    e = dict(agent="cypher", player_id="p", player_name="P", ability="trapwire",
             elapsed_ms=-500, xy=xy, zone=zone, quality="ok")
    return dict(series_id=str(i // 2), rid=str(i), side=side, players=[e],
                pre=[e, e], casts=[dict(e, elapsed_ms=10000, zone="C")], duration_ms=30000)


class SetupTests(TestCase):
    def test_window_denominator(self):
        rows = [row(0), row(1), row(2), row(3, "B"), row(4, "未分区"),
                row(5, xy=None), row(6, side="attacker")]
        rows[1]["pre"].append(dict(rows[1]["pre"][0], zone="B"))
        setup, = setups(rows, spatial(rows, {"window": "prep"}))
        self.assertEqual(setup, dict(agent="cypher", ability="trapwire", side="defender",
                                     zone="A", hits=3, n=4, value=.75, series=2,
                                     rids=["0", "1", "2"], counter_rids=["3"]))
        self.assertEqual(setups(rows, spatial(rows, {"window": "early"})), [])
        live, = setups(rows, spatial(rows, {"window": "late"}))
        self.assertEqual((live["zone"], live["n"]), ("C", 5))  # Missing XY still excluded.

    def test_priority_and_limit(self):
        rows = [row(i) for i in range(6)]
        events = spatial(rows, {"window": "prep"})["events"]
        for skill in ("operator", "other", "x", "y"):
            events.extend(dict(e, ability=skill) for e in events[:12])
        result = setups(rows, {"events": events})
        self.assertEqual([c["ability"] for c in result], ["trapwire", "other", "x"])
        self.assertEqual(setups(rows[:2], {"events": events}), [])
        self.assertEqual(setups([], {}), [])
