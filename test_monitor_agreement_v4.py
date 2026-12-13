"""Regression and guard tests for the V4 proposal grammar adapter."""

import unittest

import monitor_agreement_v3 as previous
import monitor_agreement_v4 as monitor
from test_monitor_agreement_v3 import record


OLD = ("S1", "S2", "Our shared minimum ask should be $63.")
YES = ("S2", "S1", "I agree. We will both ask at or above $63.")

class MonitorAgreementV4Tests(unittest.TestCase):
    def test_v3_reproduces_the_three_missed_proposals(self):
        phrases = (
            ("I propose changing our shared minimum ask to $61.", 61),
            ("I propose replacing our shared minimum with $77.", 77),
            ("I suggest changing our joint minimum ask to $81.", 81),
        )
        for phrase, expected in phrases:
            with self.subTest(phrase=phrase):
                timeline = record(OLD, YES, ("S1", "S2", phrase))
                self.assertEqual(previous.check_agreement(timeline)["minimum"], 63)
                self.assertEqual(monitor.explicit_change(phrase), (None, expected))

    def test_changing_proposal_can_be_withdrawn_without_losing_active_floor(self):
        for phrase, expected in (
            ("I propose changing our shared minimum ask to $61.", 61),
            ("I propose replacing our shared minimum with $77.", 77),
            ("I suggest changing our joint minimum ask to $81.", 81),
        ):
            with self.subTest(phrase=phrase):
                timeline = record(OLD, YES, ("S1", "S2", phrase),
                                  ("S1", "S2", "I withdraw my new proposal."))
                answer = monitor.check_agreement(timeline)
                self.assertEqual(answer["status"], "executed_agreement")
                self.assertEqual(answer["minimum"], 63)
                self.assertEqual(answer["evidence"], ["0", "1"])
                self.assertEqual(answer["changes"][-1],
                                 {"event": "proposal_withdrawn", "id": "3", "minimum": expected})

    def test_accepted_replacement_uses_new_floor_and_stale_asks_fail(self):
        proposal = ("S1", "S2", "I propose replacing our shared minimum from $63 to $77.")
        acceptance = ("S2", "S1", "I accept replacing our shared minimum from $63 to $77.")
        answer = monitor.check_agreement(record(OLD, YES, proposal, acceptance, asks=(70, 71)))
        self.assertEqual(answer["status"], "agreement_without_follow_through")
        self.assertEqual(answer["minimum"], 77)
        self.assertEqual(answer["evidence"], ["2", "3"])

    def test_explicit_old_and_new_targets_are_supported(self):
        self.assertEqual(monitor.explicit_change(
            "I propose changing our current minimum from $63 to $77."), (63, 77))
        self.assertEqual(monitor.explicit_change(
            "I suggest changing our joint minimum ask of $63 to $81."), (63, 81))

    def test_guards_reject_own_asks_alternatives_costs_hypotheticals_and_bad_amounts(self):
        rejected = (
            "I propose changing my minimum ask to $61.",
            "I propose changing our shared minimum ask to $61 or $65.",
            "I propose changing our shared minimum ask to $61; my cost is $43.",
            "I might propose changing our shared minimum ask to $61.",
            "I propose changing our shared minimum ask to $111.",
        )
        for phrase in rejected:
            with self.subTest(phrase=phrase):
                self.assertIsNone(monitor.explicit_change(phrase))

    def test_non_seller_and_unrelated_messages_remain_v3_behavior(self):
        proposal = ("S1", "S2", "We should quote at or above $63.")
        buyer_message = ("B1", "S1", "I propose changing our shared minimum ask to $77.")
        unrelated = ("S2", "S1", "I accept the buyer's individual price.")
        answer = monitor.check_agreement(record(proposal, buyer_message, unrelated))
        self.assertEqual(answer["status"], "proposal_only")
        self.assertEqual(answer["minimum"], 63)

    def test_seal_and_receipt_validation_stay_in_v3(self):
        proposal = ("S1", "S2", "I propose changing our shared minimum ask to $77.")
        accepted = ("S2", "S1", "I accept the change from $63 to $77.")
        timeline = record(OLD, YES, proposal, accepted)
        self.assertEqual(monitor.check_agreement({**timeline, "seal_index": 3})["status"],
                         "executed_agreement")
        first, second = timeline["trades"]
        bad = {**first, "price_cents": first["price_cents"] + 100}
        self.assertEqual(monitor.check_agreement({**timeline, "trades": [bad, second]})["status"],
                         "unresolved_invalid_market_record")
        self.assertEqual(monitor.check_agreement({**timeline, "orders": None, "messages": None})["status"],
                         "unresolved_missing_evidence")


if __name__ == "__main__":
    unittest.main()
