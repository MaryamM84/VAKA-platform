"""Strategy Pattern for referee escrow allocations.

Each strategy receives the server-calculated amount still held in escrow and
returns an exact two-way allocation. Purchase reimbursements already paid from
the escrow are excluded before the strategy is invoked.
"""
from abc import ABC, abstractmethod
from dataclasses import dataclass


class SettlementStrategyError(ValueError):
    """Raised when a requested allocation is invalid for the held amount."""


@dataclass(frozen=True)
class SettlementAllocation:
    held_amount: int
    released_amount: int
    refunded_amount: int

    def __post_init__(self):
        if self.held_amount <= 0:
            raise SettlementStrategyError("There must be a positive held escrow amount.")
        if self.released_amount < 0 or self.refunded_amount < 0:
            raise SettlementStrategyError("Settlement amounts cannot be negative.")
        if self.released_amount + self.refunded_amount != self.held_amount:
            raise SettlementStrategyError(
                "Released amount plus refunded amount must equal the held escrow amount."
            )


class SettlementStrategy(ABC):
    code: str

    @abstractmethod
    def calculate(
        self, *, held_amount: int, release_amount: int | None = None,
        refund_amount: int | None = None,
    ) -> SettlementAllocation:
        raise NotImplementedError


class FullReleaseStrategy(SettlementStrategy):
    code = "FULL_RELEASE"

    def calculate(self, *, held_amount, release_amount=None, refund_amount=None):
        if release_amount is not None or refund_amount is not None:
            raise SettlementStrategyError("Full release does not accept client-supplied amounts.")
        return SettlementAllocation(
            held_amount=held_amount,
            released_amount=held_amount,
            refunded_amount=0,
        )


class FullRefundStrategy(SettlementStrategy):
    code = "FULL_REFUND"

    def calculate(self, *, held_amount, release_amount=None, refund_amount=None):
        if release_amount is not None or refund_amount is not None:
            raise SettlementStrategyError("Full refund does not accept client-supplied amounts.")
        return SettlementAllocation(
            held_amount=held_amount,
            released_amount=0,
            refunded_amount=held_amount,
        )


class PartialSettlementStrategy(SettlementStrategy):
    code = "PARTIAL_SETTLEMENT"

    def calculate(self, *, held_amount, release_amount=None, refund_amount=None):
        if release_amount is None or refund_amount is None:
            raise SettlementStrategyError(
                "Partial settlement requires both release_amount and refund_amount."
            )
        if (
            isinstance(release_amount, bool) or isinstance(refund_amount, bool)
            or not isinstance(release_amount, int) or not isinstance(refund_amount, int)
            or release_amount <= 0 or refund_amount <= 0
        ):
            raise SettlementStrategyError(
                "Partial settlement amounts must both be positive integers."
            )
        return SettlementAllocation(
            held_amount=held_amount,
            released_amount=release_amount,
            refunded_amount=refund_amount,
        )


STRATEGIES = {
    FullReleaseStrategy.code: FullReleaseStrategy,
    FullRefundStrategy.code: FullRefundStrategy,
    PartialSettlementStrategy.code: PartialSettlementStrategy,
}


def get_settlement_strategy(code: str) -> SettlementStrategy:
    strategy_class = STRATEGIES.get(code)
    if strategy_class is None:
        raise SettlementStrategyError("Unsupported settlement strategy.")
    return strategy_class()
