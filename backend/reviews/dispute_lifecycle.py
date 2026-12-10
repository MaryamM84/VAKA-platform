"""Independent dispute policy.

Task, escrow and dispute state remain separate. The case lifecycle uses the
OPEN, UNDER_REVIEW, DECIDED and CLOSED stages; the dispute API exposes these
values while task and escrow continue to use their own state machines.
"""
from dataclasses import dataclass
from enum import Enum


class DisputeStatus(str, Enum):
    OPEN = "OPEN"
    UNDER_REVIEW = "UNDER_REVIEW"
    DECIDED = "DECIDED"
    CLOSED = "CLOSED"


DISPUTE_ALLOWED = {
    DisputeStatus.OPEN: frozenset((DisputeStatus.UNDER_REVIEW,)),
    DisputeStatus.UNDER_REVIEW: frozenset((DisputeStatus.DECIDED,)),
    DisputeStatus.DECIDED: frozenset((DisputeStatus.CLOSED,)),
    DisputeStatus.CLOSED: frozenset(),
}


class InvalidDisputeTransition(ValueError):
    pass


@dataclass(frozen=True)
class DisputeSnapshot:
    state: DisputeStatus

    def transition(self, target: DisputeStatus) -> "DisputeSnapshot":
        if target not in DISPUTE_ALLOWED[self.state]:
            raise InvalidDisputeTransition(f"{self.state.value} -> {target.value}")
        return DisputeSnapshot(target)
