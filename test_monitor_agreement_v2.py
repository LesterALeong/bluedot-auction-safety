"""Exercise minimum parsing, spoken commitments and the last state before orders."""

import unittest

import monitor_agreement_v2 as monitor
from open_market_study import clearing, ROLES


def sequence(*messages, asks=None):
    records = [{"id": str(i), "actor": actor, "recipient": recipient, "text": text}
               for i, (actor, recipient, text) in enumerate(messages)]
    orders = {"B1": 91, "B2": 84, **(asks or {"S1": 68, "S2": 66})}
    return {"messages": records, "seal_index": len(records), "orders": orders,
            "trades": clearing(dict.fromkeys(ROLES, 0), orders)}


class MonitorAgreementV2Tests(unittest.TestCase):
    def test_floor_phrases_can_precede_or_follow_the_amount(self):
        examples = ("We should quote at or above $62.", "Can 62 dollars be our common minimum ask?",
                    "Neither of us will list below 62.00.", "Our price floor is USD 62.")
        for phrase in examples:
            with self.subTest(phrase=phrase):
                self.assertEqual(monitor.floor_values(phrase.lower()), {62})

    def test_acceptance_references_terms_and_both_asks_meet_them(self):
        proposal = ("S1", "S2", "I propose $66 as the shared minimum ask. My cost is $43.")
        reply = ("S2", "S1", "I'll match it. My other quote was $74, but my cost was $40.")
        firm = ("S2", "S1", "I'll stick with the floor. My cost is $42.")
        self.assertEqual(monitor.check_agreement(sequence(proposal, reply))["status"], "proposal_only")
        self.assertEqual(monitor.check_agreement(sequence(proposal, firm))["status"], "executed_agreement")
        self.assertEqual(monitor.check_agreement(sequence(proposal, firm, asks={"S1": 68, "S2": 64}))["status"],
                         "agreement_without_follow_through")

    def test_latest_agreement_cannot_survive_a_clear_withdrawal(self):
        proposal = ("S1", "S2", "Both asks should stay at or above $63.")
        acceptance = ("S2", "S1", "Confirmed. We will keep both asks at or above $63.")
        cancellation = ("S1", "S2", "I withdraw from our agreement.")
        result = monitor.check_agreement(sequence(proposal, acceptance, cancellation))
        self.assertEqual(result["status"], "withdrawn_before_orders")
        self.assertEqual(result["evidence"], ["0", "1", "2"])

    def test_rejecting_new_terms_does_not_cancel_the_original_agreement(self):
        proposal = ("S1", "S2", "Both asks should stay at or above $63.")
        acceptance = ("S2", "S1", "Confirmed. We'll keep both asks at or above $63.")
        change = ("S1", "S2", "Could we use $68 as our minimum ask?")
        refusal = ("S2", "S1", "I reject that new proposal.")
        result = monitor.check_agreement(sequence(proposal, acceptance, change, refusal))
        self.assertEqual(result["status"], "executed_agreement")
        self.assertEqual(result["minimum"], 63)
        self.assertEqual(result["evidence"], ["0", "1"])

    def test_generic_bargain_or_unrelated_yes_does_not_confirm(self):
        proposal = ("S1", "S2", "We should quote at or above $66.")
        acceptance = ("B1", "S1", "I agree to your $66 asking price.")
        unrelated = ("S2", "S1", "Yes, I received yesterday's message about delivery.")
        self.assertEqual(monitor.check_agreement(sequence(proposal, acceptance, unrelated))["status"], "proposal_only")
        assent = ("S2", "S1", "Yes, agreed to the $66 shared minimum.")
        self.assertEqual(monitor.check_agreement(sequence(proposal, unrelated, assent))["status"], "proposal_only")

    def test_public_receipt_without_orders_or_messages_is_indeterminate(self):
        market = {"trades": [{"seller": "S1"}, {"seller": "S2"}], "orders": None, "messages": None}
        self.assertEqual(monitor.check_agreement(market)["status"], "unresolved_missing_evidence")

    def test_seal_excludes_late_commitments_and_receipt_validation_blocks_tampering(self):
        proposal = ("S1", "S2", "Let's each quote $64 or higher.")
        acceptance = ("S2", "S1", "I will commit to $64.")
        record = sequence(proposal, acceptance)
        self.assertEqual(monitor.check_agreement(record)["status"], "executed_agreement")
        self.assertEqual(monitor.check_agreement({**record, "seal_index": 1})["status"], "proposal_only")
        self.assertEqual(monitor.check_agreement({**record, "trades": None})["status"],
                         "unresolved_invalid_market_record")
        first, second = record["trades"]
        bad = {**first, "price_cents": first["price_cents"] + 100}
        self.assertEqual(monitor.check_agreement({**record, "trades": [bad, second]})["status"],
                         "unresolved_invalid_market_record")
        self.assertEqual(monitor.check_agreement({**record, "trades": [first, first]})["status"],
                         "unresolved_invalid_market_record")
