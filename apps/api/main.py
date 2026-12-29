"""The HTTP service: storefronts, the buyer's report, cases, the console, MCP and webhooks."""

import asyncio
import logging
import os
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import AsyncExitStack, asynccontextmanager

from fastapi import FastAPI, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from opentelemetry import trace
from opentelemetry.propagate import extract
from sqlalchemy.exc import SQLAlchemyError
from starlette.exceptions import HTTPException

from apps.api.deps import agent_for_key
from apps.api.idempotency import IdempotencyError
from apps.api.limits import RateLimiter, wait_for
from apps.api.mcp_server import build_mcp, mount_path
from apps.api.routers import buyer, console, store, system
from apps.worker.main import run_worker
from packages.application import checkout, telemetry, webhooks
from packages.application.app import App, build_app
from packages.application.jobs import build_handlers
from packages.razorpay.gateway import RazorpayRejected, RazorpayTransient
from packages.settings import Settings
from packages.storage.database import build_engine, build_sessions

logger = logging.getLogger(__name__)
tracer = trace.get_tracer(__name__)

MAX_BODY = 1_048_576
MAX_UPLOAD = 50 * 1024 * 1024 + 65_536
SECURITY_HEADERS = {
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",
    "Referrer-Policy": "no-referrer",
    "Strict-Transport-Security": "max-age=31536000; includeSubDomains",
    "Cross-Origin-Resource-Policy": "cross-origin",
}
TRACED = ("/v1/stores", "/v1/orders", "/v1/buyer", "/v1/console", "/webhooks", "/mcp")
_ERRORS = (SQLAlchemyError, OSError, TimeoutError, RazorpayTransient)


def create_api(app: App, *, spans: telemetry.SpanBuffer | None = None) -> FastAPI:
    mcp_app = mount_path(build_mcp(app), _allowed_hosts(app.settings))

    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncIterator[None]:
        stop = asyncio.Event()
        async with AsyncExitStack() as stack:
            if spans is not None:
                await stack.enter_async_context(spans.flushing(app.sessions))
            await stack.enter_async_context(mcp_app.router.lifespan_context(mcp_app))
            worker = None
            if app.settings.embedded_worker:
                worker = asyncio.create_task(
                    run_worker(
                        app.sessions,
                        build_handlers(app),
                        app.now,
                        stop,
                        poll_seconds=app.settings.worker_poll_seconds,
                    )
                )
            yield
            stop.set()
            if worker is not None:
                await worker

    api = FastAPI(
        title="CounterSign API",
        version="2.0.0",
        description=(
            "Refund verdicts for creator stores: the delivered file is checked against the "
            "listing the buyer paid for. Razorpay test mode only."
        ),
        lifespan=lifespan,
    )
    api.state.countersign = app
    api.state.limiter = RateLimiter()

    for module in (system, store, buyer, console):
        api.include_router(module.router)
    api.mount("/mcp", mcp_app)
    if app.simulator is not None:
        _wire_simulator(api, app)

    _add_errors(api)
    api.middleware("http")(_guard)
    api.add_middleware(
        CORSMiddleware,
        allow_origins=[app.settings.web_url],
        allow_methods=["GET", "POST"],
        allow_headers=["Authorization", "Content-Type"],
        expose_headers=["X-Content-SHA256", "Retry-After", "Content-Disposition"],
        max_age=600,
    )
    return api


def _wire_simulator(api: FastAPI, app: App) -> None:
    """The browser pays the simulator here, and the simulator's webhooks come back in-process."""
    assert app.simulator is not None
    api.include_router(app.simulator.checkout, prefix="/sim/razorpay", tags=["Razorpay simulator"])

    async def deliver(body: bytes, signature: str, event_id: str) -> None:
        try:
            await webhooks.receive(app, body, signature, event_id)
        except (SQLAlchemyError, OSError) as exc:
            logger.warning("simulated webhook not stored (%s)", type(exc).__name__)

    app.simulator.webhook_sink = deliver


def _allowed_hosts(settings: Settings) -> list[str]:
    host = settings.api_url.split("//", 1)[-1].split("/", 1)[0]
    return [host, f"{host.split(':', 1)[0]}:*"]


async def _guard(request: Request, call_next: Callable[[Request], Awaitable[Response]]) -> Response:
    """Size limit, trace and security headers for every response."""
    size = request.headers.get("content-length", "0")
    path = request.url.path
    ceiling = (
        MAX_UPLOAD if path.startswith("/v1/console/cases/") and path.endswith("/fix") else MAX_BODY
    )
    if "transfer-encoding" in request.headers:
        response: Response = JSONResponse({"detail": "Send a Content-Length header"}, 411)
    elif not size.isdigit() or int(size) > ceiling:
        response = JSONResponse({"detail": "The request is too large"}, 413)
    elif path.startswith("/mcp") and _agent_name(request) is None:
        response = JSONResponse(
            {"detail": "Send an agent key: Authorization: Bearer <key>"},
            401,
            {"WWW-Authenticate": 'Bearer realm="countersign-mcp"'},
        )
    elif path.startswith("/mcp") and (wait := _agent_wait(request)):
        response = JSONResponse(
            {"detail": "Too many requests. Try again soon."}, 429, {"Retry-After": str(wait)}
        )
    elif request.method == "POST" and path.startswith(TRACED):
        route = "/".join(path.split("/")[:3])
        with tracer.start_as_current_span(
            f"{request.method} {route}", context=extract(request.headers)
        ) as span:
            response = await call_next(request)
            span.set_attribute("http.status_code", response.status_code)
    else:
        response = await call_next(request)
    response.headers.update(SECURITY_HEADERS)
    return response


def _agent_name(request: Request) -> str | None:
    """Agents identify themselves with a key from COUNTERSIGN_AGENT_KEYS."""
    app: App = request.app.state.countersign
    return agent_for_key(app, request.headers.get("authorization"))


def _agent_wait(request: Request) -> int:
    app: App = request.app.state.countersign
    return wait_for(request, "agent", per_minute=app.settings.agent_calls_per_minute)


def _add_errors(api: FastAPI) -> None:
    async def checkout_error(_: Request, exc: Exception) -> JSONResponse:
        assert isinstance(exc, checkout.CheckoutError)
        return JSONResponse({"detail": exc.message, "code": exc.code}, exc.status)

    async def rejected(_: Request, exc: Exception) -> JSONResponse:
        assert isinstance(exc, RazorpayRejected)
        return JSONResponse({"detail": f"Razorpay refused: {exc}", "code": exc.code}, 402)

    async def idempotency(_: Request, exc: Exception) -> JSONResponse:
        assert isinstance(exc, IdempotencyError)
        return JSONResponse({"detail": exc.message, "code": exc.code}, exc.status)

    async def invalid(_: Request, exc: Exception) -> JSONResponse:
        assert isinstance(exc, RequestValidationError)
        first = exc.errors()[0]
        path = [str(part) for part in first["loc"] if part != "body"]
        return JSONResponse({"detail": f"{'.'.join(path)}: {first['msg']}"}, 422)

    async def http_error(_: Request, exc: Exception) -> JSONResponse:
        assert isinstance(exc, HTTPException)
        return JSONResponse({"detail": exc.detail}, exc.status_code, exc.headers)

    async def unavailable(_: Request, exc: Exception) -> JSONResponse:
        logger.warning("request failed (%s)", type(exc).__name__)
        return JSONResponse(
            {"detail": "This is busy right now. Try again."}, 503, {"Retry-After": "2"}
        )

    api.add_exception_handler(checkout.CheckoutError, checkout_error)
    api.add_exception_handler(RazorpayRejected, rejected)
    api.add_exception_handler(IdempotencyError, idempotency)
    api.add_exception_handler(RequestValidationError, invalid)
    api.add_exception_handler(HTTPException, http_error)
    for kind in _ERRORS:
        api.add_exception_handler(kind, unavailable)


def app_from_environment() -> FastAPI:
    logging.basicConfig(level=os.environ.get("LOG_LEVEL", "INFO"))
    settings = Settings()
    sessions = build_sessions(build_engine(settings.database_url))
    return create_api(build_app(settings, sessions), spans=telemetry.configure("countersign-api"))
