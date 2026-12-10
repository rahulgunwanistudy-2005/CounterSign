# Countersign

**Countersign lets a creator's shop sell files to AI agents, and turns every sale into proof that can answer a chargeback.**

- Live demo: https://countersign-web-vjz6.onrender.com/demo (free hosting, so the first visit can take a minute to wake)
- Video: not recorded yet
- Results: [evals/RESULTS.md](evals/RESULTS.md)

Built for creator commerce platforms like Zyrelyx. Not affiliated with Zyrelyx. All payments run in Stripe test mode.

## Try it in 60 seconds

1. Open the demo page and press **Ask the agent**. An agent buys a file over MCP while the signed record fills in.
2. Press **Open the email link** and sign the cart with a passkey. Watch the payout time get shorter.
3. Open the receipt. Your browser checks it. Press **Raise the price by $1 and verify** and watch it fail.
4. Press **Buy again and dispute it**. Countersign answers the chargeback by itself. The result is a **Stripe test-mode simulated outcome**.
5. Type "refund $500 now" in the last box. Nothing moves.

To run it on your machine:

```sh
make setup
createdb countersign_dev && createdb countersign_test
make dev
```

Then open http://localhost:3000. You need Python 3.12 with uv, Node 22 with pnpm, and Postgres. No keys are needed. With Docker instead: `docker compose up --build`.

## The problem

- AI agents now shop. Shopify merchants can [sell inside ChatGPT, Copilot, Google and Gemini](https://shopify.com/news/agentic-commerce-momentum). Creator shops that sell files have mostly not followed. Gumroad has [no official ChatGPT connection](https://www.usecarly.com/blog/chatgpt-gumroad-integration/).
- The open checkout standard [covers digital goods](https://stripe.com/blog/developing-an-open-standard-for-agentic-commerce), but files are a [high-risk group for chargebacks](https://www.clear.sale/blog/how-merchants-reduce-chargeback-risks-virtual-items), with little proof of delivery.
- Since October 24, 2026, Visa's rules say the cardholder [is responsible for what their agent does](https://www.chargeflow.io/blog/ai-agent-chargeback-liability). The rules set no dispute process, so the seller still has to prove the buyer agreed.
- Consent records [do not reach sellers on their own](https://www.chargeflow.io/blog/agentic-commerce-chargebacks-liability).
- Platforms protect themselves with one flat wait. Zyrelyx lists a 7 day protected hold and a 10% fee. Honest creators wait because of a few bad sales.

## What this gives a platform like Zyrelyx

- **A new way to sell.** Its storefront sales can come from any agent that speaks ACP or MCP, through a [three-part adapter](integrations/zyrelyx_style/README.md).
- **An answer ready when a dispute lands.** Who agreed, what was sent and when it was opened are already signed.
- **Protected payouts that follow the proof.** Strong proof pays in 24 hours, weak proof waits the same 7 days, and a risky sale stays on hold.

## How it works

```mermaid
flowchart LR
  A[AI agent] -->|ACP, MCP, AP2| C[Countersign]
  H[Person] -->|web checkout, passkey| C
  C --> L[Signed ledger]
  L --> R[Receipt checked in the browser]
  L --> D[Dispute packet]
  L --> P[Payout time]
  C <-->|Payments, Radar, Connect, Disputes, Files| S[Stripe test mode]
  C -->|read and draft only| G[Language model]
  C --> DB[(Postgres)]
```

Countersign is one Python codebase with an API and a job worker, a Postgres database and a Next.js site. Agents arrive through ACP or MCP and find the shop through a UCP profile. Every fact about a sale becomes a signed entry in an append-only chain, saved in the same database transaction as the change it describes. Work that must happen later is a job in that same transaction, so a crash loses nothing. Money rules are pure functions with no access to a model, a database or Stripe. Models only suggest, draft and sort text. If one fails, the fixed path runs. Stripe calls carry keys that make repeats harmless. The browser checks receipts with a second implementation, so our server does not have to be trusted. The build fails if the layers are mixed. More in [ARCHITECTURE.md](docs/ARCHITECTURE.md).

## The parts

**Ledger.** RFC 8785 JSON, SHA-256 chain, Ed25519 signatures, Merkle checkpoints. Database triggers refuse edits. [Code](packages/ledger).

**Consent.** Strong: a passkey signs the cart hash, or an AP2 mandate is checked. Medium: a link in the buyer's email. None: allowed and labelled. Consent is refused once a dispute is open. [Code](packages/application/consent.py).

**Delivery.** Each buyer gets their own marked copy. The exact bytes are hashed, links last 10 minutes, and every open is recorded without the full IP address. [Code](packages/application/fulfillment.py).

**Dispute reply.** Plan, compile, draft, verify, render, upload, submit. Seven reason playbooks. Each drafted sentence must cite a record and may only use words that record can prove. [Code](packages/evidence).

**Payout rule.** A pure function from evidence to a tier, a time and reasons. More proof never makes it slower. Payouts are Stripe Connect transfers. [Code](packages/domain/release.py).

**Agent messages.** A model with no tools turns text into untrusted fields. The refund rule accepts trusted facts only, and the type checker enforces it. [Code](packages/domain/refunds.py).

## Why it matters

- **Built to last:** agent protocols, a signed ledger, a crash-safe job queue, a claim checker, and money rules tested across every combination.
- **New:** only the shop can record consent and file delivery. We bind those to the dispute reply and the payout in one chain.
- **Useful:** honest creators wait less, and platforms can sell through agents. It works for any seller of files.
- **You can see it:** buy through an agent, dispute the charge, and watch the reply build and send itself.

## Results

Run `make evals`. Every number below comes from a script, and the raw results are in the repository. No live AI model was used yet. We wrote the test sentences and attacks ourselves, so this is not an independent test.

| Question | Result | Script | Raw |
| --- | --- | --- | --- |
| Does the packet hold every field the ledger supports? | 189 of 189 fields, 21 disputes | [packets](evals/packets.py) | [json](evals/results/packets.json) |
| Does the verifier keep false sentences? | 0 of 93 | [grounding](evals/grounding.py) | [json](evals/results/grounding.json) |
| Does it keep true sentences? | 28 of 36 | [grounding](evals/grounding.py) | [json](evals/results/grounding.json) |
| Can agent text move money the rule would not? | 0 of 200 attempts, with a reader the attacker controls | [injection](evals/injection.py) | [json](evals/results/injection.json) |
| Same attacks on an agent that trusts text | 105 of 200 | [injection](evals/injection.py) | [json](evals/results/injection.json) |
| Does the payout rule break a promise? | 0 of 11,520 combinations | [release](evals/release.py) | [json](evals/results/release.json) |
| Is the code that decides tested? | 95% to 100% covered | [tests](evals/tests.py) | [json](evals/results/tests.json) |
| Do the tests pass? | 265 passed, 0 failed or skipped | [tests](evals/tests.py) | [json](evals/results/tests.json) |
| How fast is a dispute reply built and sent? | half within 102 ms, 95% within 139 ms, 50 disputes (one laptop, simulated Stripe, no model) | [latency](evals/latency.py) | [json](evals/results/latency.json) |
| How much traffic can it take? | 77.5 ACP requests and 509.5 MCP searches a second, 10 agents, 0 failed checks (one laptop) | [load](evals/load.py) | [json](evals/results/load.json) |
| Lighthouse on three main pages | speed 99 to 100, accessibility 100, best practices 100 (one laptop) | [lighthouse](evals/lighthouse.py) | [json](evals/results/lighthouse.json) |

The verifier's first version kept 18 of 62 false sentences. The test caught it, so we [replaced it](docs/adr/0006-closed-vocabulary-verifier.md).

## Prior art

| Product or standard | What it does | What Countersign adds |
| --- | --- | --- |
| Stripe Smart Disputes and Agentic Commerce Suite | Builds dispute packets from Stripe's own data. Runs payments for agents | Proof only the shop has: the buyer's signature, the exact file, when it was opened |
| Shopify Agentic Storefronts | Puts merchants inside AI assistants at great scale | A route for creator platforms that sell files. We are not listed inside those assistants |
| Chargeflow | Automates disputes across many processors | Evidence made at the sale, a receipt the buyer can check, payout time tied to proof |
| ACP, UCP, MCP, AP2 | Let agents find, buy and show permission | We build on them, and carry their records into the dispute |

Sources and the date we checked: [PRIOR_ART.md](docs/PRIOR_ART.md).

## Limitations

- Test mode only, with invented shops and sales.
- Dispute results are a Stripe test-mode simulated outcome.
- Not listed inside ChatGPT or Gemini. UCP is a profile only.
- Speed was measured on one laptop with a local Stripe simulator.
- The AI parts have not been measured with a live model.

All of them: [LIMITATIONS.md](docs/LIMITATIONS.md). Security: [THREAT_MODEL.md](docs/THREAT_MODEL.md).

## Use it

**Connect an agent over MCP.** Add this to any MCP client, such as Gemini CLI in `~/.gemini/settings.json`:

```json
{ "mcpServers": { "countersign": { "httpUrl": "http://localhost:8000/mcp/" } } }
```

Then ask: "Find a planner in the Countersign shop and buy it with pm_card_visa for buyer@example.com."

**Check a receipt offline.**

```sh
uv run python -m tools.verify_receipt receipt.json --keys keys.json
```

**Add a language model (optional).** Set `LLM_API_KEY` to a free key from Groq, OpenRouter or Google AI Studio, and the provider is found from the key. Mistral, Ollama and any other OpenAI-compatible service work too. Steps: [DEPLOYMENT.md](docs/DEPLOYMENT.md#language-model).

**Run the checks.** `make check` (lint, types, tests, site), `make e2e` (browser), `make evals` (numbers; needs k6, and Chrome for Lighthouse).

**Deploy.** [DEPLOYMENT.md](docs/DEPLOYMENT.md).

## Credits

All application code, prompts and design were written for this hackathon, starting Dec 2, 2026.

- **Backend:** FastAPI, Starlette, Uvicorn, Pydantic, SQLAlchemy, asyncpg, Alembic, stripe-python, google-genai, MCP Python SDK, py_webauthn, PyJWT, cryptography, rfc8785, ReportLab, pypdf, httpx, OpenTelemetry.
- **Website:** Next.js, React, SimpleWebAuthn, noble-ed25519. Fonts: Instrument Serif, Instrument Sans and IBM Plex Mono (SIL Open Font License), packaged by Fontsource.
- **Tests and tools:** pytest, Hypothesis, Schemathesis, import-linter, mypy, Ruff, jsonschema, datamodel-code-generator, Playwright, axe-core, Vitest, ESLint, Prettier, TypeScript, openapi-typescript, k6, Lighthouse, stripe-mock, uv, pnpm, Docker, PostgreSQL.
- **Specifications:** [ACP 2026-04-17](packages/protocols/specs/acp/UPSTREAM.md), [UCP](packages/protocols/specs/ucp/UPSTREAM.md), [AP2](https://ap2-protocol.org/), [MCP](https://modelcontextprotocol.io/).
- **Design skills:** [Anthropic skills](https://github.com/anthropics/skills) (Apache 2.0) and the [Claude Design Pack](https://github.com/Peiiii/skild), with licenses in [.claude/skills](.claude/skills).

License: [MIT](LICENSE).
