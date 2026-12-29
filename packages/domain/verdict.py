"""The refund rule: what the listing promised against what the file holds.

Rule 6(3) of India's Consumer Protection (E-Commerce) Rules, 2020: a seller may not refuse a
refund when goods or services are "not of the characteristics or features as advertised". So an
"all sales final" policy holds for a file that matches its listing and gives way for one that
does not.

This function decides from Trusted facts only. It refunds only what it can count:
  - a promise the rules read, measured short, is a refund
  - nothing delivered at all is a refund
  - a promise only a model could read, or a file part that could not be measured, goes to
    the creator
  - every promise met keeps the sale final

Adding items to a delivery can only move a verdict toward final, never toward a refund.
"""

import math
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from enum import StrEnum

from packages.domain.money import BASIS_POINTS, proportional
from packages.domain.provenance import Trusted
from packages.inspection.inspect import Inspection
from packages.listing.claims import Claim
from packages.listing.units import Unit

RULE_VERSION = "listing-rule/1"


class ClaimStatus(StrEnum):
    MET = "met"
    SHORT = "short"
    NOT_CHECKABLE = "not_checkable"


class Outcome(StrEnum):
    FINAL = "matches_listing"
    REFUND = "refund_owed"
    REVIEW = "creator_review"
    NOTHING_LEFT = "nothing_left_to_refund"


class Reason(StrEnum):
    ALL_MET = "every_promise_met"
    SHORTFALL = "promise_not_met"
    SMALL_SHORTFALL = "small_shortfall"
    NOT_DELIVERED = "nothing_delivered"
    NO_CLAIMS = "no_countable_promise"
    NOT_CHECKABLE = "promise_not_checkable"
    MODEL_READING_ONLY = "shortfall_needs_a_person"
    OVER_LIMIT = "over_the_automatic_limit"
    OUTSIDE_WINDOW = "reported_after_the_window"
    AFTER_RELEASE = "payout_already_released"
    ALREADY_REFUNDED = "already_refunded"


class PayoutState(StrEnum):
    HELD = "held"
    RELEASED = "released"
    NONE = "none"


@dataclass(frozen=True, slots=True)
class VerdictPolicy:
    # A shortfall below this share of the promise refunds that share, not the whole price.
    small_shortfall_bps: int = 1000
    # Playing time is measured from headers and rounded, so allow a little slack.
    runtime_tolerance_bps: int = 300
    # On a sale above this price (₹10,000) any refund goes to the creator first. It is the price,
    # not the refund, so delivering more can never turn a person's review into an automatic refund.
    auto_limit: int = 1_000_000
    # Reports inside the protected hold are decided automatically.
    report_window: timedelta = timedelta(days=7)
    partial_refunds: bool = True


@dataclass(frozen=True, slots=True)
class SaleFacts:
    paid: Trusted[int]
    refunded: Trusted[int]
    paid_at: Trusted[datetime]
    reported_at: Trusted[datetime]
    payout: Trusted[PayoutState]


@dataclass(frozen=True, slots=True)
class ClaimResult:
    claim: Claim
    status: ClaimStatus
    delivered: int
    reading: str
    unmeasured: int
    shortfall_bps: int

    def to_json(self) -> dict[str, object]:
        return {
            "claim": self.claim.to_json(),
            "status": self.status.value,
            "delivered": self.delivered,
            "reading": self.reading,
            "unmeasured": self.unmeasured,
            "shortfall_bps": self.shortfall_bps,
        }


@dataclass(frozen=True, slots=True)
class Verdict:
    outcome: Outcome
    reasons: tuple[Reason, ...]
    results: tuple[ClaimResult, ...]
    refund: int
    # What the rule would refund if a gate (limit, window, released payout) had not stopped it.
    proposed_refund: int = 0
    rule: str = RULE_VERSION
    notes: tuple[str, ...] = field(default=())

    def to_json(self) -> dict[str, object]:
        return {
            "outcome": self.outcome.value,
            "reasons": [reason.value for reason in self.reasons],
            "results": [result.to_json() for result in self.results],
            "refund": self.refund,
            "proposed_refund": self.proposed_refund,
            "rule": self.rule,
        }


def check(claim: Claim, inspection: Inspection, policy: VerdictPolicy) -> ClaimResult:
    total = inspection.total(claim.unit)
    minimum = claim.minimum
    if claim.unit is Unit.RUNTIME:
        minimum = math.floor(minimum * (BASIS_POINTS - policy.runtime_tolerance_bps) / BASIS_POINTS)
    if total.amount >= minimum:
        status, shortfall = ClaimStatus.MET, 0
    elif total.unmeasured or not inspection.complete:
        status, shortfall = ClaimStatus.NOT_CHECKABLE, 0
    else:
        status = ClaimStatus.SHORT
        shortfall = -(-(minimum - total.amount) * BASIS_POINTS // minimum)
    return ClaimResult(claim, status, total.amount, total.reading, total.unmeasured, shortfall)


def decide(
    claims: Trusted[tuple[Claim, ...]],
    inspection: Trusted[Inspection],
    sale: SaleFacts,
    policy: Trusted[VerdictPolicy],
) -> Verdict:
    rules = policy.value
    found = inspection.value
    results = tuple(check(claim, found, rules) for claim in claims.value)
    remaining = sale.paid.value - sale.refunded.value
    if remaining <= 0:
        return Verdict(Outcome.NOTHING_LEFT, (Reason.ALREADY_REFUNDED,), results, 0)

    short = [r for r in results if r.status is ClaimStatus.SHORT and r.claim.can_refund]
    if found.empty:
        reason, amount = Reason.NOT_DELIVERED, remaining
    elif short:
        worst = max(r.shortfall_bps for r in short)
        if worst >= rules.small_shortfall_bps or not rules.partial_refunds:
            reason, amount = Reason.SHORTFALL, remaining
        else:
            reason, amount = Reason.SMALL_SHORTFALL, proportional(remaining, worst)
    else:
        return Verdict(*_without_refund(results), results, 0)

    gates = _gates(sale, rules, amount)
    if gates:
        return Verdict(Outcome.REVIEW, (reason, *gates), results, 0, proposed_refund=amount)
    return Verdict(Outcome.REFUND, (reason,), results, amount, proposed_refund=amount)


def _without_refund(results: tuple[ClaimResult, ...]) -> tuple[Outcome, tuple[Reason, ...]]:
    if not results:
        return Outcome.REVIEW, (Reason.NO_CLAIMS,)
    reasons: list[Reason] = []
    if any(r.status is ClaimStatus.SHORT for r in results):
        reasons.append(Reason.MODEL_READING_ONLY)
    if any(r.status is ClaimStatus.NOT_CHECKABLE for r in results):
        reasons.append(Reason.NOT_CHECKABLE)
    if reasons:
        return Outcome.REVIEW, tuple(reasons)
    return Outcome.FINAL, (Reason.ALL_MET,)


def _gates(sale: SaleFacts, rules: VerdictPolicy, amount: int) -> tuple[Reason, ...]:
    """Reasons a refund the rule found must still be confirmed by a person."""
    gates: list[Reason] = []
    if sale.reported_at.value - sale.paid_at.value > rules.report_window:
        gates.append(Reason.OUTSIDE_WINDOW)
    if sale.payout.value is PayoutState.RELEASED:
        gates.append(Reason.AFTER_RELEASE)
    if amount > 0 and sale.paid.value > rules.auto_limit:
        gates.append(Reason.OVER_LIMIT)
    return tuple(gates)
