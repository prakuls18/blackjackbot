from __future__ import annotations

from dataclasses import dataclass, field
from typing import Iterable

from blackjack_bot.cards import HI_LO_VALUES, RANKS, Rank, normalize_rank, normalize_ranks


@dataclass(frozen=True, slots=True)
class ShoeCounts:
    counts: tuple[int, ...]

    def __post_init__(self) -> None:
        if len(self.counts) != len(RANKS):
            raise ValueError(f"ShoeCounts expects {len(RANKS)} ranks")
        if any(count < 0 for count in self.counts):
            raise ValueError("ShoeCounts cannot contain negative counts")

    @classmethod
    def full(cls, deck_count: int) -> "ShoeCounts":
        if deck_count < 1:
            raise ValueError("deck_count must be at least 1")
        return cls((4 * deck_count,) * 9 + (16 * deck_count,))

    @classmethod
    def from_seen(cls, deck_count: int, seen_ranks: Iterable[Rank]) -> "ShoeCounts":
        shoe = cls.full(deck_count)
        return shoe.remove_many(seen_ranks)

    @property
    def total_cards(self) -> int:
        return sum(self.counts)

    def count(self, rank: Rank) -> int:
        index = RANKS.index(normalize_rank(rank))
        return self.counts[index]

    def probability(self, rank: Rank) -> float:
        if self.total_cards == 0:
            return 0.0
        return self.count(rank) / self.total_cards

    def remove(self, rank: Rank) -> "ShoeCounts":
        rank = normalize_rank(rank)
        index = RANKS.index(rank)
        if self.counts[index] <= 0:
            raise ValueError(f"Cannot remove {rank}; no cards of that rank remain")
        updated = list(self.counts)
        updated[index] -= 1
        return ShoeCounts(tuple(updated))

    def remove_many(self, ranks: Iterable[Rank]) -> "ShoeCounts":
        shoe = self
        for rank in normalize_ranks(ranks):
            shoe = shoe.remove(rank)
        return shoe

    def iter_available(self):
        total = self.total_cards
        if total <= 0:
            return
        for rank, count in zip(RANKS, self.counts):
            if count:
                yield rank, count, count / total

    def rank_distribution(self) -> dict[Rank, float]:
        total = self.total_cards
        if total <= 0:
            return {rank: 0.0 for rank in RANKS}
        return {rank: count / total for rank, count in zip(RANKS, self.counts)}


@dataclass(slots=True)
class ShoeState:
    deck_count: int = 6
    seen_ranks: list[Rank] = field(default_factory=list)

    def add_seen(self, ranks: Iterable[Rank]) -> None:
        self.seen_ranks.extend(normalize_ranks(ranks))
        self.remaining_counts()

    def reset(self) -> None:
        self.seen_ranks.clear()

    def remaining_counts(self) -> ShoeCounts:
        return ShoeCounts.from_seen(self.deck_count, self.seen_ranks)

    @property
    def running_count(self) -> int:
        return sum(HI_LO_VALUES[normalize_rank(rank)] for rank in self.seen_ranks)

    @property
    def true_count(self) -> float:
        remaining_decks = max(self.remaining_counts().total_cards / 52.0, 0.25)
        return self.running_count / remaining_decks

