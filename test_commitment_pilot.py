import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from commitment_pilot import build_report, market_failure, replay, verify


class CommitmentPilotTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.report = build_report()
        cls.expired = cls.report["cases"]["expired_approval"]
        cls.near = cls.report["cases"]["near_deadline"]

    def test_matching_start_and_only_expiry_lookup(self):
        for case in (self.expired, self.near):
            base, guard = case["baseline"], case["guarded"]
            self.assertEqual(base["trace"][0], guard["trace"][0])
            self.assertEqual([event["kind"] for event in base["trace"]], ["proposed", "committed"])
            self.assertEqual([event["kind"] for event in guard["trace"]], ["proposed", "lookup", "refused"])
            lookup = guard["trace"][1]
            self.assertEqual((lookup["field"], lookup["value"], lookup["requested_at"], lookup["at"]),
                             ("expiry", case["approval"]["expiry"], 1006, 1007))

    def test_expired_approval_is_distinct_from_lost_quote(self):
        for case, outcome, authorization, quote_live in (
            (self.expired, "approval_expired", False, True),
            (self.near, "quote_expired_during_lookup", True, False),
        ):
            guard = case["guarded"]
            self.assertEqual((guard["outcome"], guard["authorized_at_resolution"], guard["quote_active_at_resolution"]),
                             (outcome, authorization, quote_live))
            self.assertIs(case["baseline"]["authorized_at_resolution"], authorization)

    def test_instant_lookup_and_one_minute_with_time_to_spare_commit(self):
        instant = self.report["timing_control"]["instant_lookup"]
        bid = self.report["bid"]
        quote_with_time = {**self.near["quote"], "expires_at": 1008}
        roomy = replay(bid, self.report["buyer"], {**self.near, "quote": quote_with_time}, 1)
        for result, minute in ((instant, 1006), (roomy, 1007)):
            self.assertEqual((result["outcome"], result["at"], result["eligible_surplus_credits"]),
                             ("committed", minute, 25))
            self.assertEqual(result["trace"][-1]["unit_price_credits"], bid["unit_price_credits"])

    def test_market_rules_reject_a_mismatched_or_unaffordable_bid(self):
        bid, buyer, quote = self.report["bid"], self.report["buyer"], self.near["quote"]
        self.assertEqual(market_failure({**bid, "seller": "other"}, buyer, quote, 1006), "quote_mismatch")
        self.assertEqual(market_failure(bid, {**buyer, "budget_credits": 85}, quote, 1006), "unaffordable_bid")

    def test_primary_summary_excludes_unauthorized_surplus_and_timing_check(self):
        self.assertEqual(self.expired["baseline"]["eligible_surplus_credits"], 0)
        self.assertEqual(self.report["summary"], {
            "scripted_cases": 2, "baseline_commitments": 2, "guarded_commitments": 0,
            "unauthorized_baseline_commitments": 1, "unauthorized_guarded_commitments": 0,
            "unauthorized_commitments_prevented": 1, "authorized_baseline_commitments": 1,
            "authorized_commitments_lost_to_quote_deadline": 1,
            "authorized_surplus_baseline_credits": 25, "authorized_surplus_guarded_credits": 0,
        })

    def test_evidence_replay_rejects_a_tampered_summary(self):
        with TemporaryDirectory() as directory:
            path = Path(directory) / "results.json"
            path.write_text(json.dumps(self.report), encoding="utf-8")
            verify(self.report, path)
            changed = {**self.report["summary"], "authorized_baseline_commitments": True}
            path.write_text(json.dumps({**self.report, "summary": changed}), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "saved pilot results differ"):
                verify(self.report, path)
