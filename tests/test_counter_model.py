"""Model selection, scope validation and outbound privacy without network requests."""
from contextlib import nullcontext
from unittest import TestCase
from unittest.mock import Mock, patch

import orjson

from scout.coach import Coach, ModelFailure
from scout.server import _coach_request


class CounterModelTests(TestCase):
    def setUp(self):
        self.model = Mock(local=True)
        self.model.name = "local-test"
        self.model.session.return_value = nullcontext("session")
        self.answer = dict(plan=1, brief="Check for signs of a second setup.",
                           calls=["Scout first.", "Keep the trade close.", "Reset on contact."])
        self.model.complete.return_value = self.answer
        self.coach = Coach(Mock(), self.model)
        self.scope = dict(team="private-home", opponent="private-away", map="lotus",
                          side="attacker", card="private-id")
        self.payload = dict(lang="en", scope=self.scope)
        title = dict(zh="侦查", en="Probe")
        self.report = dict(composition="jett+private-player", focus=dict(zone="private-area", xy=[0.321, 0.42]),
                           card=dict(id="private-id", kind="setup", priority="watch", n=8, hits=6, series=1,
                                     map_params=dict(hero="killjoy", ability="private-skill")),
                           rounds=[dict(rid="private-id")],
                           plans=[dict(title=title, steps=[dict(title=title, note="private-note")]*3)]*2)
        self.build = self.enterContext(patch("scout.counter_model.counter", return_value=self.report))

    def request(self, **values):
        return _coach_request(self.coach, self.payload | values, False, False, pregame=True)

    def test_minimized_prompt_and_selection(self):
        result = self.request()
        self.assertEqual(result, self.answer | dict(provider="local", model="local-test", local=True))
        self.build.assert_called_once_with(self.coach.scout, self.scope)
        args = self.model.complete.call_args.args
        context = orjson.loads(args[1][1]["content"])
        self.assertNotIn("private", str(args))
        self.assertNotIn("0.321", str(args))
        self.assertEqual((context["hits"], context["eligible_rounds"]), (6, 8))
        self.assertEqual(context["lineup"], ["Jett", "unknown"])
        self.assertEqual(len(context["options"]), 2)
        self.assertEqual(args[2]["properties"]["plan"]["enum"], [0, 1])

    def test_external_consent_and_local_boundary(self):
        for params, error in ((dict(provider="configured"), "consent"),
                              (dict(provider="custom", api={}, consent=True), "address")):
            with self.assertRaisesRegex(ModelFailure, error):
                self.request(**params)
        for params in (dict(scope=[]), dict(rid="x"), dict(scope={}), dict(lang="unknown"),
                       dict(scope=self.scope | {"card": "different"})):
            with self.assertRaises(ValueError):
                self.request(**params)
        self.model.complete.assert_not_called()
        self.coach.lock.acquire()
        self.addCleanup(self.coach.lock.release)
        with self.assertRaisesRegex(ModelFailure, "busy"):
            self.request()

    def test_invalid_output_never_becomes_a_plan(self):
        for changes in (dict(plan=True), dict(plan=2), dict(calls=["one"]), dict(calls=["one"]*3),
                        dict(brief=""), dict(brief="<img>"), dict(url="x"), dict(brief="x"*241)):
            self.model.complete.return_value = self.answer | changes
            with self.assertRaisesRegex(ModelFailure, "invalid"):
                self.request()
            self.assertFalse(self.coach.lock.locked())
