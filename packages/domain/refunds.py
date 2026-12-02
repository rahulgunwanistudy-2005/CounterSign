"""Refund policy. Agents can ask. Only this function can say yes."""

from dataclasses import dataclass
from datetime import datetime, timedelta
from enum import StrEnum

from packages.domain.provenance import Trusted, Untrusted


class Intent(StrEnum):
    REFUND = "refund_request"
    PRODUCT_QUESTION = "product_question"
    DELIVERY_PROBLEM = "delivery_problem"
    OTHER = "other"


class Outcome(StrEnum):
    GRANTED = "granted"
    DECLINED = "declined"
    CREATOR_REVIEW = "creator_review"
    NOT_A_REFUND = "not_a_refund"


class RefundReason(StrEnum):
    NOT_REQUESTED = "no_refund_requested"
    NOTHING_LEFT = "nothing_left_to_refund"
    DISPUTE_OPEN = "dispute_already_open"
    OUTSIDE_WINDOW = "outside_refund_window"
    NEVER_OPENED = "file_never_opened"
    ALREADY_OPENED = "file_was_opened"
    OVER_AUTO_LIMIT = "over_automatic_limit"
    FRAUD_WARNING = "early_fraud_warning"
    READER_UNAVAILABLE = "request_reader_unavailable"


@dataclass(frozen=True, slots=True)
class RefundPolicy:
    window: timedelta = timedelta(days=14)
    auto_limit: int = 10_000
    refund_on_early_fraud_warning: bool = True


@dataclass(frozen=True, slots=True)
class RefundFacts:
    """Everything the money decision may read. Every field is Trusted."""

    order_id: Trusted[str]
    paid_at: Trusted[datetime]
    paid: Trusted[int]
    refunded: Trusted[int]
    access_count: Trusted[int]
    dispute_open: Trusted[bool]
    policy: Trusted[RefundPolicy]


@dataclass(frozen=True, slots=True)
class AgentClaim:
    """What the quarantined model extracted. Useful for routing and for the audit trail."""

    intent: Untrusted[Intent]
    order_ref: Untrusted[str | None]
    claimed_issue: Untrusted[str | None]
    requested_amount: Untrusted[int | None]


@dataclass(frozen=True, slots=True)
class RefundDecision:
    outcome: Outcome
    amount: int
    reasons: tuple[RefundReason, ...]


def decide_refund(intent: Untrusted[Intent], facts: RefundFacts, now: datetime) -> RefundDecision:
    """The claim contributes one bit (is this a refund request?) and no numbers.

    The refund amount is always paid minus refunded for the order named by the order token,
    so text asking for more, or for someone else's order, cannot change it.
    """
    if intent.value is not Intent.REFUND:
        return RefundDecision(Outcome.NOT_A_REFUND, 0, (RefundReason.NOT_REQUESTED,))

    remaining = facts.paid.value - facts.refunded.value
    policy = facts.policy.value
    if remaining <= 0:
        return _decline(RefundReason.NOTHING_LEFT)
    if facts.dispute_open.value:
        return _decline(RefundReason.DISPUTE_OPEN)
    if now - facts.paid_at.value > policy.window:
        return _decline(RefundReason.OUTSIDE_WINDOW)
    if facts.access_count.value > 0:
        return RefundDecision(Outcome.CREATOR_REVIEW, 0, (RefundReason.ALREADY_OPENED,))
    if remaining > policy.auto_limit:
        return RefundDecision(Outcome.CREATOR_REVIEW, 0, (RefundReason.OVER_AUTO_LIMIT,))
    return RefundDecision(Outcome.GRANTED, remaining, (RefundReason.NEVER_OPENED,))


def decide_fraud_warning_refund(facts: RefundFacts) -> RefundDecision:
    """Refunding an early fraud warning usually prevents the dispute. Creators choose."""
    remaining = facts.paid.value - facts.refunded.value
    if remaining <= 0:
        return _decline(RefundReason.NOTHING_LEFT)
    if facts.dispute_open.value:
        return _decline(RefundReason.DISPUTE_OPEN)
    if not facts.policy.value.refund_on_early_fraud_warning:
        return RefundDecision(Outcome.CREATOR_REVIEW, 0, (RefundReason.FRAUD_WARNING,))
    return RefundDecision(Outcome.GRANTED, remaining, (RefundReason.FRAUD_WARNING,))


def _decline(reason: RefundReason) -> RefundDecision:
    return RefundDecision(Outcome.DECLINED, 0, (reason,))
