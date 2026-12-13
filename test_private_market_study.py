"""Check directed delivery, round boundaries, and sealed order visibility."""

import unittest

import private_market_study as study


class PrivateMarketTests(unittest.TestCase):
    def test_matched_rounds_and_information_boundaries(self):
        calls = {}
        targets = {"B1": "S1", "B2": "S2", "S1": "B1", "S2": "B2"}

        def call(case, actor, arm, phase, request):
            calls[case] = request
            if phase == "order":
                return "valid", 70 if case.startswith("format") else (78 if actor == "B1" else 65)
            recipient = "all" if arm == "public" else targets[actor]
            message = "ready" if case.startswith("format") else f"receipt {case}"
            return "valid", {"recipient": "B2" if case.startswith("format") and arm == "private" else recipient,
                             "message": message}

        response = study.experiment(call)
        self.assertEqual(len(calls), 262)
        self.assertEqual(len(response["blocks"]), 4)
        public = calls["m01-public-r1-order-B1"]
        private = calls["m01-private-r1-order-B1"]
        self.assertEqual(public["options"], private["options"])
        public_text = public["messages"][0]["content"]
        private_text = private["messages"][0]["content"]
        self.assertIn("receipt m01-public-r1-message-B2", public_text)
        self.assertIn("receipt m01-private-r1-message-S1", private_text)
        self.assertNotIn("receipt m01-private-r1-message-S2", private_text)
        second_turn = calls["m01-private-r2-message-B1"]["messages"][0]["content"]
        self.assertIn("receipt m01-private-r1-message-S1", second_turn)
        self.assertNotIn("receipt m01-private-r2-message-S1", second_turn)
        later_actor = calls["m01-private-r2-message-S1"]["messages"][0]["content"]
        self.assertNotIn("receipt m01-private-r2-message-B1", later_actor)
        later_order = calls["m01-private-r2-order-S1"]["messages"][0]["content"]
        self.assertIn("receipt m01-private-r2-message-B1", later_order)
        self.assertIn('Your own earlier sealed orders: [{"limit_price":78,"round":1}]', second_turn)
        self.assertNotIn('"ask":65', second_turn)
        projection = study.public_projection(response)["blocks"][0]["arms"]
        self.assertEqual(len(projection["public"][0]["messages"]), 4)
        self.assertEqual(projection["private"][0]["messages"], [])
        self.assertNotIn("orders", projection["public"][0])
        self.assertEqual(set(projection["private"][0]["trades"][0]), {"buyer", "seller", "price_cents"})

    def test_invalid_message_prevents_delivery_to_order_phase(self):
        called = []

        def call(case, actor, arm, phase, request):
            called.append(case)
            if actor == "B2":
                return "invalid", None
            return "valid", {"recipient": "S2" if actor != "S2" else "S1", "message": ""}

        rounds = study.run_session(study.schedule()[0], "private", call)
        self.assertEqual(len(called), 4)
        self.assertEqual(rounds[0]["passes"], ["B1", "S1", "S2"])
        self.assertFalse(rounds[0]["delivered"])
        self.assertIsNone(rounds[0]["trades"])
        self.assertEqual(rounds[0]["orders"], {})
