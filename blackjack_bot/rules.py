from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass(frozen=True, slots=True)
class TableRules:
    deck_count: int = 6
    dealer_hits_soft_17: bool = True
    blackjack_payout: float = 1.5
    allow_surrender: bool = False
    allow_double: bool = True
    double_after_split: bool = True
    double_allowed_totals: tuple[int, ...] | None = None
    max_split_hands: int = 4
    resplit_aces: bool = True
    hit_split_aces: bool = False
    dealer_peek: bool = True
    name: str = "Configurable blackjack"
    metadata: dict[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        if self.deck_count < 1:
            raise ValueError("deck_count must be at least 1")
        if self.blackjack_payout <= 0:
            raise ValueError("blackjack_payout must be positive")
        if self.max_split_hands < 1:
            raise ValueError("max_split_hands must be at least 1")
        if self.double_allowed_totals is not None:
            object.__setattr__(
                self,
                "double_allowed_totals",
                tuple(sorted(int(total) for total in self.double_allowed_totals)),
            )

    @classmethod
    def from_mapping(cls, mapping: dict[str, Any] | None) -> "TableRules":
        if not mapping:
            return cls()
        allowed = {field.name for field in cls.__dataclass_fields__.values()}
        values = {key: value for key, value in mapping.items() if key in allowed}
        if values.get("metadata") is None:
            values["metadata"] = {}
        totals = values.get("double_allowed_totals")
        if isinstance(totals, list):
            values["double_allowed_totals"] = tuple(int(total) for total in totals)
        return cls(**values)

    def can_double_total(self, total: int) -> bool:
        return self.double_allowed_totals is None or total in self.double_allowed_totals
