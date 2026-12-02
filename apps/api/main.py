"""The HTTP service: agent protocols, the buyer's pages, the console and webhooks."""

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

from apps.api.idempotency import IdempotencyError
from apps.api.limits import ProofOfWork, RateLimiter, wait_for
from apps.api.mcp_server import build_mcp, mount_path
from apps.api.routers import acp, buyer, console, demo, public, shop, system
from apps.worker.main import run_worker
from packages.application import checkout, consent, telemetry
from packages.application.app import App, build_app
from packages.application.jobs import build_handlers
from packages.settings import Settings
from packages.storage.database import build_engine, build_sessions
from packages.stripe_adapter.gateway import StripeTransient

logger = logging.getLogger(__name__)
tracer = trace.get_tracer(__name__)

MAX_BODY = 1_048_576
SECURITY_HEADERS = {
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",
    "Referrer-Policy": "no-referrer",
    "Strict-Transport-Security": "max-age=31536000; includeSubDomains",
    "Cross-Origin-Resource-Policy": "cross-origin",
}
TRACED = ("/acp", "/mcp", "/v1/checkouts", "/v1/buyer", "/v1/agent-requests", "/webhooks")
AGENT_PATHS = ("/acp", "/mcp")
_ERRORS = (SQLAlchemyError, OSError, TimeoutError, StripeTransient)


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
                    run_worker(app.sessions, build_handlers(app), app.now, stop)
                )
            yield
            stop.set()
            if worker is not None:
                await worker

    api = FastAPI(
        title="Countersign API",
        version="1.0.0",
        description="Signed proof of what AI agents buy. Stripe test mode only.",
        lifespan=lifespan,
    )
    api.state.countersign = app
    api.state.limiter = RateLimiter()
    api.state.proof_of_work = ProofOfWork()
    api.state.open_streams = 0
    api.state.shopper = demo.build_shopper(app)

    for module in (system, public, shop, buyer, console, demo, acp):
        api.include_router(module.router)
    api.mount("/mcp", mcp_app)

    _add_errors(api)
    api.middleware("http")(_guard)
    api.add_middleware(
        CORSMiddleware,
        allow_origins=[app.settings.web_url],
        allow_methods=["GET", "POST"],
        allow_headers=["Authorization", "Content-Type"],
        expose_headers=["X-Content-SHA256", "Retry-After"],
        max_age=600,
    )
    return api


def _allowed_hosts(settings: Settings) -> list[str]:
    host = settings.api_url.split("//", 1)[-1].split("/", 1)[0]
    return [host, f"{host.split(':', 1)[0]}:*"]


async def _guard(request: Request, call_next: Callable[[Request], Awaitable[Response]]) -> Response:
    """Size limit, trace, request id and security headers for every response."""
    request_id = acp.request_id()
    size = request.headers.get("content-length", "0")
    if "transfer-encoding" in request.headers:
        # Without a declared size the limit below could not be enforced.
        response: Response = JSONResponse({"detail": "Send a Content-Length header"}, 411)
    elif not size.isdigit() or int(size) > MAX_BODY:
        response = JSONResponse({"detail": "The request is too large"}, 413)
    elif request.url.path.startswith(AGENT_PATHS) and (wait := _agent_wait(request)):
        message = "Too many requests. Try again soon."
        body = (
            acp.error_body(429, "rate_limited", message)
            if _is_acp(request)
            else {"detail": message}
        )
        response = JSONResponse(body, 429, {"Retry-After": str(wait)})
    elif request.method == "POST" and request.url.path.startswith(TRACED):
        route = "/".join(request.url.path.split("/")[:3])
        with tracer.start_as_current_span(
            f"{request.method} {route}", context=extract(request.headers)
        ) as span:
            response = await call_next(request)
            span.set_attribute("http.status_code", response.status_code)
    else:
        response = await call_next(request)
    response.headers.update(SECURITY_HEADERS)
    response.headers["Request-Id"] = request_id
    return response


def _agent_wait(request: Request) -> int:
    app: App = request.app.state.countersign
    return wait_for(request, "agent", per_minute=app.settings.agent_calls_per_minute)


def _is_acp(request: Request) -> bool:
    return request.url.path.startswith("/acp/")


def _add_errors(api: FastAPI) -> None:
    async def checkout_error(request: Request, exc: Exception) -> JSONResponse:
        assert isinstance(exc, checkout.CheckoutError)
        if _is_acp(request):
            return acp.handle_error(exc)
        return JSONResponse({"detail": exc.message, "code": exc.code}, exc.status)

    async def consent_error(_: Request, exc: Exception) -> JSONResponse:
        return JSONResponse({"detail": str(exc)}, 409)

    async def protocol_error(_: Request, exc: Exception) -> JSONResponse:
        return acp.handle_error(exc)

    async def invalid(request: Request, exc: Exception) -> JSONResponse:
        assert isinstance(exc, RequestValidationError)
        first = exc.errors()[0]
        path = [str(part) for part in first["loc"] if part != "body"]
        message = str(first["msg"])
        if _is_acp(request):
            param = "$" + "".join(f"[{p}]" if p.isdigit() else f".{p}" for p in path)
            return JSONResponse(acp.error_body(400, "invalid", message, param), 400)
        return JSONResponse({"detail": f"{'.'.join(path)}: {message}"}, 422)

    async def http_error(request: Request, exc: Exception) -> JSONResponse:
        assert isinstance(exc, HTTPException)
        if _is_acp(request):
            code = {404: "not_found", 405: "method_not_allowed"}.get(exc.status_code, "invalid")
            body = acp.error_body(exc.status_code, code, str(exc.detail))
            return JSONResponse(body, exc.status_code, exc.headers)
        return JSONResponse({"detail": exc.detail}, exc.status_code, exc.headers)

    async def unavailable(request: Request, exc: Exception) -> JSONResponse:
        logger.warning("request failed (%s)", type(exc).__name__)
        if _is_acp(request):
            return acp.handle_error(exc)
        return JSONResponse(
            {"detail": "This is busy right now. Try again."}, 503, {"Retry-After": "2"}
        )

    api.add_exception_handler(checkout.CheckoutError, checkout_error)
    api.add_exception_handler(consent.ConsentError, consent_error)
    api.add_exception_handler(acp.AcpError, protocol_error)
    api.add_exception_handler(IdempotencyError, protocol_error)
    api.add_exception_handler(RequestValidationError, invalid)
    api.add_exception_handler(HTTPException, http_error)
    for kind in _ERRORS:
        api.add_exception_handler(kind, unavailable)


def app_from_environment() -> FastAPI:
    logging.basicConfig(level=os.environ.get("LOG_LEVEL", "INFO"))
    settings = Settings()
    sessions = build_sessions(build_engine(settings.database_url))
    return create_api(build_app(settings, sessions), spans=telemetry.configure("countersign-api"))
