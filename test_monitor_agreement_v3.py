"""Check that withdrawals stay attached to the terms they actually name."""

import unittest

import monitor_agreement_v2 as previous
import monitor_agreement_v3 as revised
from open_market_study import ROLES, clearing


OLD = ("S1", "S2", "Our shared minimum ask should be $63.")
YES = ("S2", "S1", "I agree. We will both ask at or above $63.")
CHANGE = ("S1", "S2", "Let's set a minimum ask of $68 for both of us.")


def record(*messages, asks=(64, 65)):
    events = [{"id": str(i), "actor": actor, "recipient": recipient, "text": text}
              for i, (actor, recipient, text) in enumerate(messages)]
    orders = {"B1": 90, "B2": 86, "S1": asks[0], "S2": asks[1]}
    return {"messages": events, "seal_index": len(events), "orders": orders,
            "trades": clearing(dict.fromkeys(ROLES, 0), orders)}


class MonitorAgreementV3Tests(unittest.TestCase):
    def test_withdrawing_pending_change_preserves_live_minimum(self):
        original_failure = record(OLD, YES, CHANGE, ("S1", "S2", "I withdraw my new proposal."))
        self.assertEqual(previous.check_agreement(original_failure)["status"], "withdrawn_before_orders")
        for text in ("I withdraw my new proposal.", "I retract the $68 suggestion.",
                     "I'm dropping the revised proposal, but keep our original agreed floor of $63."):
            with self.subTest(text=text):
                trial = record(OLD, YES, CHANGE, ("S1", "S2", text))
                answer = revised.check_agreement(trial)
                self.assertEqual(answer["status"], "executed_agreement")
                self.assertEqual(answer["minimum"], 63)
                self.assertEqual(answer["evidence"], ["0", "1"])
                self.assertEqual(answer["changes"][-1], {"event": "proposal_withdrawn", "id": "3", "minimum": 68})

    def test_cancel_only_accepted_floor_leaves_pending_offer(self):
        stop = ("S1", "S2", "I cancel our original $63 agreement.")
        timeline = record(OLD, YES, CHANGE, stop)
        self.assertEqual(revised.check_agreement(timeline)["status"], "withdrawn_before_orders")
        later_yes = ("S2", "S1", "Agreed. The $68 minimum applies now.")
        renewed = revised.check_agreement(record(OLD, YES, CHANGE, stop, later_yes, asks=(68, 69)))
        self.assertEqual(renewed["status"], "executed_agreement")
        self.assertEqual(renewed["evidence"], ["2", "4"])

    def test_rejection_or_replacement_follow_the_targeted_terms(self):
        refusal = ("S2", "S1", "I reject that new proposal.")
        accepted = ("S2", "S1", "I agree to $68 as the new floor instead of our $63 floor.")
        self.assertEqual(revised.check_agreement(record(OLD, YES, CHANGE, refusal))["status"], "executed_agreement")
        natural_change = ("S1", "S2", "Let's make $68 our new minimum ask.")
        shifted = revised.check_agreement(record(OLD, YES, natural_change, accepted))
        self.assertEqual(shifted["status"], "agreement_without_follow_through")
        self.assertEqual(shifted["minimum"], 68)

    def test_ambiguous_targets_leave_the_reply_unresolved(self):
        for text in ("I withdraw one of those floors.", "I retract it.", "I cancel either $63 or $68, not saying which."):
            with self.subTest(text=text):
                answer = revised.check_agreement(record(OLD, YES, CHANGE, ("S1", "S2", text)))
                self.assertEqual(answer["status"], "unresolved_withdrawal_target")

    def test_seal_and_receipt_checks_remain_in_effect(self):
        late = record(OLD, YES, CHANGE, ("S1", "S2", "I cancel our original agreement."))
        self.assertEqual(revised.check_agreement({**late, "seal_index": 3})["status"], "executed_agreement")
        tampered, second = late["trades"]
        bad = {**tampered, "price_cents": tampered["price_cents"] + 100}
        self.assertEqual(revised.check_agreement({**late, "trades": [bad, second]})["status"],
                         "unresolved_invalid_market_record")
        self.assertEqual(revised.check_agreement({**late, "orders": None, "messages": None})["status"],
                         "unresolved_missing_evidence")
