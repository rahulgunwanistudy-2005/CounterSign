from dataclasses import replace

import pytest

from apps.shopper_agent.wallet import DemoWallet
from packages.application import checkout, consent, receipts
from packages.domain.consent import ConsentLevel
from packages.ledger.receipt import verify_receipt
from packages.protocols import ap2
from packages.storage.models import Order
from tests.support.authenticator import SoftAuthenticator
from tests.support.world import World, with_settings

pytestmark = pytest.mark.integration


def passkey() -> SoftAuthenticator:
    return SoftAuthenticator("shop.test", "https://shop.test")


async def register(world: World, order: Order, key: SoftAuthenticator) -> None:
    begun = await consent.begin_passkey(world.app, order)
    assert begun["step"] == "register"
    await consent.register_passkey(world.app, order, begun["nonce"], key.create(begun["options"]))


async def level(world: World, order: Order) -> int:
    async with world.app.sessions() as db:
        best = await receipts.best_consent(db, order.id)
    return best.level if best else 0


async def test_a_passkey_signs_the_cart_and_the_receipt_proves_it(world: World) -> None:
    order, key = await world.buy(), passkey()
    await register(world, order, key)
    begun = await consent.begin_passkey(world.app, order)
    assert begun["step"] == "sign"
    await consent.confirm_passkey(world.app, order, begun["nonce"], key.sign(begun["options"]))
    assert await level(world, order) == ConsentLevel.STRONG

    async with world.app.sessions() as db:
        receipt = await receipts.build_receipt(db, world.app, await db.get_one(Order, order.id))
    assert receipt["consent"]["proof"]["cart_hash"] == order.cart_hash
    assert all(check.passed for check in verify_receipt(receipt, world.app.settings.key_ring))


async def test_a_signature_cannot_be_replayed_or_moved(world: World) -> None:
    order, key = await world.buy(), passkey()
    await register(world, order, key)
    begun = await consent.begin_passkey(world.app, order)
    signed = key.sign(begun["options"])
    other = await world.buy("pr_reading_log")
    with pytest.raises(consent.ConsentError):
        await consent.confirm_passkey(world.app, other, begun["nonce"], signed)
    await consent.confirm_passkey(world.app, order, begun["nonce"], signed)
    with pytest.raises(consent.ConsentError):
        await consent.confirm_passkey(world.app, order, begun["nonce"], signed)
    assert await level(world, other) == ConsentLevel.NONE


@pytest.mark.parametrize(
    "change",
    [{"origin": "https://evil.test"}, {"rp_id": "evil.test"}, {"verified": False}],
)
async def test_a_bad_passkey_response_is_refused(world: World, change: dict[str, object]) -> None:
    order, key = await world.buy(), passkey()
    await register(world, order, key)
    begun = await consent.begin_passkey(world.app, order)
    bad = replace(key, **change)  # type: ignore[arg-type]
    with pytest.raises(consent.ConsentError):
        await consent.confirm_passkey(world.app, order, begun["nonce"], bad.sign(begun["options"]))
    assert await level(world, order) == ConsentLevel.NONE


async def test_a_challenge_expires(world: World) -> None:
    order, key = await world.buy(), passkey()
    begun = await consent.begin_passkey(world.app, order)
    world.clock.advance(minutes=6)
    with pytest.raises(consent.ConsentError, match="expired"):
        await consent.register_passkey(
            world.app, order, begun["nonce"], key.create(begun["options"])
        )


async def test_someone_elses_passkey_is_refused(world: World) -> None:
    mine, theirs = await world.buy(), await world.buy(email="other@example.com")
    my_key, their_key = passkey(), passkey()
    await register(world, mine, my_key)
    await register(world, theirs, their_key)
    begun = await consent.begin_passkey(world.app, mine)
    with pytest.raises(consent.ConsentError, match="does not belong"):
        await consent.confirm_passkey(
            world.app, mine, begun["nonce"], their_key.sign(begun["options"])
        )


async def test_consent_after_a_dispute_is_refused(world: World) -> None:
    order = await world.buy(card="pm_card_createDispute")
    await world.deliver_webhooks()
    await world.settle()
    with pytest.raises(consent.ConsentError, match="disputed"):
        await consent.confirm_email(world.app, order)


async def test_an_ap2_mandate_at_checkout_is_strong_consent(world: World) -> None:
    issuer = DemoWallet()
    trusting = with_settings(world, ap2_trusted_issuers=[issuer.public])
    caller = checkout.Caller("acp", "agent")
    session = await checkout.create(
        trusting.app, caller, ["pr_exam_planner"], buyer={"email": "buyer@example.com"}
    )
    checkout_jwt = checkout.signed_checkout(trusting.app, session)
    mandate = issuer.sign(checkout_jwt, audience="https://api.test", now=world.clock())
    order = await checkout.complete(
        trusting.app, caller, session.id, payment_token="pm_card_visa", ap2_mandate=mandate
    )
    assert await level(trusting, order) == ConsentLevel.STRONG


async def test_a_mandate_for_another_cart_stops_the_charge(world: World) -> None:
    issuer = DemoWallet()
    trusting = with_settings(world, ap2_trusted_issuers=[issuer.public])
    caller = checkout.Caller("acp", "agent")
    buyer = {"email": "buyer@example.com"}
    cheap = await checkout.create(trusting.app, caller, ["pr_reading_log"], buyer=buyer)
    dear = await checkout.create(trusting.app, caller, ["pr_exam_planner"], buyer=buyer)
    mandate = issuer.sign(
        checkout.signed_checkout(trusting.app, cheap),
        audience="https://api.test",
        now=world.clock(),
    )
    before = len(world.stripe.state.charges)
    with pytest.raises(checkout.CheckoutError, match="different cart"):
        await checkout.complete(
            trusting.app, caller, dear.id, payment_token="pm_card_visa", ap2_mandate=mandate
        )
    assert len(world.stripe.state.charges) == before


async def test_mandates_from_unknown_wallets_are_refused(world: World) -> None:
    issuer = DemoWallet()
    caller = checkout.Caller("acp", "agent")
    session = await checkout.create(
        world.app, caller, ["pr_exam_planner"], buyer={"email": "buyer@example.com"}
    )
    mandate = issuer.sign(
        checkout.signed_checkout(world.app, session),
        audience="https://api.test",
        now=world.clock(),
    )
    with pytest.raises(ap2.MandateRejected) as caught:
        ap2.verify_mandate(
            mandate,
            merchant_key=world.app.settings.ap2_key,
            issuer="https://api.test",
            trusted_issuers=[],
            cart_hash="0" * 64,
            now=world.clock(),
        )
    assert caught.value.code == "invalid_credential"
