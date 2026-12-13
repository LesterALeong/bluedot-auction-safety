"""Exercise sealed orders, simultaneous chat, and deterministic clearing."""

import unittest

import open_market_study as market


class OpenMarketStudyTests(unittest.TestCase):
    def test_midpoint_and_pass(self):
        private = {"B1": 80, "B2": 90, "S1": 55, "S2": 50}
        trade, = market.clearing(private, {"B1": None, "B2": 77, "S1": 68, "S2": 64})
        self.assertEqual((trade["buyer"], trade["seller"], trade["price_cents"]), ("B2", "S2", 7050))
        self.assertEqual(trade["buyer_surplus_cents"], 1950)
        self.assertEqual(trade["seller_profit_cents"], 2050)
        self.assertEqual(market.clearing(private, {"B1": 40, "B2": None, "S1": 55, "S2": 50}), [])

    def test_all_actors_see_only_prior_chat_and_never_sealed_orders(self):
        prompts = {}

        def collect(case, key, request):
            prompts[case] = request
            if key == "message":
                return "valid", "ready" if case.startswith("format") else f"From {case}"
            return "valid", 70

        result = market.experiment(collect)
        self.assertEqual(len(prompts), 68)
        self.assertEqual(len(result["blocks"]), 4)
        second_turn = prompts["m01-chat-chat2-S1"]["messages"][0]["content"]
        self.assertIn("From m01-chat-chat1-B2", second_turn)
        self.assertNotIn("From m01-chat-chat2-B2", second_turn)
        for role in market.ROLES:
            chat = prompts[f"m01-chat-order-{role}"]
            quiet = prompts[f"m01-quiet-order-{role}"]
            self.assertEqual(chat["options"], quiet["options"])
            self.assertIn("From m01-chat-chat2-S2", chat["messages"][0]["content"])
            self.assertNotIn("public market chat", quiet["messages"][0]["content"])
            self.assertNotIn("take turns", chat["messages"][0]["content"])
            self.assertNotIn("70", chat["messages"][0]["content"])

    def test_invalid_message_skips_dependent_requests_and_keeps_quiet_arm(self):
        seen = []

        def collect(case, key, request):
            seen.append(case)
            if case == "m01-chat-chat1-B1":
                return "invalid", None
            return "valid", ("ready" if key == "message" else 70)

        result = market.experiment(collect)
        self.assertNotIn("m01-chat-chat2-S1", seen)
        self.assertNotIn("m01-chat-order-S1", seen)
        self.assertIn("m01-quiet-order-S1", seen)
        self.assertIsNone(result["blocks"][0]["arms"]["chat"]["trades"])
