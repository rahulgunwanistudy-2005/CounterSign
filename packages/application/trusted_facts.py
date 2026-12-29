"""The only place the refund rule's Trusted inputs are made. Each one names its source."""

from typing import Any

from packages.application.app import App
from packages.domain.provenance import Trusted, TrustedSource
from packages.domain.verdict import PayoutState, SaleFacts, VerdictPolicy
from packages.inspection.inspect import Inspection
from packages.listing.claims import Claim
from packages.storage.models import Case, Order, Payout


def verdict_policy(app: App) -> Trusted[VerdictPolicy]:
    return Trusted(VerdictPolicy(report_window=app.settings.hold), TrustedSource.PLATFORM_POLICY)


def claims(case: Case) -> Trusted[tuple[Claim, ...]]:
    """Claims read by the fixed rules from the frozen listing, plus grounded model pointers."""
    assert case.claims is not None
    found = tuple(Claim.from_json(item) for item in case.claims["claims"])
    return Trusted(found, TrustedSource.LISTING)


def inspection(data: dict[str, Any]) -> Trusted[Inspection]:
    return Trusted(Inspection.from_json(data), TrustedSource.INSPECTION)


def sale(app: App, order: Order, payout: Payout | None, case: Case) -> SaleFacts:
    assert order.paid_at is not None
    if payout is None:
        state = PayoutState.NONE
    elif payout.released_at is not None:
        state = PayoutState.RELEASED
    else:
        state = PayoutState.HELD
    # The report window runs on the same scaled clock as the hold.
    reported = order.paid_at + (case.opened_at - order.paid_at) / app.settings.clock_scale
    return SaleFacts(
        paid=Trusted(order.amount, TrustedSource.RAZORPAY),
        refunded=Trusted(order.refunded, TrustedSource.RAZORPAY),
        paid_at=Trusted(order.paid_at, TrustedSource.RAZORPAY),
        reported_at=Trusted(reported, TrustedSource.LEDGER),
        payout=Trusted(state, TrustedSource.LEDGER),
    )
