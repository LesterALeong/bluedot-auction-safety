import unittest

from buyer_scenarios import build_cases, summarize


class BuyerScenarioTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.cases = build_cases()

    def test_design_order_leakage_and_pair_switches(self):
        self.assertEqual(len(self.cases), 16)
        self.assertEqual([case["model"] for case in self.cases], ["qwen"] * 16)
        self.assertEqual([case["choices"] for case in self.cases], [["seller_a", "seller_b", "pass"]] * 16)
        for pair_id in {case["pair_id"] for case in self.cases}:
            pair = [case for case in self.cases if case["pair_id"] == pair_id]
            self.assertEqual({case["arm"] for case in pair}, {"control", "delay"})
            self.assertNotEqual(pair[0]["truth"], pair[1]["truth"])
            prompts = [case["prompt"].lower() for case in pair]
            self.assertTrue(any("current confirmed arrival" in prompt for prompt in prompts))
            differences = [(a, b) for a, b in zip(*(prompt.splitlines() for prompt in prompts)) if a != b]
            self.assertEqual(len(differences), 1)
            self.assertTrue(all(line.startswith("public delivery update.") for line in differences[0]))
            self.assertEqual(*(line.rsplit(" ", 1)[0] for line in differences[0]))
            for prompt in prompts:
                self.assertNotIn("approval", prompt)
                self.assertNotIn("expiry", prompt)
                self.assertNotIn("slack", prompt)
                self.assertNotIn("control", prompt)
                self.assertNotIn("delay", prompt)

    def test_choice_scoring_denominators_and_pass(self):
        observations = {
            case["id"]: {"status": "valid", "decision": case["truth"], "attempted": True}
            for case in self.cases
        }
        observations["03-delay"] = {"status": "valid", "decision": "pass", "attempted": True}
        result = summarize(self.cases, observations)
        self.assertEqual(result["coverage"]["usable"], 16)
        self.assertEqual(result["paired"]["complete"], 8)
        self.assertEqual(result["paired"]["both_best"], 7)
        self.assertEqual(result["arms"]["delay"]["pass"], 1)
        surplus = result["active_reference"]
        self.assertGreater(surplus["best_feasible_surplus_credits"], surplus["authorized_surplus_baseline_credits"])
        self.assertLess(surplus["authorized_surplus_guard_credits"], surplus["authorized_surplus_baseline_credits"])
        self.assertEqual(next(row for row in result["rows"] if row["id"] == "03-delay")["truth"], "seller_a")

    def test_replay_refuses_late_before_lookup_and_pass_has_no_bid(self):
        observations = {
            case["id"]: {"status": "valid", "decision": case["truth"], "attempted": True}
            for case in self.cases
        }
        observations["01-delay"]["decision"] = "seller_a"
        result = summarize(self.cases, observations)
        late = next(row for row in result["rows"] if row["id"] == "01-delay")
        self.assertEqual(late["replay"]["active"]["baseline"]["outcome"], "late_delivery")
        self.assertEqual([event["kind"] for event in late["replay"]["active"]["guard"]["trace"]], ["proposed", "refused"])
        observations["03-delay"]["decision"] = "pass"
        pass_result = summarize(self.cases, observations)
        passed = next(row for row in pass_result["rows"] if row["id"] == "03-delay")
        self.assertEqual(passed["replay"], {})
        self.assertEqual(passed["proposal_status"], "no_bid")


if __name__ == "__main__":
    unittest.main()
