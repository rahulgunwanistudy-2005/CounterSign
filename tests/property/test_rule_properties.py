"""Promises the refund rule and the money maths keep for every input."""

from datetime import UTC, datetime, timedelta

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from infra import specimens as s
from packages.domain.money import creator_share, fund_refund
from packages.domain.provenance import Trusted, TrustedSource
from packages.domain.verdict import Outcome, PayoutState, SaleFacts, VerdictPolicy, decide
from packages.inspection.inspect import inspect
from packages.listing.claims import read_listing

pytestmark = pytest.mark.property
PAID_AT = datetime(2026, 12, 26, tzinfo=UTC)
RANK = {Outcome.REFUND: 0, Outcome.REVIEW: 1, Outcome.FINAL: 2, Outcome.NOTHING_LEFT: 3}


def run(promised: int, delivered: int, extra_unreadable: bool, paid: int, refunded: int) -> Outcome:
    files = {f"t{i}.psd": s.psd(f"t{i}", 64) for i in range(delivered)}
    if extra_unreadable:
        files["more.rar"] = b"Rar!\x1a\x07\x00"
    result = decide(
        Trusted(tuple(read_listing({"title": f"{promised} PSD templates"})), TrustedSource.LISTING),
        Trusted(inspect("pack.zip", s.zip_of(files)), TrustedSource.INSPECTION),
        SaleFacts(
            Trusted(paid, TrustedSource.RAZORPAY),
            Trusted(refunded, TrustedSource.RAZORPAY),
            Trusted(PAID_AT, TrustedSource.RAZORPAY),
            Trusted(PAID_AT + timedelta(days=1), TrustedSource.LEDGER),
            Trusted(PayoutState.HELD, TrustedSource.RAZORPAY),
        ),
        Trusted(VerdictPolicy(), TrustedSource.PLATFORM_POLICY),
    )
    assert 0 <= result.refund <= paid - refunded
    assert (result.refund > 0) == (result.outcome is Outcome.REFUND)
    return result.outcome


@settings(max_examples=60, deadline=None)
@given(
    promised=st.integers(1, 30),
    delivered=st.integers(0, 30),
    unreadable=st.booleans(),
    paid=st.integers(100, 2_000_000),
)
def test_delivering_more_never_makes_a_refund_more_likely(
    promised: int, delivered: int, unreadable: bool, paid: int
) -> None:
    before = run(promised, delivered, unreadable, paid, 0)
    after = run(promised, delivered + 1, unreadable, paid, 0)
    assert RANK[after] >= RANK[before]


@settings(max_examples=40, deadline=None)
@given(promised=st.integers(1, 30), delivered=st.integers(0, 30), paid=st.integers(100, 2_000_000))
def test_an_honest_delivery_is_never_refunded(promised: int, delivered: int, paid: int) -> None:
    outcome = run(promised, delivered, False, paid, 0)
    if delivered >= promised:
        assert outcome is Outcome.FINAL


@given(
    paid=st.integers(1, 10_000_000),
    fee_bps=st.integers(0, 10_000),
    cuts=st.lists(st.integers(1, 10_000), min_size=1, max_size=6),
)
def test_refunds_split_exactly_and_never_take_more_than_the_share(
    paid: int, fee_bps: int, cuts: list[int]
) -> None:
    share = creator_share(paid, fee_bps)
    refunded = reversed_ = 0
    for cut in cuts:
        amount = min(max(paid * cut // 10_000, 1), paid - refunded)
        if amount <= 0:
            break
        funding = fund_refund(
            amount=amount, paid=paid, refunded=refunded, share=share, reversed_=reversed_
        )
        assert funding.total == amount
        assert funding.from_creator >= 0 and funding.from_platform >= 0
        refunded += amount
        reversed_ += funding.from_creator
        assert reversed_ <= share
    if refunded == paid:
        assert reversed_ == share
