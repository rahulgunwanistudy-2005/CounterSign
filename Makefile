.PHONY: setup lint types test check dev demo

setup:
	uv sync

lint:
	uv run ruff check .
	uv run ruff format --check .

types:
	uv run mypy

test:
	uv run python -m pytest

check: lint types test

dev:
	docker compose up --build

demo:
	docker compose exec -T api python -m infra.seed
