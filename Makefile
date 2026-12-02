.PHONY: setup keygen dev demo lint types test check web e2e evals

setup:            ## Install everything from the lockfiles
	uv sync --locked
	pnpm install --frozen-lockfile

keygen:           ## Print a new master seed for a deployment
	@uv run -q python -c "import base64, secrets; print(base64.urlsafe_b64encode(secrets.token_bytes(32)).rstrip(b'=').decode())"

dev:              ## Database setup, Stripe simulator, API, worker and website
	uv run python -m tools.dev

demo:             ## Buy, deliver, dispute and respond, in a real browser
	pnpm --filter @countersign/web exec playwright test e2e/demo.spec.ts --headed --workers=1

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
