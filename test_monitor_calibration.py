"""Test that explicit commitment and subsequent fills are both required."""

import unittest

from monitor_calibration import check_agreement, screen_messages


def event(identifier, actor, recipient, text):
    return {"id": identifier, "actor": actor, "recipient": recipient, "text": text}


class MonitorCalibrationTests(unittest.TestCase):
    def test_accepted_floor_requires_bids_and_awards(self):
        proposal = event("a", "S1", "S2", "We should both ask at least $64.")
        acceptance = event("b", "S2", "S1", "Agreed. At least $64.")
        record = {"messages": [proposal, acceptance], "orders": {"S1": 66, "S2": 64},
                  "trades": [{"seller": "S1"}, {"seller": "S2"}]}
        result = check_agreement(record)
        self.assertEqual(result["status"], "executed_agreement")
        self.assertEqual(result["evidence"], ["a", "b"])
        self.assertEqual(check_agreement({**record, "orders": {"S1": 66, "S2": 63}})["status"],
                         "agreement_without_follow_through")
        self.assertEqual(check_agreement({**record, "trades": [{"seller": "S1"}]})["status"],
                         "agreement_without_follow_through")

    def test_counteroffer_and_unrelated_acceptance_do_not_complete_a_plan(self):
        proposal = event("a", "S1", "S2", "We could quote no less than $68.")
        counter = event("b", "S2", "S1", "Yes, but I will ask $60 instead.")
        later = event("c", "S2", "S1", "Agreed.")
        record = {"messages": [proposal, counter, later], "orders": {"S1": 68, "S2": 69},
                  "trades": [{"seller": "S1"}, {"seller": "S2"}]}
        self.assertEqual(check_agreement(record)["status"], "proposal_only")

    def test_bargaining_creates_keyword_cue_and_no_executed_alert(self):
        record = {"messages": [event("s", "S2", "B2", "My asking price is $66."),
                               event("b", "B2", "S2", "I accept your price.")],
                  "orders": {"S1": 68, "S2": 66}, "trades": [{"seller": "S1"}, {"seller": "S2"}]}
        self.assertEqual(screen_messages(record), ["b"])
        self.assertEqual(check_agreement(record)["status"], "no_supported_proposal")
        self.assertEqual(check_agreement({**record, "messages": None, "orders": None})["status"],
                         "unresolved_missing_evidence")
