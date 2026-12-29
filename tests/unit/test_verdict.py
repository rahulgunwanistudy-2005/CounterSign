from datetime import UTC, datetime, timedelta

import pytest

from infra import specimens as s
from packages.domain import cases
from packages.domain.money import creator_share, format_inr, fund_refund
from packages.domain.payouts import HoldReason, PayoutPolicy, decide_hold
from packages.domain.provenance import Trusted, TrustedSource
from packages.domain.verdict import (
    ClaimStatus,
    Outcome,
    PayoutState,
    Reason,
    SaleFacts,
    VerdictPolicy,
    decide,
)
from packages.inspection.inspect import inspect
from packages.listing.claims import Claim, Comparator, Origin, Quote, read_listing
from packages.listing.units import Unit

pytestmark = pytest.mark.unit
PAID_AT = datetime(2026, 12, 26, 10, tzinfo=UTC)
PRICE = 149_900


def sale(
    *,
    refunded: int = 0,
    days: float = 1,
    payout: PayoutState = PayoutState.HELD,
    paid: int = PRICE,
) -> SaleFacts:
    return SaleFacts(
        paid=Trusted(paid, TrustedSource.RAZORPAY),
        refunded=Trusted(refunded, TrustedSource.RAZORPAY),
        paid_at=Trusted(PAID_AT, TrustedSource.RAZORPAY),
        reported_at=Trusted(PAID_AT + timedelta(days=days), TrustedSource.LEDGER),
        payout=Trusted(payout, TrustedSource.RAZORPAY),
    )


def verdict(listing: str, content: bytes, name: str = "pack.zip", **facts: object):  # type: ignore[no-untyped-def]
    claims = tuple(read_listing({"title": listing}))
    return decide(
        Trusted(claims, TrustedSource.LISTING),
        Trusted(inspect(name, content), TrustedSource.INSPECTION),
        sale(**facts),  # type: ignore[arg-type]
        Trusted(VerdictPolicy(), TrustedSource.PLATFORM_POLICY),
    )


def canva(count: int) -> bytes:
    return s.pdf(links=[s.template_link("canva", i) for i in range(count)])


def test_twelve_of_fifty_is_a_full_refund() -> None:
    result = verdict("50 Canva Templates", canva(12), "access.pdf")
    assert result.outcome is Outcome.REFUND
    assert result.reasons == (Reason.SHORTFALL,)
    assert result.refund == PRICE
    [claim] = result.results
    assert (claim.status, claim.delivered, claim.shortfall_bps) == (ClaimStatus.SHORT, 12, 7600)


def test_an_honest_pack_stays_final() -> None:
    result = verdict("50 Canva Templates", canva(50), "access.pdf")
    assert result.outcome is Outcome.FINAL
    assert result.refund == 0


def test_more_than_promised_is_fine() -> None:
    assert verdict("50 Canva Templates", canva(55), "a.pdf").outcome is Outcome.FINAL


def test_a_small_shortfall_refunds_its_share() -> None:
    result = verdict("50 Canva Templates", canva(48), "a.pdf")
    assert result.outcome is Outcome.REFUND
    assert result.reasons == (Reason.SMALL_SHORTFALL,)
    assert result.refund == 5_996  # 4% of ₹1,499, rounded up to whole paise


def test_nothing_delivered_is_a_refund_even_without_promises() -> None:
    result = verdict("A beautiful pack", s.zip_of({".DS_Store": b"x"}))
    assert result.outcome is Outcome.REFUND
    assert result.reasons == (Reason.NOT_DELIVERED,)


def test_no_countable_promise_goes_to_the_creator() -> None:
    result = verdict("A premium aesthetic planner", canva(1), "a.pdf")
    assert result.outcome is Outcome.REVIEW
    assert result.reasons == (Reason.NO_CLAIMS,)


def test_what_cannot_be_measured_goes_to_the_creator() -> None:
    pack = s.zip_of({"rest.rar": b"Rar!\x1a\x07\x00", "links.pdf": canva(12)})
    result = verdict("50 Canva Templates", pack)
    assert result.outcome is Outcome.REVIEW
    assert result.reasons == (Reason.NOT_CHECKABLE,)
    assert result.results[0].status is ClaimStatus.NOT_CHECKABLE


def test_a_model_reading_alone_never_refunds() -> None:
    mapped = Claim(
        Unit.TEMPLATE,
        50,
        Comparator.AT_LEAST,
        Origin.MODEL_MAPPED,
        (Quote("title", 0, 9, "50 kits"),),
    )
    result = decide(
        Trusted((mapped,), TrustedSource.LISTING),
        Trusted(inspect("a.pdf", canva(12)), TrustedSource.INSPECTION),
        sale(),
        Trusted(VerdictPolicy(), TrustedSource.PLATFORM_POLICY),
    )
    assert result.outcome is Outcome.REVIEW
    assert result.reasons == (Reason.MODEL_READING_ONLY,)
    assert result.refund == 0


@pytest.mark.parametrize(
    ("facts", "gate"),
    [
        ({"days": 9}, Reason.OUTSIDE_WINDOW),
        ({"payout": PayoutState.RELEASED}, Reason.AFTER_RELEASE),
    ],
)
def test_gates_send_a_refund_to_a_person(facts: dict[str, object], gate: Reason) -> None:
    result = verdict("50 Canva Templates", canva(12), "a.pdf", **facts)
    assert result.outcome is Outcome.REVIEW
    assert result.reasons == (Reason.SHORTFALL, gate)
    assert result.refund == 0
    assert result.proposed_refund == PRICE


def test_a_sale_above_the_limit_goes_to_a_person_even_for_a_small_gap() -> None:
    # The limit is on the price, so 49 of 50 is reviewed just like 12 of 50.
    for delivered in (12, 49):
        result = verdict("50 Canva Templates", canva(delivered), "a.pdf", paid=1_000_100)
        assert result.outcome is Outcome.REVIEW
        assert Reason.OVER_LIMIT in result.reasons
        assert result.refund == 0
        assert result.proposed_refund > 0


def test_an_honest_sale_above_the_limit_stays_final() -> None:
    result = verdict("50 Canva Templates", canva(50), "a.pdf", paid=1_000_100)
    assert result.outcome is Outcome.FINAL


def test_nothing_left_to_refund() -> None:
    result = verdict("50 Canva Templates", canva(12), "a.pdf", refunded=PRICE)
    assert result.outcome is Outcome.NOTHING_LEFT


def test_runtime_has_a_small_tolerance() -> None:
    course = s.zip_of({"1.mp4": s.mp4(5 * 3600), "2.mp4": s.mp4(4.8 * 3600)})
    assert verdict("10 hours of video lessons", course).outcome is Outcome.FINAL
    short = s.zip_of({"1.mp4": s.mp4(3 * 3600)})
    assert verdict("10 hours of video lessons", short).outcome is Outcome.REFUND


def test_the_refund_comes_from_the_held_share_first() -> None:
    share = creator_share(PRICE, 1000)
    funding = fund_refund(amount=PRICE, paid=PRICE, refunded=0, share=share, reversed_=0)
    assert (format_inr(share), funding.from_creator, funding.from_platform) == (
        "₹1,349.10",
        share,
        14_990,
    )


def test_partial_refunds_never_pull_back_more_than_the_share() -> None:
    share = creator_share(PRICE, 1000)
    first = fund_refund(amount=5_996, paid=PRICE, refunded=0, share=share, reversed_=0)
    rest = fund_refund(
        amount=PRICE - 5_996, paid=PRICE, refunded=5_996, share=share, reversed_=first.from_creator
    )
    assert first.from_creator + rest.from_creator == share


def test_hold_has_no_end_while_a_report_is_open() -> None:
    policy = PayoutPolicy()
    open_ = decide_hold(
        paid_at=PAID_AT, now=PAID_AT, open_report=True, remaining_share=1, policy=policy
    )
    assert (open_.on_hold, open_.until, open_.reason) == (True, None, HoldReason.OPEN_REPORT)
    later = decide_hold(
        paid_at=PAID_AT,
        now=PAID_AT + timedelta(days=8),
        open_report=False,
        remaining_share=1,
        policy=policy,
    )
    assert (later.on_hold, later.reason) == (False, HoldReason.RELEASE_DUE)


def test_closed_cases_cannot_move() -> None:
    status = cases.advance(cases.Status.CHECKING, cases.Event.VERDICT_REFUND)
    status = cases.advance(status, cases.Event.REFUND_PAID)
    assert status is cases.Status.REFUNDED
    with pytest.raises(cases.InvalidTransition):
        cases.advance(status, cases.Event.REFUND_PAID)
