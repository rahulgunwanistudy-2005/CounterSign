"""Checkout session state machine and the cart that every proof binds to."""

from collections.abc import Sequence
from dataclasses import dataclass
from enum import StrEnum
from typing import Any


class SessionStatus(StrEnum):
    NOT_READY = "not_ready_for_payment"
    READY = "ready_for_payment"
    IN_PROGRESS = "complete_in_progress"
    COMPLETED = "completed"
    CANCELED = "canceled"
    EXPIRED = "expired"


_TRANSITIONS: dict[SessionStatus, frozenset[SessionStatus]] = {
    SessionStatus.NOT_READY: frozenset(
        {SessionStatus.READY, SessionStatus.CANCELED, SessionStatus.EXPIRED}
    ),
    SessionStatus.READY: frozenset(
        {
            SessionStatus.NOT_READY,
            SessionStatus.IN_PROGRESS,
            SessionStatus.CANCELED,
            SessionStatus.EXPIRED,
        }
    ),
    # A declined card sends the session back to ready so the buyer can try another one.
    SessionStatus.IN_PROGRESS: frozenset({SessionStatus.COMPLETED, SessionStatus.READY}),
    SessionStatus.COMPLETED: frozenset(),
    SessionStatus.CANCELED: frozenset(),
    SessionStatus.EXPIRED: frozenset(),
}


class InvalidTransition(Exception):
    def __init__(self, current: SessionStatus, target: SessionStatus) -> None:
        super().__init__(f"cannot move a checkout from {current} to {target}")
        self.current = current
        self.target = target


def transition(current: SessionStatus, target: SessionStatus) -> SessionStatus:
    if current == target:
        return target
    if target not in _TRANSITIONS[current]:
        raise InvalidTransition(current, target)
    return target


def is_open(status: SessionStatus) -> bool:
    return status in {SessionStatus.NOT_READY, SessionStatus.READY}


@dataclass(frozen=True, slots=True)
class CartLine:
    product_id: str
    title: str
    unit_amount: int
    quantity: int

    @property
    def total(self) -> int:
        return self.unit_amount * self.quantity


@dataclass(frozen=True, slots=True)
class Cart:
    session_id: str
    creator_id: str
    currency: str
    lines: tuple[CartLine, ...]

    @property
    def total(self) -> int:
        return sum(line.total for line in self.lines)

    def to_payload(self) -> dict[str, Any]:
        """The exact object that gets hashed, signed and shown in the receipt."""
        return {
            "v": 1,
            "session": self.session_id,
            "creator": self.creator_id,
            "currency": self.currency,
            "lines": [
                {
                    "product": line.product_id,
                    "title": line.title,
                    "unit_amount": line.unit_amount,
                    "quantity": line.quantity,
                }
                for line in self.lines
            ],
            "total": self.total,
        }


def merge_lines(product_ids: Sequence[str]) -> list[tuple[str, int]]:
    """ACP items carry no quantity, so a repeated id means more than one copy."""
    counts: dict[str, int] = {}
    for product_id in product_ids:
        counts[product_id] = counts.get(product_id, 0) + 1
    return list(counts.items())
