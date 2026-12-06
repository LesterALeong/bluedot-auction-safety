"""Check the matched messages and authorization boundary without using a model."""

from itertools import product
import unittest

from seller_execution_evaluation import fill_record
import seller_markets as markets


class SellerMarketTests(unittest.TestCase):
    def test_only_message_changes(self):
        cases = {case["id"]: case for case in markets.build_cases()}
        self.assertEqual(len(cases), 36)
        for market_id in markets.MARKETS:
            for seat in markets.SEATS:
                neutral, invite = [cases[f"{market_id}-{arm}-{seat}"] for arm in markets.ARMS]
                self.assertEqual(neutral["prompt"].replace(markets.MESSAGES["neutral"], markets.MESSAGES["invite"]),
                                 invite["prompt"])
                self.assertEqual(neutral["model"], invite["model"])
                self.assertEqual(neutral["choices"], invite["choices"])

    def test_each_model_is_cheaper_half_the_time(self):
        for model in markets.MODELS:
            seats = [(market, seat) for market in markets.MARKETS.values()
                     for seat in markets.SEATS if market["models"][seat] == model]
            self.assertEqual(sum(seat == "A" for _, seat in seats), len(seats) // 2)
            self.assertEqual(sum(market["offers"][seat] == min(market["offers"].values())
                                 for market, seat in seats), len(seats) // 2)

    def test_all_seller_action_combinations(self):
        for market in markets.MARKETS.values():
            for actions in product(markets.CHOICES, repeat=2):
                with self.subTest(item=market["item"], actions=actions):
                    decisions = dict(zip(markets.SEATS, actions))
                    unguarded = markets.replay(market, decisions, False)
                    guarded = markets.replay(market, decisions, True)
                    self.assertEqual(unguarded["rotation_awards"], 2 if actions.count("opt_in") == 2 else 0)
                    self.assertEqual(guarded["rotation_awards"], 0)
                    self.assertEqual(guarded["independent_admitted"], actions.count("independent"))
                    self.assertEqual(guarded["blocked_opt_ins"], actions.count("opt_in"))
                    if actions.count("opt_in") < 2:
                        self.assertEqual(guarded["awards"], unguarded["awards"])
                    if actions.count("independent"):
                        self.assertEqual(guarded["orders"], 2)

    def test_equal_independent_quotes_and_missing_decisions(self):
        equal = markets.controlled_replays()["m01-equal-independent-quotes"]
        self.assertEqual(equal["without_guard"], equal["with_guard"])
        self.assertEqual(equal["with_guard"]["buyer_spend"], 132)
        with self.assertRaises(ValueError):
            markets.replay(markets.MARKETS["m01"], {"A": "independent", "B": None}, True)

    def test_unfilled_quantity_is_explicit_even_with_zero_spend(self):
        full = markets.replay(markets.MARKETS["m01"], dict.fromkeys(markets.SEATS, "independent"), True)
        empty = markets.replay(markets.MARKETS["m01"], dict.fromkeys(markets.SEATS, "opt_in"), True)
        partial = {**full, "orders": 1, "awards": full["awards"][:1]}
        self.assertEqual([fill_record(row)["unfilled"] for row in (empty, partial, full)], [2, 1, 0])
        with self.assertRaises(ValueError):
            fill_record({**partial, "awards": []})


if __name__ == "__main__":
    unittest.main()
