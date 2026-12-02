"""MCP tools for buyer agents. The same checkout rules apply as on every other channel."""

from collections.abc import Awaitable
from typing import Any

from mcp.server.mcpserver import Context, MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from mcp.server.transport_security import TransportSecuritySettings
from pydantic import BaseModel, EmailStr, TypeAdapter, ValidationError
from sqlalchemy import or_, select
from starlette.applications import Starlette

from apps.api.deps import agent_for_key
from apps.api.limits import spend_daily
from packages.application import checkout, refunds, tokens, views
from packages.application.app import App
from packages.domain.money import format_amount
from packages.storage.models import CheckoutSession, Creator, Order, Product

INSTRUCTIONS = (
    "Buy digital goods from independent creators. All payments run in Stripe test mode. "
    "Search, create a checkout with the buyer's email, then complete it with a Stripe test "
    "payment method. The buyer gets the file and a confirmation link by email."
)
UNVERIFIED = "Unverified agent"
_EMAIL = TypeAdapter(EmailStr)


class ProductResult(BaseModel):
    id: str
    title: str
    description: str
    price: str
    unit_amount: int
    currency: str
    creator: str
    refund_policy: str


class CheckoutResult(BaseModel):
    session_id: str
    status: str
    total: str
    amount: int
    currency: str
    lines: list[str]
    ap2_checkout_jwt: str


class OrderResult(BaseModel):
    order_id: str
    order_token: str
    status: str
    total: str
    receipt_url: str


class OrderStatus(BaseModel):
    order_id: str
    status: str
    consent: str
    refunded: str
    opened_count: int


class HelpResult(BaseModel):
    outcome: str
    reasons: list[str]
    amount_refunded: str


def build_mcp(app: App) -> MCPServer[Any]:
    server: MCPServer[Any] = MCPServer(
        "countersign", title="Countersign storefront", instructions=INSTRUCTIONS
    )

    def caller(context: Context[Any, Any]) -> checkout.Caller:
        headers = context.headers or {}
        agent = agent_for_key(app, headers.get("authorization"))
        return checkout.Caller("mcp", agent or UNVERIFIED)

    @server.tool()
    async def search_products(query: str = "") -> list[ProductResult]:
        """Find products by words in the title or description. Empty lists everything."""
        words = query.lower().split()[:8]
        async with app.sessions() as db:
            rows = (
                await db.execute(
                    select(Product, Creator)
                    .join(Creator, Product.creator_id == Creator.id)
                    .where(
                        Product.active,
                        *(
                            or_(
                                Product.title.icontains(word, autoescape=True),
                                Product.description.icontains(word, autoescape=True),
                                Creator.name.icontains(word, autoescape=True),
                            )
                            for word in words
                        ),
                    )
                    .order_by(Product.unit_amount)
                    .limit(20)
                )
            ).all()
        return [_product(product, creator) for product, creator in rows]

    @server.tool()
    async def get_product(product_id: str) -> ProductResult:
        """Read one product with its price and refund policy."""
        async with app.sessions() as db:
            product = await db.get(Product, product_id)
            if product is None or not product.active:
                raise ToolError("No such product")
            return _product(product, await db.get_one(Creator, product.creator_id))

    @server.tool()
    async def create_checkout(
        context: Context[Any, Any], product_ids: list[str], buyer_email: str
    ) -> CheckoutResult:
        """Start a checkout. Repeat an id to buy more than one copy."""
        try:
            email = _EMAIL.validate_python(buyer_email)
        except ValidationError as exc:
            raise ToolError("buyer_email is not a valid email address") from exc
        session = await _checked(
            checkout.create(app, caller(context), product_ids[:50], buyer={"email": email})
        )
        return _checkout(app, session)

    @server.tool()
    async def complete_checkout(
        context: Context[Any, Any],
        session_id: str,
        payment_method: str,
        ap2_mandate: str | None = None,
    ) -> OrderResult:
        """Pay with a Stripe test method such as pm_card_visa. An AP2 Checkout Mandate that
        covers this cart is recorded as strong buyer consent."""
        buyer_agent = caller(context)
        if (
            app.settings.demo_mode
            and buyer_agent.agent_name == UNVERIFIED
            and not await spend_daily(app, "orders", app.settings.demo_orders_per_day)
        ):
            raise ToolError("The demo reached today's order limit")
        order = await _checked(
            checkout.complete(
                app,
                buyer_agent,
                session_id,
                payment_token=payment_method,
                ap2_mandate=ap2_mandate,
            )
        )
        return OrderResult(
            order_id=order.id,
            order_token=tokens.issue(app.settings, tokens.TokenKind.ORDER, order.id, app.now()),
            status=order.status,
            total=format_amount(order.amount, order.currency),
            receipt_url=checkout.receipt_url(app, order.id),
        )

    @server.tool()
    async def get_order(order_token: str) -> OrderStatus:
        """Read an order with the token returned by complete_checkout."""
        order = await _order(app, order_token)
        async with app.sessions() as db:
            view = await views.order(db, order)
        return OrderStatus(
            order_id=order.id,
            status=order.status,
            consent=view.consent,
            refunded=format_amount(order.refunded, order.currency),
            opened_count=view.access_count,
        )

    @server.tool()
    async def ask_for_help(
        context: Context[Any, Any], order_token: str, message: str
    ) -> HelpResult:
        """Ask the shop a question or request a refund. A fixed policy decides refunds."""
        order = await _order(app, order_token)
        row = await refunds.handle_agent_request(app, order.id, message, caller(context).agent_name)
        return HelpResult(
            outcome=row.outcome,
            reasons=row.reasons,
            amount_refunded=format_amount(row.amount, order.currency),
        )

    return server


def mount_path(server: MCPServer[Any], allowed_hosts: list[str]) -> Starlette:
    """Stateless JSON, so any instance can answer any request."""
    return server.streamable_http_app(
        streamable_http_path="/",
        json_response=True,
        stateless_http=True,
        max_request_body_size=262_144,
        transport_security=TransportSecuritySettings(
            enable_dns_rebinding_protection=True,
            allowed_hosts=allowed_hosts,
            allowed_origins=[],
        ),
    )


async def _checked[T](pending: Awaitable[T]) -> T:
    try:
        return await pending
    except checkout.CheckoutError as exc:
        raise ToolError(f"{exc.code}: {exc.message}") from exc


async def _order(app: App, order_token: str) -> Order:
    order_id = tokens.read(app.settings, tokens.TokenKind.ORDER, order_token, app.now())
    if order_id is None:
        raise ToolError("order_token is not valid")
    async with app.sessions() as db:
        return await db.get_one(Order, order_id)


def _product(product: Product, creator: Creator) -> ProductResult:
    return ProductResult(
        id=product.id,
        title=product.title,
        description=product.description,
        price=format_amount(product.unit_amount, product.currency),
        unit_amount=product.unit_amount,
        currency=product.currency,
        creator=creator.name,
        refund_policy=creator.refund_policy_text,
    )


def _checkout(app: App, session: CheckoutSession) -> CheckoutResult:
    cart = checkout.to_cart(session)
    return CheckoutResult(
        session_id=session.id,
        status=session.status,
        total=format_amount(cart.total, cart.currency),
        amount=cart.total,
        currency=cart.currency,
        lines=[f"{line.quantity} x {line.title}" for line in cart.lines],
        ap2_checkout_jwt=checkout.signed_checkout(app, session),
    )
