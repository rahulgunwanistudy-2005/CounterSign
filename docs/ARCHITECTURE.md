# Architecture

Countersign is one Python codebase with two entry points (an API and a job worker), one Postgres database and a Next.js website. The worker can run inside the API process or on its own. Nothing changes except one setting.

## The whole system

```mermaid
flowchart LR
  subgraph Buyers
    A[Buyer's AI agent]
    H[Person in a browser]
  end
  subgraph Countersign
    API[API: ACP, MCP, UCP, web checkout]
    APP[Use cases: checkout, consent, delivery, disputes, payouts, refunds]
    RULES[Fixed rules: refund, payout, dispute playbooks, claim verifier]
    LEDGER[Signed, hash-chained ledger]
    QUEUE[Job queue]
    WORKER[Worker]
  end
  subgraph Outside
    STRIPE[Stripe test mode: Payments, Radar, Connect, Disputes, Files]
    MODEL[Language model: plan, draft, extract]
    MAIL[Resend: buyer email]
  end
  DB[(Postgres)]
  WEB[Website: checks receipts in the browser]

  A -->|ACP, MCP, AP2 mandate| API
  H --> WEB --> API
  API --> APP
  APP --> RULES
  APP --> LEDGER
  APP --> QUEUE
  QUEUE --> WORKER --> APP
  APP --> STRIPE
  STRIPE -->|signed webhooks| API
  APP -->|text only, no tools| MODEL
  APP --> MAIL
  LEDGER --> DB
  QUEUE --> DB
```

## Who may import whom

Lower layers never import higher ones. `import-linter` fails the build if they do.

| Layer | Job | May use |
| --- | --- | --- |
| `apps`, `integrations` | HTTP, MCP, worker loop, platform adapter | everything below |
| `packages/application` | One function per use case, owns transactions | everything below |
| `packages/llm`, `packages/storage`, `packages/stripe_adapter` | The outside world, behind small interfaces | everything below |
| `packages/evidence` | Compiles packets, checks claims | domain, ledger |
| `packages/domain` | Money rules as pure functions | ledger |
| `packages/ledger` | Hashes, signatures, proofs | nothing |

Two more rules are enforced the same way: money rules never import a model, a database or Stripe, and product code never imports the Stripe simulator.

## How a sale becomes evidence

```mermaid
sequenceDiagram
  participant Agent
  participant API
  participant Stripe
  participant DB as Postgres
  participant Buyer
  Agent->>API: create checkout (ACP or MCP)
  API-->>Agent: total and a signed checkout
  Agent->>API: complete, with a payment token and maybe an AP2 mandate
  API->>DB: claim the session
  API->>Stripe: charge, with an idempotency key
  Stripe-->>API: paid
  API->>DB: order, file, ledger entries and jobs in one transaction
  API-->>Agent: order token (cannot open the file)
  DB->>Buyer: email with the private link
  Buyer->>API: sign this exact cart with a passkey
  API->>DB: consent entry, new payout decision
  Buyer->>API: open the file through a 10 minute link
  API->>DB: access entry, new payout decision
```

If the process dies between the charge and the second transaction, a recovery job or Stripe's webhook finishes the sale. The charge is never repeated, because its key comes from the order.

## How a dispute is answered

```mermaid
flowchart LR
  W[Stripe webhook] --> V{Signature valid and new?}
  V -->|yes| P[Plan]
  P --> C[Compile facts]
  C --> D[Draft]
  D --> K[Verify claims]
  K --> R[Render PDF]
  R --> U[Upload]
  U --> S[Submit]
  P -. model fails: fixed playbook .-> C
  D -. model fails: no story .-> K
  S -. Stripe busy: retry later .-> S
```

Each step saves its result and a ledger entry before the next begins. A crash resumes at the step that did not finish. The model never picks evidence: it suggests an order and drafts text. The compiler and the verifier are fixed code.

## How a payout is decided

`decide_release` in [release.py](../packages/domain/release.py) takes the evidence and returns a tier, a time and the reasons. Every signal can ask for a slower tier, and the slowest wins, so adding proof never slows a payout.

| Tier | Release | The ledger must show |
| --- | --- | --- |
| T0 | 24 hours | signed consent, delivered, opened, normal card risk, at most $500, a shop with 3 or more sales |
| T1 | 3 days | signed or email consent and delivered, with another T0 signal missing |
| T2 | 7 days | no consent, or a buyer with past disputes |
| Hold | none | not delivered, open or lost dispute, fraud warning, risky card, fully refunded |

Money moves as a Stripe Connect transfer of 90% tied to that order's charge. The platform keeps 10%.

## How text from agents is handled

```mermaid
flowchart LR
  T[Agent's message] --> M[Model with no tools]
  M --> U[Untrusted fields]
  U --> I{Is it a refund request?}
  I -->|one yes or no| R[Refund rule]
  F[Trusted facts: ledger, Stripe, shop settings, order token] --> R
  R --> O[Grant, decline or ask the creator]
```

`Trusted` and `Untrusted` are different types. The refund rule only accepts `Trusted` facts, and `mypy` refuses code that mixes them up. The message cannot name an amount or another order, because the rule has no input for either.

## The ledger

- Each shop has its own chain. An entry hashes its canonical JSON (RFC 8785), then hashes that together with the previous entry, then signs the result with Ed25519.
- A database trigger refuses updates, deletes and truncation.
- Entries and the business change they describe share one transaction.
- After each sale and each consent, a checkpoint signs a Merkle root of the chain, so a shortened chain is noticed.
- Receipts carry everything needed to check them. The website checks them with a second, separate implementation in TypeScript. `python -m tools.verify_receipt` checks them offline.

## Failure handling

| What fails | What happens |
| --- | --- |
| Model is slow, out of quota or wrong | Fixed playbook, no story, refunds go to the creator |
| Stripe is busy or down | Short retries with the same key, then the queue retries with growing, random waits |
| Webhook repeats or arrives early | Stored once. Waits for its order |
| Worker dies | Its 90 second lease ends and another worker takes the job |
| A job fails 12 times | It stops and shows on `/ready` as failed |
| Dispute deadline is near | Submits whatever is verified |

## Tracing

OpenTelemetry spans cover the API, jobs, Stripe and the model. The queue carries the trace, so one sale is one trace. Order pages in the console link to it.

## Decisions

See [adr](adr). Security is in [THREAT_MODEL.md](THREAT_MODEL.md), limits are in [LIMITATIONS.md](LIMITATIONS.md).
