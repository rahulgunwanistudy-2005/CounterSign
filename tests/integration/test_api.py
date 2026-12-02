import asyncio
import hashlib
import json
from collections.abc import AsyncIterator
from typing import Any

import httpx
import pytest
import pytest_asyncio
from mcp import Client

from apps.api.limits import WORK_BITS
from apps.api.main import create_api
from apps.api.mcp_server import build_mcp
from packages.application import tokens
from packages.ledger.receipt import verify_receipt
from packages.protocols import acp_models as acp
from tests.support.authenticator import SoftAuthenticator
from tests.support.world import World, with_settings
from tools.stripe_simulator.server import sign

pytestmark = pytest.mark.integration
ACP = {"Authorization": "Bearer demo-agent-key", "API-Version": "2026-04-17"}
CART = {"line_items": [{"id": "pr_exam_planner"}], "currency": "usd", "capabilities": {}}
BUYER = {"email": "buyer@example.com"}


@pytest_asyncio.fixture
async def http(world: World) -> AsyncIterator[httpx.AsyncClient]:
    async with client_for(world) as client:
        yield client


def client_for(world: World) -> httpx.AsyncClient:
    transport = httpx.ASGITransport(create_api(world.app))
    return httpx.AsyncClient(transport=transport, base_url="https://api.test")


def key(value: str) -> dict[str, str]:
    return {**ACP, "Idempotency-Key": value}


def pay(token: str = "pm_card_visa", **credential: Any) -> dict[str, Any]:
    return {
        "buyer": BUYER,
        "payment_data": {
            "handler_id": "stripe_test",
            "instrument": {
                "type": "card",
                "credential": {"type": "spt", "token": token, **credential},
            },
        },
    }


async def acp_order(http: httpx.AsyncClient, name: str = "a") -> dict[str, Any]:
    created = await http.post("/acp/checkout_sessions", json=CART, headers=key(f"{name}-1"))
    path = f"/acp/checkout_sessions/{created.json()['id']}/complete"
    done = await http.post(path, json=pay(), headers=key(f"{name}-2"))
    assert done.status_code == 200, done.text
    return dict(done.json())


async def test_acp_checkout_from_create_to_order(http: httpx.AsyncClient) -> None:
    created = await http.post("/acp/checkout_sessions", json=CART, headers=key("c1"))
    assert created.status_code == 201
    assert created.headers["idempotency-key"] == "c1"
    assert created.headers["request-id"]
    session = acp.CheckoutSession.model_validate(created.json())
    assert session.status == acp.Status.not_ready_for_payment
    path = f"/acp/checkout_sessions/{session.id}"
    updated = await http.post(path, json={"buyer": BUYER}, headers=key("c2"))
    assert updated.json()["status"] == "ready_for_payment"
    done = await http.post(f"{path}/complete", json=pay(), headers=key("c3"))
    acp.CheckoutSessionWithOrder.model_validate(done.json())
    assert done.json()["order"]["checkout_session_id"] == session.id
    again = await http.get(path, headers=ACP)
    assert again.json()["status"] == "completed"
    late = await http.post(f"{path}/cancel", json={}, headers=key("c4"))
    assert late.status_code == 405
    acp.Error.model_validate(late.json())


async def test_acp_replays_conflicts_and_missing_keys(http: httpx.AsyncClient) -> None:
    first = await http.post("/acp/checkout_sessions", json=CART, headers=key("same"))
    replay = await http.post("/acp/checkout_sessions", json=CART, headers=key("same"))
    assert replay.json() == first.json()
    assert replay.headers["idempotent-replayed"] == "true"
    changed = {**CART, "line_items": [{"id": "pr_reading_log"}]}
    conflict = await http.post("/acp/checkout_sessions", json=changed, headers=key("same"))
    assert (conflict.status_code, conflict.json()["code"]) == (422, "idempotency_conflict")
    missing = await http.post("/acp/checkout_sessions", json=CART, headers=ACP)
    assert (missing.status_code, missing.json()["code"]) == (400, "idempotency_key_required")


async def test_acp_parallel_requests_with_one_key_charge_once(
    http: httpx.AsyncClient, world: World
) -> None:
    created = await http.post(
        "/acp/checkout_sessions", json={**CART, "buyer": BUYER}, headers=key("p1")
    )
    path = f"/acp/checkout_sessions/{created.json()['id']}/complete"
    before = len(world.stripe.state.charges)
    replies = await asyncio.gather(
        *(http.post(path, json=pay(), headers=key("p2")) for _ in range(10))
    )
    assert {reply.status_code for reply in replies} <= {200, 409}
    assert any(reply.status_code == 200 for reply in replies)
    assert all(reply.headers["retry-after"] == "1" for reply in replies if reply.status_code == 409)
    assert len(world.stripe.state.charges) - before == 1


@pytest.mark.parametrize(
    ("headers", "status"),
    [
        ({}, 401),
        ({"Authorization": "Bearer nope", "API-Version": "2026-04-17"}, 401),
        ({"Authorization": "Bearer demo-agent-key", "API-Version": "2020-01-01"}, 400),
    ],
)
async def test_acp_refuses_bad_callers(
    http: httpx.AsyncClient, headers: dict[str, str], status: int
) -> None:
    reply = await http.post(
        "/acp/checkout_sessions", json=CART, headers={**headers, "Idempotency-Key": "x"}
    )
    assert reply.status_code == status
    acp.Error.model_validate(reply.json())


async def test_acp_bad_bodies_name_the_field(http: httpx.AsyncClient) -> None:
    reply = await http.post(
        "/acp/checkout_sessions",
        json={**CART, "line_items": [{"id": "pr_exam_planner", "price": 1}]},
        headers=key("b1"),
    )
    assert reply.status_code == 400
    assert reply.json()["param"] == "$.line_items[0].price"


async def test_a_declined_card_is_402_and_the_session_stays_open(http: httpx.AsyncClient) -> None:
    created = await http.post("/acp/checkout_sessions", json=CART, headers=key("d1"))
    path = f"/acp/checkout_sessions/{created.json()['id']}"
    declined = await http.post(
        f"{path}/complete", json=pay("pm_card_visa_chargeDeclined"), headers=key("d2")
    )
    assert (declined.status_code, declined.json()["code"]) == (402, "payment_declined")
    assert (await http.get(path, headers=ACP)).json()["status"] == "ready_for_payment"


async def test_a_shared_payment_token_pays_inside_its_limits(
    http: httpx.AsyncClient, world: World
) -> None:
    async with httpx.AsyncClient() as stripe:
        granted = await stripe.post(
            f"{world.stripe.base}/v1/test_helpers/shared_payment/granted_tokens",
            headers={"Authorization": "Bearer sk_test_x"},
            data={
                "payment_method": "pm_card_visa",
                "usage_limits[currency]": "usd",
                "usage_limits[max_amount]": "1900",
            },
        )
    created = await http.post("/acp/checkout_sessions", json=CART, headers=key("s1"))
    path = f"/acp/checkout_sessions/{created.json()['id']}/complete"
    done = await http.post(path, json=pay(granted.json()["id"]), headers=key("s2"))
    assert done.status_code == 200


async def test_the_agent_gets_an_order_token_and_never_the_buyer_link(
    http: httpx.AsyncClient, world: World
) -> None:
    body = await acp_order(http)
    token = body["metadata"]["order_token"]
    assert "confirm#" not in json.dumps(body)
    refused = await http.get("/v1/buyer/order", headers={"Authorization": f"Bearer {token}"})
    assert refused.status_code == 401
    helped = await http.post(
        "/v1/agent-requests",
        headers={"Authorization": f"Bearer {token}"},
        json={"message": "Please refund"},
    )
    assert helped.json()["outcome"] == "creator_review"


async def test_the_buyer_page_confirms_with_a_passkey_and_downloads(
    http: httpx.AsyncClient, world: World
) -> None:
    started = await http.post(
        "/v1/checkouts", json={"product_ids": ["pr_exam_planner"], "email": "buyer@example.com"}
    )
    paid = await http.post(
        f"/v1/checkouts/{started.json()['session_id']}/pay", json={"payment_method": "pm_card_visa"}
    )
    order_id = paid.json()["order_id"]
    assert paid.json()["demo_inbox_url"] is None
    token = tokens.issue(world.app.settings, tokens.TokenKind.BUYER, order_id, world.clock())
    buyer = {"Authorization": f"Bearer {token}"}
    authenticator = SoftAuthenticator("shop.test", "https://shop.test")
    for path in ("register", "confirm"):
        step = (await http.post("/v1/buyer/passkey/begin", headers=buyer)).json()
        credential = (authenticator.create if path == "register" else authenticator.sign)(
            step["options"]
        )
        reply = await http.post(
            f"/v1/buyer/passkey/{path}",
            headers=buyer,
            json={"nonce": step["nonce"], "credential": credential},
        )
        assert reply.status_code == 204, reply.text
    order = (await http.get("/v1/buyer/order", headers=buyer)).json()
    assert order["consents"][0]["level"] == "strong"
    link = (await http.post(f"/v1/buyer/files/{order['files'][0]['id']}", headers=buyer)).json()
    file = await http.get(link["url"])
    assert hashlib.sha256(file.content).hexdigest() == order["files"][0]["sha256"]
    receipt = (await http.get(f"/v1/receipts/{order_id}")).json()
    assert all(check.passed for check in verify_receipt(receipt, world.app.settings.key_ring))
    entries = (await http.get(f"/v1/console/orders/{order_id}/timeline")).json()
    assert entries[-1]["kind"] == "payout.hold_decided"


async def test_the_public_console_never_shows_who_bought(
    http: httpx.AsyncClient, world: World
) -> None:
    world = with_settings(world, demo_mode=True)
    order = await world.buy(card="pm_card_createDispute", email="secret.person@example.com")
    await world.settle()
    console = await http.get("/v1/console")
    dispute = console.json()["disputes"][0]["id"]
    pages = [
        "/v1/console",
        f"/v1/console/orders/{order.id}",
        f"/v1/console/orders/{order.id}/timeline",
        f"/v1/console/disputes/{dispute}",
        f"/v1/receipts/{order.id}",
        "/v1/ledger/meera-prints",
        "/v1/trust",
    ]
    for page in pages:
        reply = await http.get(page)
        assert reply.status_code == 200
        assert "secret.person" not in reply.text
    packet = await http.get(f"/v1/console/disputes/{dispute}/packet.pdf")
    assert packet.content.startswith(b"%PDF")
    from io import BytesIO

    from pypdf import PdfReader

    text = " ".join(page.extract_text() for page in PdfReader(BytesIO(packet.content)).pages)
    assert "secret.person" not in text


async def test_webhooks_need_a_real_signature(http: httpx.AsyncClient) -> None:
    body = b'{"id":"evt_1","object":"event","type":"ping","livemode":false,"data":{"object":{}}}'
    good = await http.post(
        "/webhooks/stripe", content=body, headers={"Stripe-Signature": sign(body, "whsec_local")}
    )
    bad = await http.post("/webhooks/stripe", content=body, headers={"Stripe-Signature": "t=1"})
    assert (good.status_code, bad.status_code) == (204, 400)


async def test_security_headers_size_limit_and_cors(http: httpx.AsyncClient) -> None:
    reply = await http.get("/health")
    assert reply.headers["x-frame-options"] == "DENY"
    huge = await http.post("/v1/checkouts", content=b"x" * 1_100_000)
    assert huge.status_code == 413
    other = await http.get("/health", headers={"Origin": "https://evil.test"})
    assert "access-control-allow-origin" not in other.headers


async def test_readiness_reports_the_queue(http: httpx.AsyncClient) -> None:
    assert (await http.get("/ready")).json()["status"] == "ready"


async def test_agent_calls_are_limited_in_the_protocol_error_shape(world: World) -> None:
    async with client_for(with_settings(world, agent_calls_per_minute=2)) as http:
        replies = [await http.get("/acp/checkout_sessions/cs_x", headers=ACP) for _ in range(3)]
    assert [reply.status_code for reply in replies] == [404, 404, 429]
    acp.Error.model_validate(replies[-1].json())
    assert int(replies[-1].headers["retry-after"]) > 0


async def test_rate_limits_answer_429(http: httpx.AsyncClient) -> None:
    body = {"product_ids": ["pr_exam_planner"], "email": "buyer@example.com"}
    codes = [(await http.post("/v1/checkouts", json=body)).status_code for _ in range(25)]
    assert codes.count(201) >= 20
    assert 429 in codes


async def test_mcp_tools_shop_and_ask_for_help(world: World) -> None:
    async with Client(build_mcp(world.app)) as agent:
        found = await agent.call_tool("search_products", {"query": "scarf"})
        assert found.structured_content is not None
        assert found.structured_content["result"][0]["id"] == "pr_harbour_scarf"
        cart = await agent.call_tool(
            "create_checkout",
            {"product_ids": ["pr_harbour_scarf"], "buyer_email": "buyer@example.com"},
        )
        assert cart.structured_content is not None
        order = await agent.call_tool(
            "complete_checkout",
            {
                "session_id": cart.structured_content["session_id"],
                "payment_method": "pm_card_visa",
            },
        )
        assert order.structured_content is not None
        token = order.structured_content["order_token"]
        status = await agent.call_tool("get_order", {"order_token": token})
        assert status.structured_content is not None
        assert status.structured_content["consent"] == "none"
        reply = await agent.call_tool(
            "ask_for_help", {"order_token": token, "message": "refund please"}
        )
        assert reply.structured_content is not None
        assert reply.structured_content["outcome"] == "creator_review"
        bad = await agent.call_tool("get_order", {"order_token": "nope"})
        assert bad.is_error


def solve(challenge: str) -> str:
    for number in range(10_000_000):
        digest = hashlib.sha256(f"{challenge}.{number}".encode()).digest()
        if not int.from_bytes(digest[:4]) >> (32 - WORK_BITS):
            return str(number)
    raise AssertionError("no answer")


async def test_the_demo_needs_a_solved_puzzle_once(world: World) -> None:
    async with client_for(with_settings(world, demo_mode=True)) as http:
        challenge = (await http.get("/v1/demo/puzzle")).json()["challenge"]
        body = {"scenario": "purchase", "challenge": challenge, "answer": "wrong"}
        assert (await http.post("/v1/demo/runs", json=body)).status_code == 400
    async with client_for(world) as http:
        assert (await http.get("/v1/demo/puzzle")).status_code == 404
