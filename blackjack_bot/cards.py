from __future__ import annotations

from dataclasses import dataclass
from typing import Iterable, Sequence

Rank = str

RANKS: tuple[Rank, ...] = ("A", "2", "3", "4", "5", "6", "7", "8", "9", "10")
RANK_INDEX: dict[Rank, int] = {rank: index for index, rank in enumerate(RANKS)}
TEN_ALIASES = {"10", "T", "J", "Q", "K"}
HI_LO_VALUES: dict[Rank, int] = {
    "A": -1,
    "2": 1,
    "3": 1,
    "4": 1,
    "5": 1,
    "6": 1,
    "7": 0,
    "8": 0,
    "9": 0,
    "10": -1,
}


@dataclass(frozen=True, slots=True)
class Card:
    rank: Rank
    suit: str | None = None

    def __post_init__(self) -> None:
        object.__setattr__(self, "rank", normalize_rank(self.rank))

    @classmethod
    def parse(cls, token: str) -> "Card":
        token = token.strip().upper()
        if not token:
            raise ValueError("Card token cannot be empty")
        if token[:-1] in TEN_ALIASES and token[-1:] in {"S", "H", "D", "C"}:
            return cls("10", token[-1])
        if token[0] in {"A", "J", "Q", "K", "T"} and len(token) > 1:
            suit = token[1] if token[1] in {"S", "H", "D", "C"} else None
            return cls(token[0], suit)
        if token.startswith("10"):
            suit = token[2] if len(token) > 2 and token[2] in {"S", "H", "D", "C"} else None
            return cls("10", suit)
        suit = token[1] if len(token) > 1 and token[1] in {"S", "H", "D", "C"} else None
        return cls(token[0], suit)


def normalize_rank(rank: str | int) -> Rank:
    value = str(rank).strip().upper()
    if value in TEN_ALIASES:
        return "10"
    if value in RANK_INDEX:
        return value
    raise ValueError(f"Unsupported card rank: {rank!r}")


def normalize_ranks(ranks: Iterable[str | int | Card]) -> tuple[Rank, ...]:
    normalized: list[Rank] = []
    for rank in ranks:
        if isinstance(rank, Card):
            normalized.append(rank.rank)
        else:
            normalized.append(normalize_rank(rank))
    return tuple(normalized)


def rank_value(rank: Rank) -> int:
    rank = normalize_rank(rank)
    if rank == "A":
        return 11
    return int(rank)


def hand_value(cards: Sequence[Rank | Card]) -> tuple[int, bool]:
    ranks = normalize_ranks(cards)
    total = sum(rank_value(rank) for rank in ranks)
    aces = ranks.count("A")
    while total > 21 and aces:
        total -= 10
        aces -= 1
    soft = total <= 21 and aces > 0
    return total, soft


def is_bust(cards: Sequence[Rank | Card]) -> bool:
    total, _ = hand_value(cards)
    return total > 21


def is_blackjack(cards: Sequence[Rank | Card]) -> bool:
    ranks = normalize_ranks(cards)
    if len(ranks) != 2:
        return False
    total, _ = hand_value(ranks)
    return total == 21


def can_split_ranks(cards: Sequence[Rank | Card]) -> bool:
    ranks = normalize_ranks(cards)
    return len(ranks) == 2 and ranks[0] == ranks[1]


def parse_rank_csv(value: str) -> tuple[Rank, ...]:
    if not value.strip():
        return ()
    return tuple(normalize_rank(part.strip()) for part in value.split(",") if part.strip())
