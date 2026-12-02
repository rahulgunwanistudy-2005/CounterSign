"""Proof-tiered payout policy. A pure function from evidence to a release time."""

from dataclasses import dataclass
from datetime import datetime, timedelta
from enum import IntEnum, StrEnum

from packages.domain.consent import ConsentLevel


class Tier(IntEnum):
    """Lower is faster."""

    T0 = 0
    T1 = 1
    T2 = 2
    HOLD = 3


class RiskLevel(StrEnum):
    NORMAL = "normal"
    ELEVATED = "elevated"
    HIGHEST = "highest"
    NOT_ASSESSED = "not_assessed"
    UNKNOWN = "unknown"


class Reason(StrEnum):
    STRONG_CONSENT = "strong_consent"
    MEDIUM_CONSENT = "medium_consent"
    NO_CONSENT = "no_consent"
    DELIVERED = "delivered"
    NOT_DELIVERED = "not_delivered"
    ACCESSED = "file_accessed"
    NOT_ACCESSED = "file_not_accessed"
    RISK_NOT_NORMAL = "risk_not_normal"
    ELEVATED_RISK = "elevated_risk"
    EARLY_FRAUD_WARNING = "early_fraud_warning"
    OPEN_DISPUTE = "open_dispute"
    DISPUTE_LOST = "dispute_lost"
    PRIOR_DISPUTES = "buyer_has_prior_disputes"
    LARGE_AMOUNT = "amount_over_fast_limit"
    NEW_CREATOR = "creator_has_few_sales"
    REFUNDED = "refunded"


@dataclass(frozen=True, slots=True)
class ReleasePolicy:
    """Times per tier. T2 equals the flat seven-day hold used as the baseline."""

    hold: tuple[timedelta, timedelta, timedelta] = (
        timedelta(hours=24),
        timedelta(days=3),
        timedelta(days=7),
    )
    fast_amount_limit: int = 50_000
    trusted_after_sales: int = 3

    def duration(self, tier: Tier) -> timedelta:
        return self.hold[tier]


@dataclass(frozen=True, slots=True)
class Evidence:
    paid_at: datetime
    consent: ConsentLevel
    delivered_at: datetime | None
    access_count: int
    risk_level: RiskLevel
    early_fraud_warning: bool
    dispute_open: bool
    dispute_lost: bool
    fully_refunded: bool
    buyer_prior_disputes: int
    amount: int
    creator_completed_sales: int


@dataclass(frozen=True, slots=True)
class Decision:
    tier: Tier
    release_at: datetime | None
    reasons: tuple[Reason, ...]


DEFAULT_POLICY = ReleasePolicy()


def decide_release(evidence: Evidence, policy: ReleasePolicy = DEFAULT_POLICY) -> Decision:
    """Choose a tier and a release time.

    Blocking signals always win. Otherwise the tier is the slowest one any single signal
    asks for, which makes the result monotonic: more evidence can never slow a payout.
    """
    if blockers := _blockers(evidence):
        return Decision(Tier.HOLD, None, tuple(blockers))

    floors = [_consent_floor(evidence), _access_floor(evidence), *_caution_floors(evidence, policy)]
    tier = max(floor for floor, _ in floors)
    reasons = (Reason.DELIVERED, *(reason for _, reason in floors))
    delivered_at = evidence.delivered_at
    assert delivered_at is not None  # guaranteed by _blockers
    start = max(evidence.paid_at, delivered_at)
    return Decision(tier, start + policy.duration(tier), reasons)


def _blockers(evidence: Evidence) -> list[Reason]:
    checks = (
        (evidence.delivered_at is None, Reason.NOT_DELIVERED),
        (evidence.early_fraud_warning, Reason.EARLY_FRAUD_WARNING),
        (evidence.dispute_open, Reason.OPEN_DISPUTE),
        (evidence.dispute_lost, Reason.DISPUTE_LOST),
        (evidence.fully_refunded, Reason.REFUNDED),
        (
            evidence.risk_level in {RiskLevel.ELEVATED, RiskLevel.HIGHEST},
            Reason.ELEVATED_RISK,
        ),
    )
    return [reason for blocked, reason in checks if blocked]


def _consent_floor(evidence: Evidence) -> tuple[Tier, Reason]:
    match evidence.consent:
        case ConsentLevel.STRONG:
            return Tier.T0, Reason.STRONG_CONSENT
        case ConsentLevel.MEDIUM:
            return Tier.T1, Reason.MEDIUM_CONSENT
        case _:
            return Tier.T2, Reason.NO_CONSENT


def _access_floor(evidence: Evidence) -> tuple[Tier, Reason]:
    if evidence.access_count > 0:
        return Tier.T0, Reason.ACCESSED
    return Tier.T1, Reason.NOT_ACCESSED


def _caution_floors(evidence: Evidence, policy: ReleasePolicy) -> list[tuple[Tier, Reason]]:
    floors: list[tuple[Tier, Reason]] = []
    if evidence.risk_level is not RiskLevel.NORMAL:
        floors.append((Tier.T1, Reason.RISK_NOT_NORMAL))
    if evidence.buyer_prior_disputes > 0:
        floors.append((Tier.T2, Reason.PRIOR_DISPUTES))
    if evidence.amount > policy.fast_amount_limit:
        floors.append((Tier.T1, Reason.LARGE_AMOUNT))
    if evidence.creator_completed_sales < policy.trusted_after_sales:
        floors.append((Tier.T1, Reason.NEW_CREATOR))
    return floors
