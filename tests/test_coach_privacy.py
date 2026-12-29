"""Exercise external prompt construction in memory with invented identities only."""

from contextlib import nullcontext
from copy import deepcopy
from unittest import TestCase
from unittest.mock import Mock

import orjson

from scout.coach import Coach, _cases, messages
from scout.coach_decisions import round_cases
from scout.coach_evidence import build_evidence
from scout.coach_privacy import external_context
from tests.test_coach_evidence import fake, kill, row


def synthetic():
    rounds = []
    for session in (1, 2):
        r = row(19, session=session, series="PRIVATEseries", won=session == 2)
        r.update(game_id="PRIVATEgame", patch="PRIVATEpatch", team_name="PRIVATEteam",
                 opponent_name="PRIVATEenemy", live_start=f"2042-07-0{session}T00:00:00Z",
                 first_kill=False, first_kill_ms=7391, plant_ms=15777,
                 map_name="lotus" if session == 1 else "haven",
                 score_before=11, opp_score_before=7, loadout=21729, opp_loadout=8819,
                 duels=[kill(False, "b1", "a1", 7391), kill(True, "a2", "b1", 8412),
                        kill(False, "b3", "a2", 16234), kill(False, "b2", "a3", 18342)],
                 casts=[dict(player_id="PRIVATEactor", player_name="PRIVATEname",
                             elapsed_ms=3812, agent="omen", ability="dark-cover")])
        for event in r["duels"]:
            event.update(killer_name="PRIVATEkiller", victim_name="PRIVATEvictim")
        rounds.append(r)
    scout = fake(rounds)
    for team in scout.by_team.values():
        for r in team:
            for p in r["players"]:
                p.update(player_name="PRIVATEroster", start_operator=True)
    return scout, rounds[0]["rid"]


class ExternalContextTests(TestCase):
    def test_scopes_and_languages(self):
        scout, rid = synthetic()
        for scope in ("round", "map", "series"):
            for lang in ("en", "zh"):
                with self.subTest(scope=scope, lang=lang):
                    pack = build_evidence(scout, rid, scope, lang)
                    if scope == "round":
                        pack["cases"] = round_cases(scout.rows[rid], pack, lang)
                    cases = _cases(pack, scope)
                    self.assertTrue(cases)
                    # Even a future change to the presentation strings cannot enter the wire payload.
                    pack["context"] = "PRIVATEcontext"
                    for case in cases.values():
                        case["observation"] = "PRIVATEobservation"
                    for fact in pack["evidence"].values():
                        fact["fact"] = "PRIVATEfact"
                    before = deepcopy(pack)
                    external = external_context(scout, rid, scope, lang, cases, pack)
                    self.assertEqual(pack, before)
                    user = messages(pack, cases, scope, lang, external)[1]["content"]
                    payload = orjson.loads(user)
                    self.assertNotIn("timeline", payload)
                    self.assertEqual(set(payload["cases"]), set(cases))
                    for token in ("private", "2042-", "21729", "8819", "11–7", "7.391", "15.777", "R19"):
                        self.assertNotIn(token.lower(), user.lower())
                    self.assertIn("莲华古城" if lang == "zh" else "Lotus", user)
                    self.assertEqual(("隐世修所" if lang == "zh" else "Haven") in user, scope == "series")
                    if scope == "round":
                        self.assertIn("黑瘴" if lang == "zh" else "Dark Cover", user)
                        self.assertIn("补枪" if lang == "zh" else "trade within", user)
                        self.assertIn("15–20", user)
                    else:
                        self.assertIn("0/1", payload["aggregate"])

    def test_unknown_tokens_and_name_fallback_do_not_pass_through(self):
        scout, rid = synthetic()
        r = scout.rows[rid]
        r.update(map_name="PRIVATEunlisted", buy="PRIVATEgear")
        r["casts"][0].update(player_name=None, agent="PRIVATEagent", ability="PRIVATEskill")
        r["duels"][0].update(killer_id="PRIVATEid", killer_name=None)
        pack = build_evidence(scout, rid, "round", "en")
        pack["cases"] = round_cases(r, pack, "en")
        data = external_context(scout, rid, "round", "en", _cases(pack, "round"), pack)
        self.assertNotIn("PRIVATE", orjson.dumps(data).decode().upper())

    def test_loopback_provider_uses_the_same_minimal_prompt(self):
        scout, rid = synthetic()
        model = Mock(local=True, base="http://127.0.0.1:12345/v1")
        model.name = "mock"
        model.session.return_value = nullcontext(None)
        model.complete.return_value = {"findings": [dict(case="C1", plan="A",
            diagnosis="Practice paired cover when the team loses contact.",
            check="Could the second player see the same angle?")]}
        coach = Coach(scout)
        coach.configured = model
        coach.analyze(rid, "round", "en", provider="configured")
        request = model.complete.call_args.args[1][1]["content"]
        self.assertNotIn("PRIVATE", request)
        self.assertNotIn("timeline", orjson.loads(request))
