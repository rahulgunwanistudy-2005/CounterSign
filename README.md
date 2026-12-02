# CounterSign

CounterSign is being built to record buyer consent and file delivery for agent-led digital sales, automatically compile dispute evidence and calculate proof-based payout holds.

CounterSign is built for creator commerce platforms like Zyrelyx and is unaffiliated with Zyrelyx.

## Current build

The Gate 0 scaffold includes an API liveness check, a database readiness check, an idempotent worker probe and a Next.js server endpoint. Public URLs, commerce features, evaluations and demo video are pending.

| Local endpoint | Expected response |
| --- | --- |
| `http://localhost:3000/` | Next.js service status |
| `http://localhost:8000/health` | FastAPI process status |
| `http://localhost:8000/ready` | Database schema available and worker probe state |

## Run locally

Install Docker with Compose, then run `make dev`. After the services start, request the endpoints above. The worker should move the probe to `processed`. Use `make demo` to seed the probe again. Seeding preserves an existing completed probe.

For Python development, install Python 3.12 and uv. Run `make setup` and `make check`. For web development, use Node.js 22 and pnpm. See [deployment and verification](docs/DEPLOYMENT.md) for database test setup, host configuration and current verification results.

## Architecture

A FastAPI service and a polling worker share a Postgres database. The worker locks one pending probe at a time and records completion in the same transaction. Future checkout state, signed ledger entries and queued work will also share a transaction. Read the [architecture decision](docs/adr/0001-modular-monolith-and-durable-queue.md) and [design direction](docs/DESIGN.md).

## Credits

The scaffold uses [FastAPI](https://fastapi.tiangolo.com/), [Pydantic](https://docs.pydantic.dev/), [Uvicorn](https://www.uvicorn.org/), [SQLAlchemy](https://www.sqlalchemy.org/), [asyncpg](https://github.com/MagicStack/asyncpg), [Alembic](https://alembic.sqlalchemy.org/), [PostgreSQL](https://www.postgresql.org/), [uv](https://docs.astral.sh/uv/), [ruff](https://docs.astral.sh/ruff/), [mypy](https://mypy-lang.org/), [pytest](https://docs.pytest.org/), [HTTPX](https://www.python-httpx.org/), [Next.js](https://nextjs.org/), [React](https://react.dev/), [TypeScript](https://www.typescriptlang.org/), [ESLint](https://eslint.org/), [pnpm](https://pnpm.io/) and [Docker Compose](https://docs.docker.com/compose/). The workflow uses GitHub Actions with Checkout, Setup Python, Setup Node, Setup uv and Setup pnpm.

The official frontend-design, theme-factory, brand-guidelines and webapp-testing skills are vendored under Apache 2.0 with their licenses and notices. The community design pack install is pending. [Anthropic Skills source revision](https://github.com/anthropics/skills/tree/6e83444ffacecd38b93d1be8381967de84a427f6/skills) · [Peiiii Skild design pack](https://github.com/Peiiii/skild)

Protocol implementation will use the vendored [ACP 2026-04-17 spec](packages/protocols/specs/acp/UPSTREAM.md) and the published [UCP](https://ucp.dev/) and [AP2](https://ap2-protocol.org/) specifications.
