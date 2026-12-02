"""How many agent requests does one API process handle? Uses k6 against a local server."""

import asyncio
import json
import os
import subprocess
import sys
import tempfile
import urllib.request
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any

from evals.report import save
from evals.world import open_world

SCRIPTS = Path(__file__).parent / "k6"
PORT = 8177
API = f"http://localhost:{PORT}"
USERS = 10
DURATION = "20s"


@asynccontextmanager
async def serve(database: str, stripe: str) -> AsyncIterator[None]:
    env = os.environ | {
        "DATABASE_URL": database,
        "STRIPE_API_BASE": stripe,
        "COUNTERSIGN_API_URL": API,
        "COUNTERSIGN_DEMO_MODE": "true",
        "COUNTERSIGN_EMBEDDED_WORKER": "false",
        # The limit protects the public demo. Here we measure the code behind it.
        "COUNTERSIGN_AGENT_CALLS_PER_MINUTE": "1000000",
        "LOG_LEVEL": "ERROR",
    }
    command = ["uvicorn", "apps.api.main:app_from_environment", "--factory"]
    server = subprocess.Popen(
        [sys.executable, "-m", *command, "--port", str(PORT), "--log-level", "error"], env=env
    )
    try:
        for _ in range(100):
            await asyncio.sleep(0.2)
            try:
                await asyncio.to_thread(urllib.request.urlopen, f"{API}/ready")
                break
            except OSError:
                continue
        yield
    finally:
        server.terminate()
        server.wait()


async def k6(script: str) -> dict[str, Any]:
    with tempfile.TemporaryDirectory() as folder:
        out = Path(folder) / "summary.json"
        process = await asyncio.create_subprocess_exec(
            "k6", "run", "--quiet", f"--summary-export={out}",
            "-e", f"API={API}", "-e", f"VUS={USERS}", "-e", f"DURATION={DURATION}",
            str(SCRIPTS / f"{script}.js"),
            stdout=subprocess.DEVNULL,
        )  # fmt: skip
        await process.wait()
        metrics = json.loads(out.read_text())["metrics"]
    time = metrics["http_req_duration"]
    return {
        "requests": metrics["http_reqs"]["count"],
        "requests_per_second": round(metrics["http_reqs"]["rate"], 1),
        "p50_ms": round(time["med"], 1),
        "p95_ms": round(time["p(95)"], 1),
        "slowest_ms": round(time["max"], 1),
        "checks_passed": metrics["checks"]["passes"],
        "checks_failed": metrics["checks"]["fails"],
    }


async def run() -> None:
    async with open_world() as world:
        stripe = world.stripe.base
        database = world.app.sessions.kw["bind"].url.render_as_string(hide_password=False)
        async with serve(database.replace("+asyncpg", ""), stripe):
            checkout, mcp = await k6("checkout"), await k6("mcp")
    save(
        "load",
        f"One API process and a local Stripe simulator on one laptop, {USERS} agents at once, "
        f"{DURATION} each. This is not the hosted tier.",
        {"acp_checkout": checkout, "mcp_search": mcp},
    )
