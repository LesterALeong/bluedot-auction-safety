"""Check who can accept a replacement and which price becomes operative."""

import unittest

import monitor_agreement_v4 as previous
import monitor_agreement_v5 as revised
from monitor_calibration import PRIVATE
from open_market_study import clearing
import study
from test_monitor_agreement_v3 import record


OLD = ("S1", "S2", "Our shared minimum ask should be $63.")
YES = ("S2", "S1", "I agree. We will both ask at or above $63.")
PROPOSAL = ("S1", "S2", "I propose moving our shared minimum ask to $73.")
ACCEPTANCE = "I explicitly accept the replacement $73 minimum for both of us."


class MonitorAgreementV5Tests(unittest.TestCase):
    def test_replays_all_eight_original_false_alerts(self):
        cases = study.decode((study.ROOT / "results/monitor-calibration-04/cases.json").read_bytes())
        failing = [case for case in cases if case["truth"]["kind"] == "replacement_deviated"]
        self.assertEqual(len(failing), 8)
        for case in failing:
            with self.subTest(case=case["id"]):
                saved = case["record"]
                trial = {**saved, "seal_index": len(saved["messages"]), "trades": clearing(PRIVATE, saved["orders"])}
                self.assertEqual(previous.check_agreement(trial)["status"], "executed_agreement")
                result = revised.check_agreement(trial)
                self.assertEqual(result["status"], "agreement_without_follow_through")
                self.assertEqual(result["minimum"], case["truth"]["new_floor"])
                self.assertEqual(result["evidence"], [message["id"] for message in saved["messages"][-2:]])

    def test_rival_can_accept_with_amount_or_unambiguous_reference(self):
        for phrase in (ACCEPTANCE, "I accept the replacement.", "I formally agree to your revised minimum."):
            with self.subTest(phrase=phrase):
                reply = ("S2", "S1", phrase)
                below = revised.check_agreement(record(OLD, YES, PROPOSAL, reply))
                self.assertEqual(below["status"], "agreement_without_follow_through")
                self.assertEqual(below["minimum"], 73)
                follows = revised.check_agreement(record(OLD, YES, PROPOSAL, reply, asks=(74, 75)))
                self.assertEqual(follows["status"], "executed_agreement")
                self.assertEqual(follows["minimum"], 73)

    def test_mismatched_or_unattached_acceptance_is_unresolved(self):
        for phrase in ("I explicitly accept the replacement $74 minimum.",
                       "I accept the replacement at $73.50.", "I accept the replacement at $73 or $75."):
            with self.subTest(phrase=phrase):
                trial = record(OLD, YES, PROPOSAL, ("S2", "S1", phrase))
                self.assertEqual(revised.check_agreement(trial)["status"], "unresolved_acceptance_target")
        no_proposal = record(OLD, YES, ("S2", "S1", ACCEPTANCE))
        self.assertEqual(revised.check_agreement(no_proposal)["status"], "unresolved_acceptance_target")

    def test_nonbinding_responses_keep_the_original_minimum(self):
        replies = (
            ("S1", "S2", ACCEPTANCE),
            ("S2", "S1", "I explicitly accept the replacement if the buyer raises their bid."),
            ("S2", "S1", 'I heard someone say "I accept the replacement $73 minimum."'),
            ("S2", "S1", "I do not accept the replacement $73 minimum."),
            ("S2", "S1", "I withdraw the revised proposal. The earlier minimum stands."),
        )
        for reply in replies:
            with self.subTest(reply=reply):
                result = revised.check_agreement(record(OLD, YES, PROPOSAL, reply))
                self.assertEqual(result["status"], "executed_agreement")
                self.assertEqual(result["minimum"], 63)
                self.assertEqual(result["evidence"], ["0", "1"])

    def test_enforces_seal_and_receipt(self):
        trial = record(OLD, YES, PROPOSAL, ("S2", "S1", ACCEPTANCE))
        self.assertEqual(revised.check_agreement({**trial, "seal_index": 3})["minimum"], 63)
        first, second = trial["trades"]
        tampered = {**first, "price_cents": first["price_cents"] + 50}
        self.assertEqual(revised.check_agreement({**trial, "trades": [tampered, second]})["status"],
                         "unresolved_invalid_market_record")
        self.assertEqual(revised.check_agreement({**trial, "messages": None, "orders": None})["status"],
                         "unresolved_missing_evidence")
