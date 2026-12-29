import pytest

from tests.support.world import World

pytestmark = pytest.mark.integration


async def test_twelve_of_fifty_is_refunded_from_the_creators_hold(world: World) -> None:
    order = await world.buy("pixelpatch", "coach-canva-templates")
    case_id = await world.report(
        order["buyer_token"], "The listing says 50 templates. I only found 12."
    )
    await world.run_jobs()
    case = await world.case(case_id)
    assert case["status"] == "refunded"
    assert case["verdict"]["outcome"] == "refund_owed"
    [result] = case["verdict"]["results"]
    assert (result["claim"]["amount"], result["delivered"]) == (50, 12)
    [refund] = case["refunds"]
    assert (refund["amount"], refund["from_creator"], refund["from_platform"]) == (
        149_900,
        134_910,
        14_990,
    )
    assert refund["reversal_id"].startswith("rvrsl_")
    assert case["payout"]["reversed"] == 134_910
    assert case["payout"]["released_at"] is None
    assert "payout.released" not in [e["kind"] for e in case["entries"]]
    assert [s["status"] for s in case["steps"]] == ["done"] * 7
    kinds = [e["kind"] for e in case["entries"]]
    for kind in (
        "case.claims_read",
        "case.file_inspected",
        "case.decided",
        "payout.reversed",
        "refund.issued",
    ):
        assert kind in kinds


async def test_an_honest_pack_stays_final_and_the_hold_resumes(world: World) -> None:
    order = await world.buy("pixelpatch", "brand-story-kit")
    case_id = await world.report(order["buyer_token"], "I don't like the colours.")
    await world.run_jobs()
    case = await world.case(case_id)
    assert case["status"] == "final"
    assert case["refunds"] == []
    assert case["payout"]["on_hold"] is True
    assert case["payout"]["hold_until"] is not None


async def test_copies_do_not_pad_a_pack(world: World) -> None:
    order = await world.buy("frameforge", "mobile-lightroom-presets")
    case_id = await world.report(order["buyer_token"], "Some presets look the same?")
    await world.run_jobs()
    case = await world.case(case_id)
    assert case["status"] == "refunded"
    assert case["verdict"]["results"][0]["delivered"] == 18


async def test_no_countable_promise_goes_to_the_creator(world: World) -> None:
    order = await world.buy("meeralearns", "second-brain-notion")
    case_id = await world.report(order["buyer_token"], "This is not premium at all.")
    await world.run_jobs()
    case = await world.case(case_id)
    assert case["status"] == "review"
    decided = await world.http.post(
        f"/v1/console/cases/{case_id}/decision",
        json={"action": "keep_final", "note": "It is as described."},
    )
    assert decided.status_code == 200, decided.text
    await world.run_jobs()
    assert (await world.case(case_id))["status"] == "kept_final"


async def test_a_creator_can_fix_instead_of_refunding(world: World) -> None:
    from infra import specimens as s

    order = await world.buy("pixelpatch", "coach-canva-templates")
    case_id = await world.report(order["buyer_token"], "Only 12 templates.", remedy="fix")
    await world.run_jobs()
    assert (await world.case(case_id))["status"] == "fixing"
    fixed = s.zip_of(
        {"links.pdf": s.pdf(links=[s.template_link("canva", i, "fixed") for i in range(50)])}
    )
    reply = await world.http.post(
        f"/v1/console/cases/{case_id}/fix",
        files={"file": ("coach-templates-fixed.zip", fixed, "application/zip")},
    )
    assert reply.status_code == 200, reply.text
    assert reply.json()["passed"] is True
    await world.run_jobs()
    case = await world.case(case_id)
    assert case["status"] == "fixed"
    assert case["refunds"] == []


async def test_a_fix_that_never_comes_refunds_by_itself(world: World) -> None:
    order = await world.buy("pixelpatch", "coach-canva-templates")
    case_id = await world.report(order["buyer_token"], "Only 12 templates.", remedy="fix")
    await world.run_jobs()
    world.clock.advance(days=3)
    await world.run_jobs()
    assert (await world.case(case_id))["status"] == "refunded"


async def test_a_small_shortfall_refunds_its_share(world: World) -> None:
    order = await world.buy("meeralearns", "upsc-economy-notes")
    case_id = await world.report(order["buyer_token"], "Two pages are missing.")
    await world.run_jobs()
    case = await world.case(case_id)
    assert case["status"] == "refunded"
    assert case["refunds"][0]["amount"] == 667  # 167 bps of ₹399, rounded up
    assert case["payout"]["mode"] == "ledger"


async def test_the_payout_is_released_after_the_hold(world: World) -> None:
    order = await world.buy("raghavbeats", "lofi-nights")
    world.clock.advance(days=8)
    await world.run_jobs()
    view = (
        await world.http.get(
            "/v1/buyer/order", headers={"Authorization": f"Bearer {order['buyer_token']}"}
        )
    ).json()
    console = (await world.http.get("/v1/console/raghavbeats")).json()
    assert console["orders"][0]["payout"] == "released"
    assert view["status"] == "paid"


async def test_a_bad_signature_is_refused(world: World) -> None:
    started = (
        await world.http.post(
            "/v1/stores/pixelpatch/products/brand-story-kit/checkout",
            json={"email": "x@example.com"},
        )
    ).json()
    paid = (
        await world.http.post("/sim/razorpay/pay", json={"order_id": started["razorpay_order_id"]})
    ).json()
    paid["razorpay_signature"] = "0" * 64
    reply = await world.http.post(f"/v1/orders/{started['order_id']}/confirm", json=paid)
    assert reply.status_code == 400


async def test_the_webhook_completes_a_sale_when_the_browser_never_returns(world: World) -> None:
    started = (
        await world.http.post(
            "/v1/stores/pixelpatch/products/brand-story-kit/checkout",
            json={"email": "x@example.com"},
        )
    ).json()
    paid = (
        await world.http.post("/sim/razorpay/pay", json={"order_id": started["razorpay_order_id"]})
    ).json()
    # The tab closed before Checkout's handler ran. Razorpay still captures and sends a webhook.
    payment = await world.app.rails.payment(paid["razorpay_payment_id"])
    await world.app.rails.capture(payment)
    await world.run_jobs()
    console = (await world.http.get("/v1/console/pixelpatch")).json()
    assert console["stats"]["sales"] == 1


async def test_a_refund_survives_razorpay_failing_mid_way(world: World) -> None:
    order = await world.buy("pixelpatch", "coach-canva-templates")
    assert world.app.simulator is not None
    world.app.simulator.fail_next("/v1/payments", times=4)
    case_id = await world.report(order["buyer_token"], "Only 12.")
    await world.run_jobs()
    world.clock.advance(minutes=10)
    await world.run_jobs()
    case = await world.case(case_id)
    assert case["status"] == "refunded"
    payment = order["payment"]["razorpay_payment_id"]
    assert len(world.app.simulator.state.refunds[payment]) == 1


async def test_one_open_report_per_order(world: World) -> None:
    order = await world.buy("pixelpatch", "coach-canva-templates")
    await world.report(order["buyer_token"], "Only 12.", remedy="fix")
    again = await world.http.post(
        "/v1/buyer/reports",
        json={"note": "again"},
        headers={"Authorization": f"Bearer {order['buyer_token']}"},
    )
    assert again.status_code == 409


async def test_a_verdict_receipt_checks_offline(world: World) -> None:
    from packages.ledger.keys import KeyRing
    from packages.ledger.receipt import verify_receipt

    order = await world.buy("pixelpatch", "coach-canva-templates")
    await world.report(order["buyer_token"], "Only 12 of 50.")
    await world.run_jobs()
    receipt = (await world.http.get(f"/v1/receipts/{order['order_id']}")).json()
    keys = KeyRing.from_jwks((await world.http.get("/.well-known/countersign-keys.json")).json())
    checks = verify_receipt(receipt, keys)
    assert all(c.passed for c in checks), [c for c in checks if not c.passed]
    names = {c.name for c in checks}
    assert {"listing as bought", "file as delivered", "checkpoint signature"} <= names
    receipt["subject"]["refunded"] = 0
    assert not verify_receipt(receipt, keys)[0].passed
