.PHONY: setup keygen dev demo lint types test check web e2e evals

setup:            ## Install everything from the lockfiles
	uv sync --locked
	pnpm install --frozen-lockfile

keygen:           ## Print a new master seed and agent key for a deployment
	@uv run -q python -m tools.keygen

dev:              ## Database setup, seed, API with worker and Razorpay simulator, website
	uv run python -m tools.dev

demo:             ## Buy, report a short file, watch the refund, in a real browser
	pnpm --filter @countersign/web exec playwright test e2e/flow.spec.ts --headed --workers=1

lint:
	uv run ruff check .
	uv run ruff format --check .
	uv run lint-imports

types:
	uv run mypy

test:
	uv run python -m pytest

web:              ## Format, types, lint, unit tests and build of the website
	pnpm check:web
	pnpm build:web

check: lint types test web

e2e:              ## Browser tests. Starts what is not already running
	pnpm e2e

evals:            ## Measure everything and rewrite evals/RESULTS.md
	uv run python -m evals
