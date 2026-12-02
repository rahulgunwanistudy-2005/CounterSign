"""Every request we send must fit Stripe's published API. stripe-mock enforces that.

Start it with `docker run -p 12112:12111 stripe/stripe-mock` and set STRIPE_MOCK_URL.
"""

import os
from typing import Any

import pytest
from stripe.params import DisputeUpdateParamsEvidence

from packages.evidence.playbooks import FILE_ITEMS, Item
from packages.storage.models import Creator
from packages.stripe_adapter.gateway import CardDeclined, ChargeRequest, StripeGateway
from tools.stripe_bootstrap import test_account as bootstrap_account

MOCK = os.environ.get("STRIPE_MOCK_URL", "")

pytestmark = pytest.mark.contract


def test_every_evidence_field_exists_at_stripe() -> None:
    """stripe-mock does not check field names, so compare with Stripe's own library."""
    assert {item.value for item in Item} <= set(DisputeUpdateParamsEvidence.__annotations__)


@pytest.fixture
def stripe() -> StripeGateway:
    if not MOCK:
        pytest.skip("set STRIPE_MOCK_URL to run against stripe-mock")
    return StripeGateway("sk_test_123", MOCK)


async def test_charge(stripe: StripeGateway) -> None:
    request = ChargeRequest("ord_1", 1900, "usd", "pm_card_visa", "Planner", "charge:ord_1")
    # stripe-mock answers with a fixed, unpaid intent. Reaching it means our request was valid.
    with pytest.raises(CardDeclined):
        await stripe.charge(request)


async def test_refund_and_payouts(stripe: StripeGateway) -> None:
    assert await stripe.refund("ch_1", 1900, key="refund")
    assert await stripe.transfer(
        charge_id="ch_1",
        account="acct_1",
        amount=1710,
        currency="usd",
        order_id="ord_1",
        key="transfer",
    )
    assert await stripe.reverse_transfer("tr_1", 1710, key="reverse")


async def test_evidence(stripe: StripeGateway) -> None:
    uploaded = await stripe.upload_evidence("packet.pdf", b"%PDF-1.4", key="file")
    evidence = {item.value: uploaded if item in FILE_ITEMS else "text" for item in Item}
    assert await stripe.submit_evidence("dp_1", evidence, key="submit")


async def test_connected_accounts(stripe: StripeGateway) -> None:
    params: Any = bootstrap_account(
        Creator(id="cr_1", handle="maker", name="Made Up"), "https://shop.test"
    )
    account = await stripe._client.v1.accounts.create_async(params)
    assert account.id
