# Gate 0 setup and verification

Use the separate API and worker containers locally. The default Render Blueprint runs the worker within the free API service to test the same database path without paid compute. When Render spins down the free service, it pauses the embedded worker. A separately deployed Render background worker starts at $7 per month. An always-on API on the smallest paid plan adds another $7 per month. Verify costs and obtain approval before enabling either paid instance. [Render free service behavior](https://render.com/docs/free) · [Render compute plans](https://render.com/docs/compute-plans) · [Render pricing](https://render.com/pricing)

## Complete setup before publishing

The four official Anthropic design skills and the ACP release files are present as Git object hash-verified snapshots with source revisions, licenses and notices. The community pack must still be cloned using the requested command. Review its instructions and license before copying it to `.claude/skills/`. Review [DESIGN.md](DESIGN.md) after installation and before implementing UI components. The Next.js endpoint returns JSON for the smoke test.

```sh
git clone --depth 1 https://github.com/Peiiii/skild.git /tmp/skild
```

Copy `/tmp/skild/skillsets/claude-design-pack/` to `.claude/skills/claude-design-pack/` if the license permits redistribution. Record its source commit and applicable licenses.

ACP checkout version 2026-04-17 has an upstream OpenAPI document for create, retrieve, update, complete and cancel. Record the upstream commit when generating models. Official UCP documentation publishes 2026-08-25 as the current profile version. Its service and payment-handler registries are required. The current AP2 specification describes an authorization chain with a proof-of-possession binding for a closed mandate. Check the concrete credential format and trust policy before implementation. [ACP OpenAPI](https://github.com/agentic-commerce-protocol/agentic-commerce-protocol/blob/main/spec/2026-04-17/openapi/openapi.agentic_checkout.yaml) · [UCP overview](https://ucp.dev/latest/specification/overview/) · [AP2 authorization](https://ap2-protocol.org/ap2/agent_authorization/)

Generate the Python and pnpm lockfiles with registry access. Switch CI, Docker and Vercel to locked installs in the same change and verify both build targets:

```sh
uv lock
uv sync --locked
pnpm install --no-frozen-lockfile
make check
pnpm check:web
pnpm build:web
```

## Deploy after approval and green CI

1. **GitHub.** Push the initial commits to `rahulgunwanistudy-2005/CounterSign`. On the Actions tab, wait for both `backend` and `web` checks on the exact revision to pass.
2. **Supabase.** Use a dedicated CounterSign Postgres project. Open **Connect** and use a session-mode pooler URI on port 5432 for an IPv4-only host. URL-encode the password and use TLS with certificate verification. Download and install Supabase's CA certificate if the client trust store needs it. Configure the URI using Render's secret settings as `DATABASE_URL`. Keep the database connection private. [Supabase connection options](https://supabase.com/docs/guides/database/connecting-to-postgres) · [Supabase SSL enforcement](https://supabase.com/docs/guides/platform/ssl-enforcement)
3. **Render.** In the approved workspace, choose **New → Blueprint**, attach the GitHub repo and use the root `render.yaml`. The first startup applies the migration and seeds the worker probe. Check the public API at `/health` and `/ready`. A separate paid worker, if approved, runs the same Dockerfile with command `python -m apps.worker.main`, its own `DATABASE_URL` and the API's database bootstrap completed. Set `RUN_EMBEDDED_WORKER=0` on the API for that topology. [Render deploys](https://render.com/docs/deploys) · [Render background workers](https://render.com/docs/background-workers)
4. **Vercel.** Import the same GitHub repo. Select the Next.js preset, set the root directory to `apps/web`, allow access to files outside the root for the pnpm workspace and choose Node.js 22. Until the lockfile is committed, set the install command to `pnpm install --no-frozen-lockfile`. If deploying with the CLI, link the project using `vercel link` from the repository root, then run `vercel deploy --prod` after verifying CI. [Vercel monorepos](https://vercel.com/docs/monorepos)
5. **Verification.** Check that the hosted web route returns the expected JSON, the API health route returns HTTP 200, and readiness returns `{"status":"ready","worker_probe":"processed"}`. Check Render logs for `Worker probe processed`. The third host is a private database and its successful check is the API readiness and worker result.

Stripe test, Gemini and optional Resend secrets are needed for later gates. Add them directly in the server host's secret settings. Keep the Stripe webhook secret pending until an HTTPS endpoint exists.

## Test the database path

Use a fresh disposable Postgres database with its connection in `DATABASE_URL`. Run:

```sh
uv run alembic upgrade head
COUNTERSIGN_TEST_DATABASE_URL="$DATABASE_URL" make check
```

The test enqueues the same probe concurrently, then checks that only one worker completes it and that reseeding preserves completion. On a seeded development database, exercise the running API and worker using `make dev` instead.

## Verification in this workspace

- Ruff lint, Ruff formatting, Python bytecode compilation, manifest parsing and Docker Compose configuration validation passed. The Next.js route handler returned the expected JSON when invoked directly with Node.js.
- Package registries were unreachable. Runtime Python tests, mypy, the full Next.js build and dependency lockfiles remain unverified. Docker socket access and Postgres shared-memory initialization were also blocked.
- GitHub clone attempts failed on DNS. The local copies of the official skills and ACP files were verified against their upstream Git blob hashes. The community pack clone remains pending.
- The checkout's Git metadata is read-only. There are no local commits or public changes from this session. Hosted CI, deployment and smoke checks are pending.
