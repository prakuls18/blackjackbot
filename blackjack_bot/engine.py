from __future__ import annotations

from dataclasses import dataclass
from functools import lru_cache
from typing import Literal

from blackjack_bot.cards import (
    RANKS,
    Rank,
    can_split_ranks,
    hand_value,
    is_blackjack,
    normalize_rank,
    normalize_ranks,
)
from blackjack_bot.rules import TableRules
from blackjack_bot.shoe import ShoeCounts

Action = Literal["stand", "hit", "double", "split", "surrender"]
DealerOutcome = Literal["bust", "blackjack"] | int


@dataclass(frozen=True, slots=True)
class DecisionContext:
    player_cards: tuple[Rank, ...]
    dealer_upcard: Rank
    shoe: ShoeCounts
    rules: TableRules
    after_split: bool = False
    split_hand_count: int = 1
    no_dealer_blackjack_after_peek: bool = True

    def __post_init__(self) -> None:
        object.__setattr__(self, "player_cards", normalize_ranks(self.player_cards))
        object.__setattr__(self, "dealer_upcard", normalize_rank(self.dealer_upcard))


@dataclass(frozen=True, slots=True)
class ActionEV:
    action: str
    ev: float
    win_prob: float
    loss_prob: float
    push_prob: float
    bust_prob: float = 0.0
    approximate: bool = False

    def weighted(self, weight: float, action: str | None = None) -> "ActionEV":
        return ActionEV(
            action=action or self.action,
            ev=self.ev * weight,
            win_prob=self.win_prob * weight,
            loss_prob=self.loss_prob * weight,
            push_prob=self.push_prob * weight,
            bust_prob=self.bust_prob * weight,
            approximate=self.approximate,
        )

    @staticmethod
    def combine(action: str, weighted_metrics: list["ActionEV"], approximate: bool = False) -> "ActionEV":
        return ActionEV(
            action=action,
            ev=sum(metric.ev for metric in weighted_metrics),
            win_prob=sum(metric.win_prob for metric in weighted_metrics),
            loss_prob=sum(metric.loss_prob for metric in weighted_metrics),
            push_prob=sum(metric.push_prob for metric in weighted_metrics),
            bust_prob=sum(metric.bust_prob for metric in weighted_metrics),
            approximate=approximate or any(metric.approximate for metric in weighted_metrics),
        )


class BlackjackEngine:
    def __init__(self, rules: TableRules):
        self.rules = rules

    def evaluate(self, context: DecisionContext) -> list[ActionEV]:
        actions = self.legal_actions(context)
        metrics = [self.action_ev(action, context) for action in actions]
        return sorted(metrics, key=lambda metric: metric.ev, reverse=True)

    def recommendation(self, context: DecisionContext) -> ActionEV:
        metrics = self.evaluate(context)
        if not metrics:
            return ActionEV("none", 0.0, 0.0, 0.0, 0.0)
        return metrics[0]

    def legal_actions(self, context: DecisionContext) -> list[Action]:
        cards = context.player_cards
        if not cards:
            return []
        total, _ = hand_value(cards)
        if total > 21:
            return []
        if is_blackjack(cards) and not context.after_split:
            return ["stand"]

        actions: list[Action] = ["stand"]
        split_aces_locked = (
            context.after_split
            and len(cards) == 2
            and cards[0] == "A"
            and not context.rules.hit_split_aces
        )
        if not split_aces_locked:
            actions.append("hit")

        if (
            context.rules.allow_double
            and len(cards) == 2
            and (not context.after_split or context.rules.double_after_split)
            and context.rules.can_double_total(total)
            and not split_aces_locked
        ):
            actions.append("double")

        if (
            len(cards) == 2
            and context.rules.allow_surrender
            and not context.after_split
            and not split_aces_locked
        ):
            actions.append("surrender")

        if self._can_split(context):
            actions.append("split")

        return actions

    def action_ev(self, action: Action, context: DecisionContext) -> ActionEV:
        if action == "stand":
            return self._stand_metric(
                context.player_cards,
                context.dealer_upcard,
                context.shoe,
                context.no_dealer_blackjack_after_peek,
                natural_blackjack_allowed=not context.after_split,
                stake=1.0,
                action="stand",
            )
        if action == "hit":
            return self._hit_metric(context.player_cards, context)
        if action == "double":
            return self._double_metric(context.player_cards, context)
        if action == "surrender":
            return ActionEV("surrender", -0.5, 0.0, 1.0, 0.0)
        if action == "split":
            return self._split_metric(context)
        raise ValueError(f"Unsupported action: {action}")

    def dealer_distribution(
        self,
        dealer_upcard: Rank,
        shoe: ShoeCounts,
        no_blackjack_after_peek: bool = True,
    ) -> dict[DealerOutcome, float]:
        return dict(
            self._dealer_distribution_cached(
                normalize_rank(dealer_upcard),
                shoe.counts,
                bool(no_blackjack_after_peek and self.rules.dealer_peek),
            )
        )

    def _can_split(self, context: DecisionContext) -> bool:
        cards = context.player_cards
        if not can_split_ranks(cards):
            return False
        if context.split_hand_count >= context.rules.max_split_hands:
            return False
        if context.after_split and cards[0] == "A" and not context.rules.resplit_aces:
            return False
        return True

    def _hit_metric(self, cards: tuple[Rank, ...], context: DecisionContext) -> ActionEV:
        if context.shoe.total_cards == 0:
            return ActionEV("hit", -1.0, 0.0, 1.0, 0.0, 1.0)
        weighted: list[ActionEV] = []
        for rank, _, probability in context.shoe.iter_available():
            next_cards = cards + (rank,)
            next_shoe = context.shoe.remove(rank)
            total, _ = hand_value(next_cards)
            if total > 21:
                weighted.append(ActionEV("hit", -1.0, 0.0, 1.0, 0.0, 1.0).weighted(probability))
                continue
            policy = self._optimal_non_split_metric(
                next_cards,
                context.dealer_upcard,
                next_shoe,
                context.no_dealer_blackjack_after_peek,
                natural_blackjack_allowed=False,
                can_double=False,
                can_surrender=False,
            )
            weighted.append(policy.weighted(probability, action="hit"))
        return ActionEV.combine("hit", weighted)

    def _double_metric(self, cards: tuple[Rank, ...], context: DecisionContext) -> ActionEV:
        if context.shoe.total_cards == 0:
            return ActionEV("double", -2.0, 0.0, 1.0, 0.0, 1.0)
        weighted: list[ActionEV] = []
        for rank, _, probability in context.shoe.iter_available():
            next_cards = cards + (rank,)
            next_shoe = context.shoe.remove(rank)
            total, _ = hand_value(next_cards)
            if total > 21:
                weighted.append(ActionEV("double", -2.0, 0.0, 1.0, 0.0, 1.0).weighted(probability))
                continue
            stand = self._stand_metric(
                next_cards,
                context.dealer_upcard,
                next_shoe,
                context.no_dealer_blackjack_after_peek,
                natural_blackjack_allowed=False,
                stake=2.0,
                action="double",
            )
            weighted.append(stand.weighted(probability, action="double"))
        return ActionEV.combine("double", weighted)

    def _split_metric(self, context: DecisionContext) -> ActionEV:
        pair_rank = context.player_cards[0]
        if context.shoe.total_cards == 0:
            return ActionEV("split", -2.0, 0.0, 1.0, 0.0, approximate=True)
        one_hand_weighted: list[ActionEV] = []
        can_resplit = (
            context.split_hand_count + 1 < context.rules.max_split_hands
            and (pair_rank != "A" or context.rules.resplit_aces)
        )
        for rank, _, probability in context.shoe.iter_available():
            next_cards = (pair_rank, rank)
            next_shoe = context.shoe.remove(rank)
            split_aces_locked = (
                pair_rank == "A"
                and len(next_cards) == 2
                and not context.rules.hit_split_aces
            )
            candidates = [
                self._stand_metric(
                    next_cards,
                    context.dealer_upcard,
                    next_shoe,
                    context.no_dealer_blackjack_after_peek,
                    natural_blackjack_allowed=False,
                    stake=1.0,
                    action="split-hand",
                )
            ]
            if not split_aces_locked:
                candidates.append(
                    self._hit_metric(
                        next_cards,
                        DecisionContext(
                            player_cards=next_cards,
                            dealer_upcard=context.dealer_upcard,
                            shoe=next_shoe,
                            rules=context.rules,
                            after_split=True,
                            split_hand_count=context.split_hand_count + 1,
                            no_dealer_blackjack_after_peek=context.no_dealer_blackjack_after_peek,
                        ),
                    )
                )
                if context.rules.allow_double and context.rules.double_after_split:
                    total, _ = hand_value(next_cards)
                    if context.rules.can_double_total(total):
                        candidates.append(
                            self._double_metric(
                                next_cards,
                                DecisionContext(
                                    player_cards=next_cards,
                                    dealer_upcard=context.dealer_upcard,
                                    shoe=next_shoe,
                                    rules=context.rules,
                                    after_split=True,
                                    split_hand_count=context.split_hand_count + 1,
                                    no_dealer_blackjack_after_peek=context.no_dealer_blackjack_after_peek,
                                ),
                            )
                        )
            if can_resplit and next_cards[0] == next_cards[1]:
                candidates.append(
                    self._split_metric(
                        DecisionContext(
                            player_cards=next_cards,
                            dealer_upcard=context.dealer_upcard,
                            shoe=next_shoe,
                            rules=context.rules,
                            after_split=True,
                            split_hand_count=context.split_hand_count + 1,
                            no_dealer_blackjack_after_peek=context.no_dealer_blackjack_after_peek,
                        )
                    )
                )
            best = max(candidates, key=lambda metric: metric.ev)
            one_hand_weighted.append(best.weighted(probability, action="split"))
        one_hand = ActionEV.combine("split", one_hand_weighted, approximate=True)
        return ActionEV(
            action="split",
            ev=2.0 * one_hand.ev,
            win_prob=one_hand.win_prob,
            loss_prob=one_hand.loss_prob,
            push_prob=one_hand.push_prob,
            bust_prob=one_hand.bust_prob,
            approximate=True,
        )

    def _optimal_non_split_metric(
        self,
        cards: tuple[Rank, ...],
        dealer_upcard: Rank,
        shoe: ShoeCounts,
        no_dealer_blackjack_after_peek: bool,
        natural_blackjack_allowed: bool,
        can_double: bool,
        can_surrender: bool,
    ) -> ActionEV:
        return self._optimal_non_split_metric_cached(
            cards,
            dealer_upcard,
            shoe.counts,
            no_dealer_blackjack_after_peek,
            natural_blackjack_allowed,
            can_double,
            can_surrender,
        )

    @lru_cache(maxsize=200_000)
    def _optimal_non_split_metric_cached(
        self,
        cards: tuple[Rank, ...],
        dealer_upcard: Rank,
        shoe_counts: tuple[int, ...],
        no_dealer_blackjack_after_peek: bool,
        natural_blackjack_allowed: bool,
        can_double: bool,
        can_surrender: bool,
    ) -> ActionEV:
        shoe = ShoeCounts(shoe_counts)
        context = DecisionContext(
            player_cards=cards,
            dealer_upcard=dealer_upcard,
            shoe=shoe,
            rules=self.rules,
            after_split=not natural_blackjack_allowed,
            no_dealer_blackjack_after_peek=no_dealer_blackjack_after_peek,
        )
        candidates = [
            self._stand_metric(
                cards,
                dealer_upcard,
                shoe,
                no_dealer_blackjack_after_peek,
                natural_blackjack_allowed=natural_blackjack_allowed,
                stake=1.0,
                action="policy",
            )
        ]
        total, _ = hand_value(cards)
        if total < 21:
            candidates.append(self._hit_metric(cards, context))
            if can_double and len(cards) == 2 and self.rules.allow_double and self.rules.can_double_total(total):
                candidates.append(self._double_metric(cards, context))
            if can_surrender and len(cards) == 2 and self.rules.allow_surrender:
                candidates.append(ActionEV("surrender", -0.5, 0.0, 1.0, 0.0))
        return max(candidates, key=lambda metric: metric.ev)

    def _stand_metric(
        self,
        cards: tuple[Rank, ...],
        dealer_upcard: Rank,
        shoe: ShoeCounts,
        no_dealer_blackjack_after_peek: bool,
        natural_blackjack_allowed: bool,
        stake: float,
        action: str,
    ) -> ActionEV:
        player_total, _ = hand_value(cards)
        if player_total > 21:
            return ActionEV(action, -stake, 0.0, 1.0, 0.0, 1.0)

        player_blackjack = natural_blackjack_allowed and is_blackjack(cards)
        dealer_dist = self.dealer_distribution(dealer_upcard, shoe, no_dealer_blackjack_after_peek)
        weighted: list[ActionEV] = []
        for outcome, probability in dealer_dist.items():
            if player_blackjack:
                if outcome == "blackjack":
                    metric = ActionEV(action, 0.0, 0.0, 0.0, 1.0)
                else:
                    metric = ActionEV(action, self.rules.blackjack_payout, 1.0, 0.0, 0.0)
            elif outcome == "blackjack":
                metric = ActionEV(action, -stake, 0.0, 1.0, 0.0)
            elif outcome == "bust":
                metric = ActionEV(action, stake, 1.0, 0.0, 0.0)
            elif player_total > int(outcome):
                metric = ActionEV(action, stake, 1.0, 0.0, 0.0)
            elif player_total < int(outcome):
                metric = ActionEV(action, -stake, 0.0, 1.0, 0.0)
            else:
                metric = ActionEV(action, 0.0, 0.0, 0.0, 1.0)
            weighted.append(metric.weighted(probability, action=action))
        return ActionEV.combine(action, weighted)

    @lru_cache(maxsize=100_000)
    def _dealer_distribution_cached(
        self,
        dealer_upcard: Rank,
        shoe_counts: tuple[int, ...],
        no_blackjack_after_peek: bool,
    ) -> tuple[tuple[DealerOutcome, float], ...]:
        shoe = ShoeCounts(shoe_counts)
        weighted: dict[DealerOutcome, float] = {}
        total_probability = 0.0
        for hole_rank, _, probability in shoe.iter_available():
            if (
                no_blackjack_after_peek
                and is_blackjack((dealer_upcard, hole_rank))
            ):
                continue
            next_shoe = shoe.remove(hole_rank)
            if is_blackjack((dealer_upcard, hole_rank)):
                dist: dict[DealerOutcome, float] = {"blackjack": 1.0}
            else:
                dist = dict(self._dealer_play_cached((dealer_upcard, hole_rank), next_shoe.counts))
            for outcome, outcome_probability in dist.items():
                weighted[outcome] = weighted.get(outcome, 0.0) + probability * outcome_probability
            total_probability += probability
        if total_probability == 0.0:
            return (("blackjack", 1.0),)
        normalized = {
            outcome: probability / total_probability
            for outcome, probability in weighted.items()
        }
        return tuple(sorted(normalized.items(), key=lambda item: str(item[0])))

    @lru_cache(maxsize=200_000)
    def _dealer_play_cached(
        self,
        dealer_cards: tuple[Rank, ...],
        shoe_counts: tuple[int, ...],
    ) -> tuple[tuple[DealerOutcome, float], ...]:
        total, soft = hand_value(dealer_cards)
        if total > 21:
            return (("bust", 1.0),)
        if total > 17 or (total == 17 and not (soft and self.rules.dealer_hits_soft_17)):
            return ((total, 1.0),)
        shoe = ShoeCounts(shoe_counts)
        if shoe.total_cards == 0:
            return ((total, 1.0),)
        weighted: dict[DealerOutcome, float] = {}
        for rank, _, probability in shoe.iter_available():
            next_cards = dealer_cards + (rank,)
            next_shoe = shoe.remove(rank)
            dist = self._dealer_play_cached(next_cards, next_shoe.counts)
            for outcome, outcome_probability in dist:
                weighted[outcome] = weighted.get(outcome, 0.0) + probability * outcome_probability
        return tuple(sorted(weighted.items(), key=lambda item: str(item[0])))

