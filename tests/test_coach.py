"""Grounding and failure handling for the model-assisted decisions."""

from contextlib import nullcontext
from unittest import TestCase
from unittest.mock import Mock

from scout.coach import Coach, ModelFailure, _cases, _check_sides, _diagnosis, messages, validate
from scout.coach_decisions import round_cases
from scout.coach_evidence import build_evidence
from scout.coach_playbook import PLAYBOOK
from tests.test_coach_evidence import fake, kill, row


def answer(**changes):
    return {"findings": [dict({"case": "C1", "plan": "A", "diagnosis": "队友被隔开时应先保住第二道枪线。",
                               "check": "能否看到队友有补枪角度？"}, **changes)]}


class CoachAnalysisTests(TestCase):
    def setUp(self):
        self.row = row(1, won=True)
        self.row.update(first_kill=False, first_kill_ms=3000, plant_ms=8000,
                        duels=[kill(False, "b1", "a1", 3000), kill(True, "a2", "b1", 3500),
                               kill(False, "b2", "a3", 12500), kill(False, "b3", "a2", 13100)])
        self.rid = self.row["rid"]
        self.scout = fake([self.row])
        self.model = Mock(local=True)
        self.model.name = "test"
        self.model.session.side_effect = lambda _: nullcontext("local")
        self.model.complete.return_value = answer()
        self.coach = Coach(self.scout, self.model)

    def test_round_pivots_and_evidence(self):
        pack = build_evidence(self.scout, self.rid, "round", "zh")
        picks = {p["topic"]: p for p in round_cases(self.row, pack, "zh")}
        self.assertIn("补枪", picks["defense_recovery"]["observation"])
        self.assertIn("0.6 秒", picks["contact"]["observation"])
        self.assertIn("4.5 秒", picks["retake"]["observation"])
        self.assertNotIn("postplant", picks)
        self.assertEqual([pack["evidence"][k]["elapsed_ms"] for k in picks["contact"]["refs"]],
                         [12500, 13100])
        self.row.update(side="attacker", planted=True)
        actual = self.coach.analyze(self.rid, "round", "zh")
        self.assertEqual(actual["drill"], PLAYBOOK["postplant"][0]["drill"][0])
        self.assertEqual(actual["findings"][0]["refs"][0]["elapsed_ms"], 8000)

    def test_cache_is_snapshot_scope_and_language_specific(self):
        args = self.rid, "round", "zh"
        first = self.coach.analyze(*args)
        self.assertFalse(first["cached"])
        self.assertFalse(set(first) & {"cases", "evidence", "events"})
        self.assertTrue(self.coach.analyze(*args)["cached"])
        self.assertFalse(self.coach.analyze(self.rid, "map", "zh")["cached"])
        self.assertFalse(self.coach.analyze(self.rid, "series", "zh")["cached"])
        self.model.complete.return_value = answer(diagnosis="Prioritize a paired clear.", check="Was there cover?")
        english = self.coach.analyze(self.rid, "round", "en")
        self.assertEqual(english["drill"], PLAYBOOK["retake"][0]["drill"][1])
        self.assertEqual(self.model.complete.call_count, 4)

    def test_no_injected_facts_or_cross_scope_links(self):
        pack = build_evidence(self.scout, self.rid, "map", "zh")
        cases = _cases(pack, "map")
        self.assertNotIn(self.rid, messages(pack, cases, "map", "zh")[1]["content"])
        for result in (None, {}, answer(case="C31"), answer(plan="X"), answer(check=None),
                       answer(refs=["untrusted"]), answer(diagnosis="我方守包胜率为99%"),
                       answer(check="没有具体问题。"), {"findings": answer()["findings"]*2}):
            with self.subTest(result=result), self.assertRaises(ModelFailure):
                validate(result, pack, cases, "zh")

    def test_retry_only_invalid_and_do_not_cache_failure(self):
        args = self.rid, "map", "zh"
        self.model.complete.side_effect = [answer(case="unknown"), answer(plan="X"),
                                           ModelFailure("timeout"), {}, answer()]
        for code in ("invalid", "timeout"):
            with self.assertRaisesRegex(ModelFailure, code):
                self.coach.analyze(*args)
            self.assertFalse(self.coach.cache)
        self.assertFalse(self.coach.analyze(*args)["cached"])
        self.assertEqual(self.model.complete.call_count, 5)

    def test_busy_is_non_blocking(self):
        with self.coach.lock, self.assertRaisesRegex(ModelFailure, "busy"):
            self.coach.analyze(self.rid, "round", "zh")
        self.model.session.assert_not_called()

    def test_rejects_explicit_side_reversals(self):
        for topic, text in [
            ("retake", "需防范对手利用时间差完成拆包。"),
            ("postplant", "我方回防时要尽快拆包。"),
            ("attack_open", "Our team must defuse the spike."),
            ("defense_open", "They can defuse after we plant."),
        ]:
            with self.subTest(topic=topic), self.assertRaises(ModelFailure):
                _check_sides(text, topic)
        _check_sides("我方下包后，利用交叉火力阻止对手拆包。", "postplant")
        _check_sides("对手下包后我方回防，掩护队友拆包。", "retake")
        _check_sides("After they plant, we must defuse.", "retake")
        text = "回防前先检查时间。需警惕对方假拆骗双拉。胜率不足三成。时间足够时优先清近点。"
        self.assertEqual(_diagnosis(text, "zh", "retake"), "回防前先检查时间。时间足够时优先清近点。")
        with self.assertRaises(ModelFailure):
            _diagnosis("警惕对方假拆骗双拉。", "zh", "retake")
        self.assertEqual(_diagnosis("回防失利源于急于拆包。若时间足够，可优先清理近点。", "zh", "retake"),
                         "若时间足够，可优先清理近点。")

    def test_postplant_contrast_excludes_no_kill_round(self):
        rows = [row(i, won=(i == 1)) for i in (1, 2, 3)]
        for r in rows:
            r.update(plant_ms=18000, buy="full", opp_buy="full")
        rows[0]["duels"] = [kill(True, "a1", "b1", 19000)]
        rows[1]["duels"] = [kill(False, "b1", "a1", 20000)]
        rows[2]["duels"] = [kill(False, "b2", "a2", 18000)]
        pack = build_evidence(fake(rows), rows[0]["rid"], "map", "zh")
        retake = next(c for c in pack["cases"] if c["topic"] == "retake")
        self.assertIn("我方胜1/3", retake["observation"])
        self.assertIn("我方先击杀 1/1 · 对手先击杀 0/1。未分组 1 局", retake["observation"])

    def test_opening_trade_contrast_excludes_killers_second_victim(self):
        rows = [row(i, won=(i == 1)) for i in (1, 2)]
        for r in rows:
            r.update(first_kill=False, first_kill_ms=1000, opp_buy="full",
                     duels=[kill(False, "b1", "a1", 1000), kill(True, "a2", "b1", 6000)])
        rows[1]["duels"].insert(1, kill(False, "b1", "a3", 4000))
        pack = build_evidence(fake(rows), rows[0]["rid"], "map", "zh")
        case = next(c for c in pack["cases"] if c["topic"] == "defense_recovery")
        self.assertIn("首杀者被补 1/1 · 未计补枪 0/1", case["observation"])
