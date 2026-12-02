"""The payout rule: what it promises for every kind of evidence, and what that does to waiting."""

from collections import Counter
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from itertools import product
from statistics import fmean

from evals.report import save
from packages.domain.consent import ConsentLevel
from packages.domain.release import DEFAULT_POLICY, Evidence, RiskLevel, Tier, decide_release

PAID = datetime(2026, 12, 2, tzinfo=UTC)
FLAT_DAYS = 7

# Invented for the comparison, and stated so readers can judge it. Shares add up to 100.
MIX = {
    "signed and opened": (30, ConsentLevel.STRONG, 1, False),
    "signed, not opened": (10, ConsentLevel.STRONG, 0, False),
    "email confirmed and opened": (25, ConsentLevel.MEDIUM, 1, False),
    "no consent": (30, ConsentLevel.NONE, 1, False),
    "disputed": (5, ConsentLevel.NONE, 1, True),
}


def every_kind_of_evidence() -> list[Evidence]:
    """All combinations of every value that can change the decision."""
    return [
        Evidence(
            paid_at=PAID,
            consent=consent,
            delivered_at=PAID if delivered else None,
            access_count=accesses,
            risk_level=risk,
            early_fraud_warning=warning,
            dispute_open=dispute,
            dispute_lost=lost,
            fully_refunded=refunded,
            buyer_prior_disputes=prior,
            amount=amount,
            creator_completed_sales=sales,
        )
        for consent, delivered, accesses, risk in product(
            ConsentLevel, (True, False), (0, 1), RiskLevel
        )
        for warning, dispute, lost, refunded in product((True, False), repeat=4)
        for prior, amount, sales in product(
            (0, 1),
            (1, DEFAULT_POLICY.fast_amount_limit, DEFAULT_POLICY.fast_amount_limit + 1),
            (0, DEFAULT_POLICY.trusted_after_sales),
        )
    ]


async def run() -> None:
    cases = every_kind_of_evidence()
    broken: Counter[str] = Counter()
    tiers: Counter[str] = Counter()
    for case in cases:
        decision = decide_release(case)
        tiers[decision.tier.name] += 1
        blocked = (
            case.delivered_at is None
            or case.early_fraud_warning
            or case.dispute_open
            or case.dispute_lost
            or case.fully_refunded
        )
        broken["released_while_blocked"] += blocked and decision.tier is not Tier.HOLD
        broken["fast_without_signed_consent"] += (
            decision.tier is Tier.T0 and case.consent is not ConsentLevel.STRONG
        )
        broken["slower_than_flat"] += (
            decision.release_at is not None
            and decision.release_at > PAID + timedelta(days=FLAT_DAYS)
        )
        for stronger in ConsentLevel:
            if stronger > case.consent:
                better = decide_release(replace(case, consent=stronger))
                broken["more_proof_made_it_slower"] += better.tier > decision.tier

    normal = replace(
        cases[0],
        delivered_at=PAID,
        risk_level=RiskLevel.NORMAL,
        early_fraud_warning=False,
        dispute_open=False,
        dispute_lost=False,
        fully_refunded=False,
        buyer_prior_disputes=0,
        amount=1900,
        creator_completed_sales=10,
    )
    waits: list[float] = []
    held = 0
    for share, consent, accesses, disputed in MIX.values():
        decision = decide_release(
            replace(normal, consent=consent, access_count=accesses, dispute_open=disputed)
        )
        if decision.release_at is None:
            held += share
        else:
            waits += [(decision.release_at - PAID) / timedelta(days=1)] * share
    save(
        "release",
        "Pure function, no database. Every combination of inputs that can change the decision.",
        {
            "combinations_checked": len(cases),
            "broken_promises": {name: int(count) for name, count in broken.items()},
            "combinations_by_tier": dict(tiers),
            "example_mix_is_invented": {name: share for name, (share, *_) in MIX.items()},
            "example_sales": 100,
            "example_held": held,
            "example_average_wait_days": round(fmean(waits), 2),
            "flat_wait_days": FLAT_DAYS,
            "example_paid_within_24_hours": sum(wait <= 1 for wait in waits),
        },
    )
