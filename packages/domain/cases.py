"""A buyer's report, from the button press to a closed case.

    checking ──refund──▶ refunding ──paid──▶ refunded
       │  └────fix─────▶ fixing ──fixed──▶ fixed
       │                   └──expired or still short──▶ refunding
       ├──final────────▶ final
       └──review───────▶ review ──creator refunds──▶ refunding
                                └──creator keeps final──▶ kept_final

A transition that is not in the table raises, so a late or repeated event cannot move a closed
case.
"""

from enum import StrEnum


class Remedy(StrEnum):
    REFUND = "refund"
    FIX = "fix"


class Status(StrEnum):
    CHECKING = "checking"
    REFUNDING = "refunding"
    FIXING = "fixing"
    REVIEW = "review"
    REFUNDED = "refunded"
    FIXED = "fixed"
    FINAL = "final"
    KEPT_FINAL = "kept_final"


class Event(StrEnum):
    VERDICT_REFUND = "verdict_refund"
    VERDICT_FIX = "verdict_fix"
    VERDICT_FINAL = "verdict_final"
    VERDICT_REVIEW = "verdict_review"
    REFUND_PAID = "refund_paid"
    FIX_PASSED = "fix_passed"
    FIX_FAILED = "fix_failed"
    FIX_EXPIRED = "fix_expired"
    CREATOR_REFUNDS = "creator_refunds"
    CREATOR_KEEPS = "creator_keeps"


TRANSITIONS: dict[tuple[Status, Event], Status] = {
    (Status.CHECKING, Event.VERDICT_REFUND): Status.REFUNDING,
    (Status.CHECKING, Event.VERDICT_FIX): Status.FIXING,
    (Status.CHECKING, Event.VERDICT_FINAL): Status.FINAL,
    (Status.CHECKING, Event.VERDICT_REVIEW): Status.REVIEW,
    (Status.FIXING, Event.FIX_PASSED): Status.FIXED,
    (Status.FIXING, Event.FIX_FAILED): Status.REFUNDING,
    (Status.FIXING, Event.FIX_EXPIRED): Status.REFUNDING,
    (Status.REVIEW, Event.CREATOR_REFUNDS): Status.REFUNDING,
    (Status.REVIEW, Event.CREATOR_KEEPS): Status.KEPT_FINAL,
    (Status.REFUNDING, Event.REFUND_PAID): Status.REFUNDED,
}

OPEN = frozenset({Status.CHECKING, Status.REFUNDING, Status.FIXING, Status.REVIEW})
CLOSED = frozenset(Status) - OPEN


class InvalidTransition(Exception):
    def __init__(self, status: Status, event: Event) -> None:
        super().__init__(f"a case that is {status.value} cannot take {event.value}")
        self.status = status
        self.event = event


def advance(status: Status, event: Event) -> Status:
    try:
        return TRANSITIONS[(status, event)]
    except KeyError:
        raise InvalidTransition(status, event) from None
