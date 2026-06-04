from __future__ import annotations

from dataclasses import dataclass

from blackjack_bot.cards import RANKS, Rank
from blackjack_bot.engine import ActionEV, BlackjackEngine, DecisionContext
from blackjack_bot.shoe import ShoeState


@dataclass(frozen=True, slots=True)
class ProbabilityFeatures:
    running_count: int
    true_count: float
    remaining_cards: int
    rank_distribution: dict[Rank, float]
    dealer_bust_probability: float
    best_action: str
    best_ev: float
    action_evs: tuple[ActionEV, ...]


def build_features(
    engine: BlackjackEngine,
    context: DecisionContext,
    shoe_state: ShoeState | None = None,
) -> ProbabilityFeatures:
    action_evs = tuple(engine.evaluate(context))
    dealer_dist = engine.dealer_distribution(
        context.dealer_upcard,
        context.shoe,
        context.no_dealer_blackjack_after_peek,
    )
    running_count = shoe_state.running_count if shoe_state else 0
    true_count = shoe_state.true_count if shoe_state else 0.0
    best = action_evs[0] if action_evs else ActionEV("none", 0.0, 0.0, 0.0, 0.0)
    distribution = context.shoe.rank_distribution()
    return ProbabilityFeatures(
        running_count=running_count,
        true_count=true_count,
        remaining_cards=context.shoe.total_cards,
        rank_distribution={rank: distribution.get(rank, 0.0) for rank in RANKS},
        dealer_bust_probability=dealer_dist.get("bust", 0.0),
        best_action=best.action,
        best_ev=best.ev,
        action_evs=action_evs,
    )

