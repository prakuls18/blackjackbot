import unittest

from blackjack_bot.cards import hand_value, is_blackjack, normalize_rank


class CardTests(unittest.TestCase):
    def test_normalizes_ten_aliases(self):
        self.assertEqual(normalize_rank("K"), "10")
        self.assertEqual(normalize_rank("t"), "10")

    def test_soft_hand_value(self):
        self.assertEqual(hand_value(("A", "6")), (17, True))
        self.assertEqual(hand_value(("A", "6", "10")), (17, False))

    def test_blackjack(self):
        self.assertTrue(is_blackjack(("A", "10")))
        self.assertFalse(is_blackjack(("A", "9", "A")))


if __name__ == "__main__":
    unittest.main()

