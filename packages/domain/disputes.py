"""Dispute reasons and the two state machines: ours (pipeline) and Stripe's (status)."""

from enum import StrEnum


class DisputeReason(StrEnum):
    FRAUDULENT = "fraudulent"
    PRODUCT_NOT_RECEIVED = "product_not_received"
    PRODUCT_UNACCEPTABLE = "product_unacceptable"
    DUPLICATE = "duplicate"
    SUBSCRIPTION_CANCELED = "subscription_canceled"
    CREDIT_NOT_PROCESSED = "credit_not_processed"
    GENERAL = "general"

    @classmethod
    def from_stripe(cls, reason: str) -> "DisputeReason":
        """Stripe has reasons that never apply to card sales of digital goods."""
        try:
            return cls(reason)
        except ValueError:
            return cls.GENERAL


class Stage(StrEnum):
    """Pipeline stages, in order. Each one is a durable resume point."""

    RECEIVED = "received"
    PLANNED = "planned"
    COMPILED = "compiled"
    DRAFTED = "drafted"
    VERIFIED = "verified"
    RENDERED = "rendered"
    UPLOADED = "uploaded"
    SUBMITTED = "submitted"

    @property
    def rank(self) -> int:
        return list(Stage).index(self)


CLOSED_STATUSES = frozenset({"won", "lost", "warning_closed", "prevented"})

_STATUS_RANK = {
    "warning_needs_response": 0,
    "needs_response": 0,
    "warning_under_review": 1,
    "under_review": 1,
    "warning_closed": 2,
    "prevented": 2,
    "won": 2,
    "lost": 2,
}


def merge_status(current: str | None, incoming: str) -> str:
    """Webhooks arrive out of order, so a dispute's status only ever moves forward."""
    if current is None or _STATUS_RANK.get(incoming, 0) >= _STATUS_RANK.get(current, 0):
        return incoming
    return current


def is_open(status: str) -> bool:
    return status not in CLOSED_STATUSES
