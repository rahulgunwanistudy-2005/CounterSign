# 0001. Keep state changes and jobs in one database

**Status** Accepted for Gate 0.

Use one Python codebase with a FastAPI process and a worker process. Both use the same Postgres database. Business state, ledger events and outbox rows will share a transaction so a paid order and its next action commit together. The worker reads ready jobs with `FOR UPDATE SKIP LOCKED` so two workers can avoid claiming the same job. Later jobs that call Stripe must use a stable provider idempotency key across retries because a database transaction cannot atomically commit an external API call.

Gate 0 proves this connection with a durable, idempotent database-only probe. A dedicated Render worker is the target for continuous processing. Render's free web service can run the same worker loop in-process for Gate 0, where cold starts and paused processing are acceptable. Keep the two options under one runtime configuration so the paid worker can be enabled without changing queue semantics.
