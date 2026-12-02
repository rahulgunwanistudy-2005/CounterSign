"""The payout policy must never be more lenient than its evidence."""

from dataclasses import replace
from datetime import UTC, datetime, timedelta

import pytest
from hypothesis import given
from hypothesis import strategies as st

from packages.domain.consent import ConsentLevel
from packages.domain.release import (
    DEFAULT_POLICY,
    Evidence,
    Reason,
    RiskLevel,
    Tier,
    decide_release,
)

pytestmark = pytest.mark.property

PAID = datetime(2026, 12, 2, tzinfo=UTC)
evidence = st.builds(
    Evidence,
    paid_at=st.just(PAID),
    consent=st.sampled_from(ConsentLevel),
    delivered_at=st.none() | st.integers(0, 10_000).map(lambda s: PAID + timedelta(seconds=s)),
    access_count=st.integers(0, 5),
    risk_level=st.sampled_from(RiskLevel),
    early_fraud_warning=st.booleans(),
    dispute_open=st.booleans(),
    dispute_lost=st.booleans(),
    fully_refunded=st.booleans(),
    buyer_prior_disputes=st.integers(0, 3),
    amount=st.integers(1, 200_000),
    creator_completed_sales=st.integers(0, 10),
)


@given(evidence)
def test_same_evidence_gives_the_same_decision(e: Evidence) -> None:
    assert decide_release(e) == decide_release(e)


@given(evidence)
def test_nothing_is_released_before_delivery(e: Evidence) -> None:
    decision = decide_release(replace(e, delivered_at=None))
    assert decision.tier is Tier.HOLD
    assert decision.release_at is None
    assert Reason.NOT_DELIVERED in decision.reasons


@given(evidence)
def test_fraud_warning_or_open_dispute_always_holds(e: Evidence) -> None:
    for blocked in (
        replace(e, early_fraud_warning=True),
        replace(e, dispute_open=True),
        replace(e, dispute_lost=True),
        replace(e, fully_refunded=True),
        replace(e, risk_level=RiskLevel.HIGHEST),
    ):
        assert decide_release(blocked).tier is Tier.HOLD
        assert decide_release(blocked).release_at is None


@given(evidence)
def test_release_is_after_payment_delivery_and_the_tier_hold(e: Evidence) -> None:
    decision = decide_release(e)
    if decision.release_at is None:
        assert decision.tier is Tier.HOLD
        return
    assert e.delivered_at is not None
    start = max(e.paid_at, e.delivered_at)
    assert decision.release_at == start + DEFAULT_POLICY.duration(decision.tier)
    assert decision.release_at <= start + DEFAULT_POLICY.duration(Tier.T2)


@given(evidence, evidence)
def test_stronger_evidence_never_slows_a_payout(a: Evidence, b: Evidence) -> None:
    stronger = replace(
        a,
        consent=max(a.consent, b.consent),
        delivered_at=a.delivered_at or b.delivered_at,
        access_count=max(a.access_count, b.access_count),
        early_fraud_warning=a.early_fraud_warning and b.early_fraud_warning,
        dispute_open=a.dispute_open and b.dispute_open,
        dispute_lost=a.dispute_lost and b.dispute_lost,
        fully_refunded=a.fully_refunded and b.fully_refunded,
        buyer_prior_disputes=min(a.buyer_prior_disputes, b.buyer_prior_disputes),
        amount=min(a.amount, b.amount),
        creator_completed_sales=max(a.creator_completed_sales, b.creator_completed_sales),
    )
    assert decide_release(stronger).tier <= decide_release(a).tier


@given(evidence)
def test_tier_is_never_more_lenient_than_consent_allows(e: Evidence) -> None:
    tier = decide_release(e).tier
    if e.consent is ConsentLevel.NONE:
        assert tier >= Tier.T2
    elif e.consent is ConsentLevel.MEDIUM:
        assert tier >= Tier.T1
