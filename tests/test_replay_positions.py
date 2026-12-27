"""RS-001 display-only position estimates, using synthetic timestamps and coordinates."""

from unittest import TestCase
from unittest.mock import patch

from scout.replay_positions import _clear, _geometry, add_estimates
from scout.spatial import MAPS, project


def rectangle(left, top, right, bottom):
    return [(left, top, right, top), (right, top, right, bottom),
            (right, bottom, left, bottom), (left, bottom, left, top)]


def observation(t, x=4300, **attrs):
    return dict(player_id="p", available_ms=t, position_ms=t, x_cm=x, y_cm=-2800,
                alive=True) | attrs


def player(t, **attrs):
    return dict(player_id="p", xy=None, position_status="stale", alive=True, position_age_ms=t) | attrs


class ReplayPositionTests(TestCase):
    def run_gap(self, updates, events=(), **attrs):
        state = player(3500, **attrs)
        with patch("scout.replay_positions._geometry", return_value=(rectangle(0, 0, 1, 1),)):
            add_estimates("lotus", {3500: [state]}, events, updates)
        return state

    def test_only_fills_bracketed_stale_points_and_retains_raw_status(self):
        updates = [observation(0), observation(1000, position_ms=0), observation(7000, 5300)]
        state = self.run_gap(updates)
        self.assertEqual(state, player(3500, estimate_xy=project("lotus", 4800, -2800),
                                       estimate_from_ms=0, estimate_to_ms=7000))
        for attrs in [dict(alive=False), dict(position_status="unknown"),
                      dict(position_age_ms=2000), dict(xy=[.3, .4]), dict(position_status="carried")]:
            self.assertEqual(self.run_gap(updates, **attrs), player(3500, **attrs))

    def test_rejects_unbounded_late_or_untrusted_endpoints(self):
        a, b = observation(0), observation(7000, 5300)
        for updates in [[a], [b], [a, observation(3000, alive=False), b],
                        [a, observation(3000, position_ms=None), b],
                        [a, observation(3000, position_ms=2900), b],
                        [a, observation(7000, 5300, position_ms=6900)],
                        [a, observation(7000, 100000)], [a, observation(12001, 4301)],
                        [a, observation(8001, 4401)], [a, observation(7000, 6301)]]:
            self.assertNotIn("estimate_xy", self.run_gap(updates))
        self.assertIn("estimate_xy", self.run_gap([a, observation(12000, 4400)]))
        self.assertNotIn("estimate_xy", self.run_gap(
            [observation(1000), observation(3600, 6200)], position_age_ms=2500))

    def test_same_tick_revive_and_teleport_events_break_links(self):
        for kind, actor, target in [("player-revived-player", "a", "p"),
                                    ("player-killed-player", "a", "p"),
                                    ("player-used-ability", "p", "shrouded-step"),
                                    ("player-used-ability", "p", "gatecrash")]:
            events = [dict(kind=kind, actor_id=actor, target_id=target, elapsed_ms=4000, phase="live")]
            self.assertNotIn("estimate_xy", self.run_gap([observation(0), observation(6000)], events))

    def test_obstacle_hole_and_tangent(self):
        floor = rectangle(0, 0, 1, 1) + rectangle(.15, .2, .25, .3)
        layers = (floor, rectangle(.45, .45, .46, .55))
        self.assertFalse(_clear(layers, (.1, .25), (.4, .25)))
        self.assertFalse(_clear(layers, (.1, .5), (.9, .5)))
        self.assertFalse(_clear(layers, (.1, .45), (.9, .45)))
        self.assertFalse(_clear(layers, (.451, .5), (.453, .5)))
        self.assertTrue(_clear(layers, (.1, .4), (.8, .4)))

    def test_geometry_coverage_and_real_map_boundary(self):
        for name in MAPS:
            self.assertTrue(_geometry(name), name)
        self.assertIsNone(_geometry("missing"))
        # Use a known safe segment and a corner on Lotus, with a non-second tick.
        for start, end, allowed in [((5161, -603), (5108, -635), True),
                                    ((4327, -2764), (5247, -2418), False)]:
            state = player(2500)
            add_estimates("lotus", {2500: [state]}, [], [
                observation(0, start[0], y_cm=start[1]),
                observation(6202, end[0], y_cm=end[1])])
            self.assertEqual("estimate_xy" in state, allowed)
