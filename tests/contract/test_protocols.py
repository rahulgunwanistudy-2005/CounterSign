"""Check our answers against the official protocol files, not against our own models."""

import asyncio
import json
import socket
import threading
import time
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import httpx
import hypothesis
import pytest
import schemathesis
import uvicorn
import yaml
from fastapi.testclient import TestClient
from hypothesis import HealthCheck
from schemathesis.checks import load_all_checks

from apps.api.main import create_api
from infra.seed.__main__ import seed
from packages.application.app import build_app
from packages.protocols import ucp
from packages.settings import Settings
from packages.storage.database import build_engine, build_sessions
from tests.support.world import TEST_DATABASE

pytestmark = pytest.mark.contract
SPECS = Path("packages/protocols/specs")
ACP_FILE = SPECS / "acp/2026-04-17/openapi/openapi.agentic_checkout.yaml"
HEADERS = {
    "Authorization": "Bearer demo-agent-key",
    "API-Version": "2026-04-17",
}
load_all_checks()
schema = schemathesis.openapi.from_path(ACP_FILE)


@pytest.fixture(scope="module")
def live_api() -> Iterator[str]:
    settings = Settings(
        _env_file=None,
        environment="test",
        DATABASE_URL=TEST_DATABASE,
        agent_calls_per_minute=100_000,
    )
    asyncio.run(_seed())
    app = build_app(settings, build_sessions(build_engine(TEST_DATABASE)))
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        port = probe.getsockname()[1]
    server = uvicorn.Server(uvicorn.Config(create_api(app), port=port, log_level="error"))
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    while not server.started:
        time.sleep(0.05)
    yield f"http://127.0.0.1:{port}/acp"
    server.should_exit = True
    thread.join()


async def _seed() -> None:
    engine = build_engine(TEST_DATABASE)
    await seed(build_sessions(engine), simulated=True)
    await engine.dispose()


def test_a_real_session_follows_the_official_schema(live_api: str) -> None:
    body = {
        "line_items": [{"id": "pr_exam_planner"}],
        "currency": "usd",
        "capabilities": {},
        "buyer": {"email": "buyer@example.com"},
    }
    with httpx.Client(base_url=live_api, headers=HEADERS) as client:
        created = client.post(
            "/checkout_sessions", json=body, headers={"Idempotency-Key": f"k{time.monotonic_ns()}"}
        )
        session = f"/checkout_sessions/{created.json()['id']}"
        read = client.get(session)
        canceled = client.post(
            f"{session}/cancel", json={}, headers={"Idempotency-Key": f"k{time.monotonic_ns()}"}
        )
    one = "/checkout_sessions/{checkout_session_id}"
    schema["/checkout_sessions"]["POST"].validate_response(created)
    schema[one]["GET"].validate_response(read)
    schema[f"{one}/cancel"]["POST"].validate_response(canceled)
    assert [created.status_code, read.status_code, canceled.status_code] == [201, 200, 200]


@schema.parametrize()
@hypothesis.settings(
    max_examples=40,
    deadline=None,
    derandomize=True,
    suppress_health_check=list(HealthCheck),
)
def test_acp_answers_follow_the_official_schema(case: Any, live_api: str) -> None:
    from schemathesis.checks import not_a_server_error
    from schemathesis.specs.openapi.checks import (
        content_type_conformance,
        response_schema_conformance,
    )

    case.headers = {
        **{name: value for name, value in (case.headers or {}).items() if value.isascii()},
        **HEADERS,
    }
    if case.method == "POST":
        case.headers["Idempotency-Key"] = f"fuzz-{time.monotonic_ns()}"
    response = case.call(base_url=live_api)
    case.validate_response(
        response,
        checks=[not_a_server_error, content_type_conformance, response_schema_conformance],
    )


def test_the_acp_operations_we_serve_are_the_ones_in_the_spec() -> None:
    spec = yaml.safe_load(ACP_FILE.read_text())
    expected = {
        (path, method)
        for path, item in spec["paths"].items()
        for method in item
        if method in {"get", "post", "put", "delete", "patch"}
    }
    settings = Settings(_env_file=None, environment="test")
    api = create_api(build_app(settings, build_sessions(build_engine(TEST_DATABASE))))
    ours = {
        (path.removeprefix("/acp").replace("{session_id}", "{checkout_session_id}"), method)
        for path, item in api.openapi()["paths"].items()
        if path.startswith("/acp")
        for method in item
    }
    assert ours == expected


def test_the_ucp_profile_matches_the_official_schema() -> None:
    from jsonschema import Draft202012Validator
    from referencing import Registry, Resource

    files = [json.loads(path.read_text()) for path in (SPECS / "ucp").rglob("*.json")]
    registry: Registry[Any] = Registry().with_resources(
        [(item["$id"], Resource.from_contents(item)) for item in files]
    )
    root = next(item for item in files if item["$id"].endswith("/profile.json"))
    target = {"$ref": f"{root['$id']}#/$defs/business_schema"}
    profile = ucp.business_profile(Settings(_env_file=None, environment="test"))
    errors = list(Draft202012Validator(target, registry=registry).iter_errors(profile))
    assert not errors, [error.message for error in errors]


def test_discovery_is_served_where_agents_look() -> None:
    settings = Settings(_env_file=None, environment="test")
    api = create_api(build_app(settings, build_sessions(build_engine(TEST_DATABASE))))
    client = TestClient(api, base_url="http://localhost:8000")
    assert client.get("/.well-known/ucp").json()["ucp"]["version"] == ucp.UCP_VERSION
    assert client.get("/.well-known/countersign-keys.json").json()["keys"]
