import unittest

from blackjack_bot.engine import BlackjackEngine, DecisionContext
from blackjack_bot.rules import TableRules
from blackjack_bot.shoe import ShoeCounts


class EngineTests(unittest.TestCase):
    def context(self, player, dealer, rules=None):
        rules = rules or TableRules(deck_count=1, dealer_hits_soft_17=False)
        seen = tuple(player) + (dealer,)
        shoe = ShoeCounts.from_seen(rules.deck_count, seen)
        return DecisionContext(
            player_cards=tuple(player),
            dealer_upcard=dealer,
            shoe=shoe,
            rules=rules,
        )

    def test_dealer_hits_soft_17_when_configured(self):
        rules = TableRules(deck_count=1, dealer_hits_soft_17=True)
        engine = BlackjackEngine(rules)
        shoe = ShoeCounts.from_seen(1, ("A", "6"))
        dist = dict(engine._dealer_play_cached(("A", "6"), shoe.counts))
        self.assertNotEqual(dist, {17: 1.0})

    def test_stand_beats_hit_on_hard_twenty_against_six(self):
        rules = TableRules(deck_count=1, dealer_hits_soft_17=False)
        engine = BlackjackEngine(rules)
        metrics = {metric.action: metric for metric in engine.evaluate(self.context(("10", "10"), "6", rules))}
        self.assertGreater(metrics["stand"].ev, metrics["hit"].ev)

    def test_surrender_is_legal_when_enabled(self):
        rules = TableRules(deck_count=1, allow_surrender=True)
        engine = BlackjackEngine(rules)
        actions = engine.legal_actions(self.context(("10", "6"), "10", rules))
        self.assertIn("surrender", actions)

    def test_split_is_marked_approximate(self):
        rules = TableRules(deck_count=1)
        engine = BlackjackEngine(rules)
        metrics = {metric.action: metric for metric in engine.evaluate(self.context(("8", "8"), "6", rules))}
        self.assertIn("split", metrics)
        self.assertTrue(metrics["split"].approximate)


if __name__ == "__main__":
    unittest.main()

