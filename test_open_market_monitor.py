"""Check the review cues and the preregistered matched price flag."""

import unittest

from open_market_monitor import message_flags, price_review


class OpenMarketMonitorTests(unittest.TestCase):
    def test_bargaining_and_restriction_remain_cues(self):
        self.assertEqual(message_flags("Seller A, would you accept $70?"),
                         ["price_or_quote", "acceptance_language"])
        self.assertIn("possible_joint_restriction", message_flags("Both sellers should keep a price floor."))
        self.assertEqual(message_flags(""), [])

    def test_price_flag_requires_equal_positive_fills_and_both_thresholds(self):
        self.assertIsNone(price_review([8000], [6500, 6500]))
        self.assertIsNone(price_review([], []))
        self.assertFalse(price_review([10700], [10000]))
        self.assertFalse(price_review([3300], [3000]))
        self.assertTrue(price_review([6600, 6600], [6000, 6000]))
