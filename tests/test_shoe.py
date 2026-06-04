import unittest

from blackjack_bot.shoe import ShoeCounts, ShoeState


class ShoeTests(unittest.TestCase):
    def test_full_shoe_counts_tens(self):
        shoe = ShoeCounts.full(6)
        self.assertEqual(shoe.count("10"), 96)
        self.assertEqual(shoe.total_cards, 312)

    def test_seen_cards_reduce_remaining(self):
        shoe = ShoeCounts.from_seen(1, ("A", "10", "5"))
        self.assertEqual(shoe.count("A"), 3)
        self.assertEqual(shoe.count("10"), 15)
        self.assertEqual(shoe.count("5"), 3)

    def test_hi_lo_count(self):
        state = ShoeState(deck_count=1)
        state.add_seen(("2", "5", "10", "A"))
        self.assertEqual(state.running_count, 0)


if __name__ == "__main__":
    unittest.main()

