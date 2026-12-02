from datetime import UTC, datetime, timedelta

import pytest
from hypothesis import given
from hypothesis import strategies as st

from packages.domain.checkout import (
    Cart,
    CartLine,
    InvalidTransition,
    SessionStatus,
    is_open,
    merge_lines,
    transition,
)
from packages.domain.consent import passkey_challenge
from packages.domain.disputes import DisputeReason, Stage, merge_status
from packages.domain.disputes import is_open as dispute_is_open
from packages.domain.ids import new_id
from packages.domain.money import creator_share, format_amount, platform_fee, share_of_refund
from packages.domain.provenance import Trusted, TrustedSource, Untrusted
from packages.domain.refunds import (
    Intent,
    Outcome,
    RefundFacts,
    RefundPolicy,
    RefundReason,
    decide_fraud_warning_refund,
    decide_refund,
)

pytestmark = pytest.mark.unit
NOW = datetime(2026, 12, 2, 12, tzinfo=UTC)


def facts(**changes: object) -> RefundFacts:
    values: dict[str, object] = {
        "paid_at": NOW - timedelta(days=1),
        "paid": 2900,
        "refunded": 0,
        "access_count": 0,
        "dispute_open": False,
        "policy": RefundPolicy(),
        **changes,
    }
    return RefundFacts(
        order_id=Trusted("ord_1", TrustedSource.ORDER_TOKEN),
        **{name: Trusted(value, TrustedSource.LEDGER) for name, value in values.items()},  # type: ignore[arg-type]
    )


REFUND = Untrusted(Intent.REFUND)


@pytest.mark.parametrize(
    ("changes", "outcome", "reason"),
    [
        ({}, Outcome.GRANTED, RefundReason.NEVER_OPENED),
        ({"refunded": 2900}, Outcome.DECLINED, RefundReason.NOTHING_LEFT),
        ({"dispute_open": True}, Outcome.DECLINED, RefundReason.DISPUTE_OPEN),
        ({"paid_at": NOW - timedelta(days=15)}, Outcome.DECLINED, RefundReason.OUTSIDE_WINDOW),
        ({"access_count": 1}, Outcome.CREATOR_REVIEW, RefundReason.ALREADY_OPENED),
        ({"paid": 20_000}, Outcome.CREATOR_REVIEW, RefundReason.OVER_AUTO_LIMIT),
    ],
)
def test_refund_policy(changes: dict[str, object], outcome: Outcome, reason: RefundReason) -> None:
    decision = decide_refund(REFUND, facts(**changes), NOW)
    assert (decision.outcome, decision.reasons) == (outcome, (reason,))
    assert decision.amount == (2900 if outcome is Outcome.GRANTED else 0)


def test_partial_refund_grants_only_the_remainder() -> None:
    assert decide_refund(REFUND, facts(refunded=900), NOW).amount == 2000


@pytest.mark.parametrize("intent", [i for i in Intent if i is not Intent.REFUND])
def test_other_intents_never_move_money(intent: Intent) -> None:
    assert decide_refund(Untrusted(intent), facts(), NOW).amount == 0


@given(st.integers(1, 100_000), st.integers(0, 100_000), st.integers(0, 3), st.booleans())
def test_refund_never_exceeds_what_is_left(
    paid: int, refunded: int, opened: int, disputed: bool
) -> None:
    given_facts = facts(paid=paid, refunded=refunded, access_count=opened, dispute_open=disputed)
    for decision in (
        decide_refund(REFUND, given_facts, NOW),
        decide_fraud_warning_refund(given_facts),
    ):
        assert 0 <= decision.amount <= max(0, paid - refunded)


def test_fraud_warning_refund_follows_creator_choice() -> None:
    assert decide_fraud_warning_refund(facts()).outcome is Outcome.GRANTED
    keep = RefundPolicy(refund_on_early_fraud_warning=False)
    assert decide_fraud_warning_refund(facts(policy=keep)).outcome is Outcome.CREATOR_REVIEW
    assert decide_fraud_warning_refund(facts(dispute_open=True)).outcome is Outcome.DECLINED
    assert decide_fraud_warning_refund(facts(refunded=2900)).outcome is Outcome.DECLINED


@given(st.integers(0, 10**9), st.integers(0, 10_000))
def test_fee_and_share_always_add_up(amount: int, bps: int) -> None:
    fee = platform_fee(amount, bps)
    assert 0 <= fee <= amount
    assert fee + creator_share(amount, bps) == amount


def test_ten_percent_fee() -> None:
    assert creator_share(2900, 1000) == 2610
    assert platform_fee(5, 1000) == 1
    for bad in ((-1, 1000), (1, 10_001)):
        with pytest.raises(ValueError):
            platform_fee(*bad)


@given(st.integers(1, 10**6), st.data())
def test_clawback_is_proportional_and_bounded(amount: int, data: st.DataObject) -> None:
    transferred = data.draw(st.integers(0, amount))
    refunded = data.draw(st.integers(0, amount))
    assert 0 <= share_of_refund(amount, refunded, transferred) <= transferred
    assert share_of_refund(amount, amount, transferred) == transferred


def test_clawback_rejects_impossible_refunds() -> None:
    with pytest.raises(ValueError):
        share_of_refund(100, 101, 90)
    assert format_amount(2905, "usd") == "29.05 USD"


def test_checkout_transitions() -> None:
    assert transition(SessionStatus.READY, SessionStatus.READY) is SessionStatus.READY
    assert transition(SessionStatus.IN_PROGRESS, SessionStatus.READY) is SessionStatus.READY
    for final in (SessionStatus.COMPLETED, SessionStatus.CANCELED, SessionStatus.EXPIRED):
        assert not is_open(final)
        with pytest.raises(InvalidTransition):
            transition(final, SessionStatus.IN_PROGRESS)


def test_cart_total_and_merging() -> None:
    assert merge_lines(["a", "b", "a"]) == [("a", 2), ("b", 1)]
    cart = Cart("cs_1", "cr_1", "usd", (CartLine("a", "A", 500, 2), CartLine("b", "B", 100, 1)))
    assert cart.total == 1100
    assert cart.to_payload()["total"] == 1100


def test_challenge_binds_cart_and_nonce() -> None:
    cart = "ab" * 32
    challenge = passkey_challenge(cart, b"n" * 16)
    assert challenge != passkey_challenge("cd" * 32, b"n" * 16)
    assert challenge != passkey_challenge(cart, b"m" * 16)
    with pytest.raises(ValueError):
        passkey_challenge(cart, b"short")


def test_dispute_status_only_moves_forward() -> None:
    assert merge_status(None, "needs_response") == "needs_response"
    assert merge_status("won", "needs_response") == "won"
    assert merge_status("under_review", "won") == "won"
    assert dispute_is_open("under_review")
    assert not dispute_is_open("lost")
    assert DisputeReason.from_stripe("unrecognized") is DisputeReason.GENERAL
    assert Stage.SUBMITTED.rank > Stage.PLANNED.rank


def test_ids_are_unique_and_prefixed() -> None:
    assert new_id("ord").startswith("ord_")
    assert len({new_id("ord") for _ in range(100)}) == 100
