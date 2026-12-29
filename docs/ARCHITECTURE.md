# Architecture

CounterSign is one Python codebase with an API and a job worker, one Postgres database and a Next.js website. The worker runs inside the API process by default, which the Razorpay simulator needs, or on its own with one setting.

## The whole system

```mermaid
flowchart LR
  subgraph People
    B[Buyer in a browser]
    C[Creator in the console]
    A[Agent over MCP]
  end
  subgraph CounterSign
    API[FastAPI: store, buyer, console, MCP, webhooks]
    APP[Use cases: checkout, delivery, cases, refunds, payouts, receipts]
    RULE[Refund rule and hold policy: pure functions]
    READ[Listing reader]
    INSP[File inspector]
    LEDGER[Signed hash-chained ledger]
    Q[Job queue in Postgres]
  end
  RZP[Razorpay test mode, or the built-in simulator]
  MODEL[Optional language model]
  DB[(Postgres)]
  WEB[Next.js site: verifies receipts in the browser]

  B --> WEB --> API
  C --> WEB
  A --> API
  API --> APP
  APP --> RULE
  APP --> READ
  APP --> INSP
  APP --> LEDGER --> DB
  APP --> Q --> DB
  Q --> APP
  APP <--> RZP
  RZP -->|signed webhooks| API
  READ -.->|proposals only, re-read by code| MODEL
  APP -.->|plain-words draft, checked| MODEL
```

## Who may import whom

Lower layers never import higher ones. `import-linter` fails the build if they do.

| Layer | Job | May use |
| --- | --- | --- |
| `apps` | HTTP routes, MCP tools, the worker loop | everything below |
| `packages/application` | One function per use case. Owns transactions and the order of steps | everything below |
| `packages/llm`, `packages/storage`, `packages/razorpay` | The outside world, behind small interfaces | everything below |
| `packages/domain` | Refund rule, money splits, hold policy, case states, trusted and untrusted types | everything below |
| `packages/inspection` | Counts what a delivered file holds. Pure Python, no I/O beyond the bytes it is given | listing units, ledger |
| `packages/listing` | Freezes a listing and reads its countable promises | ledger |
| `packages/ledger` | Canonical JSON, hashes, signatures, Merkle proofs, receipts | nothing |

Two more contracts: money rules never import a model, a database or Razorpay, and product code never imports the Razorpay simulator (only the composition root may).

## A sale

```mermaid
sequenceDiagram
  participant Buyer
  participant Web
  participant API
  participant RZP as Razorpay
  participant DB as Postgres
  Buyer->>Web: Buy
  Web->>API: checkout
  API->>DB: order row, listing version frozen by its hash
  API->>RZP: create order, with a Route transfer of the creator's 90% on hold
  RZP-->>Web: Checkout sheet
  Buyer->>RZP: pay by UPI
  RZP-->>Web: payment id and handler signature
  Web->>API: confirm
  API->>API: verify HMAC of order_id|payment_id
  API->>RZP: read the payment and its transfer
  API->>DB: paid, payout row, delivery row, ledger entries (SALE, DELIVERED)
  RZP-->>API: payment.captured webhook (deduplicated, also completes the sale if the browser left)
```

The listing a buyer paid for is stored as canonical JSON and its SHA-256 goes into the signed `SALE` entry, so a later edit cannot change what was promised. The file delivered is hashed the same way. Each buyer gets a link with a signed token after the `#`, and every download is a signed ten-minute link that records an access entry.

## A report

```mermaid
flowchart LR
  R[Report: note and remedy] -->|one transaction: case, 7 step rows, 4 jobs, CASE_OPENED| Q[(queue)]
  Q --> N[Note reader]
  Q --> H[Hold keeper]
  Q --> L[Listing reader]
  Q --> I[File inspector]
  L --> D{Refund rule}
  I --> D
  D --> W[Writer]
  D --> T[Treasurer]
  T -->|refund owed| RV[Reverse Route transfer, then refund]
  T -->|final| RS[Put the payout back on schedule]
  T -->|fix chosen| FX[48 hour fix window, file re-inspected]
  T -->|review| CR[Creator decides in the console]
```

| Agent | What it reads | What it writes | Can it move money |
| --- | --- | --- | --- |
| Note reader | The buyer's words, as `Untrusted` text | A topic for the creator, shown on the case | No |
| Hold keeper | The payout row | Extends the Route hold, or the ledger hold, while the case is open | Pauses only |
| Listing reader | The frozen listing | Countable promises with their exact quotes and origin | No |
| File inspector | The exact delivered bytes | Counts per unit, with every file and why it did or did not count | No |
| Refund rule | Promises, counts, Razorpay and ledger facts, policy | Outcome, reasons, refund, proposed refund | It decides |
| Writer | The verdict and facts | A short explanation. Drafts with stray digits or dashes are rejected | No |
| Treasurer | The verdict | Razorpay reversal and refund, or the release schedule | Only what the rule decided |

Each step is a job (`case.step`). Workers claim jobs with `FOR UPDATE SKIP LOCKED` and a 90 second lease. A step locks the case row and its step row, applies its result and writes one signed ledger entry, then unblocks the steps that wait on it. The rule waits for both the listing and the file. A failed step retries with growing, random waits; after 12 attempts it stops and shows on `/ready`. The case page polls the step rows, so the trace a judge sees is what actually ran.

## The refund rule

`decide` in [verdict.py](../packages/domain/verdict.py) is a pure function of trusted inputs.

| What the rule finds | Outcome |
| --- | --- |
| Every countable promise met (runtime with 3% slack) | Final. The payout goes back on schedule |
| A promise short by 10% or more | Full refund |
| A promise short by less than 10% | The missing share of the price, rounded up to the paisa |
| Nothing usable delivered | Full refund |
| No countable promise, or only a model found the one that is short | The creator decides |
| Part of the delivery could not be measured | The creator decides |
| A sale above ₹10,000, a report after 7 days, or a payout already released | The creator decides, with the rule's proposed amount |

The refund comes out of the creator's held share first. It never takes more than the share still held and never more than was paid. With Route, the treasurer reverses the transfer, then refunds; both calls are check-then-act, keyed by the order and the amount already refunded, so a retried job never pays twice. Without Route the share is held in the ledger and the same numbers apply.

## Trust

```mermaid
flowchart LR
  BT[Buyer note] --> U[Untrusted]
  CT[Creator text] --> U
  MT[Model output] --> U
  U -->|shown, or re-read by code| X[Listing reader, writer]
  LG[Ledger] --> T[Trusted]
  RZ[Razorpay facts] --> T
  LS[Frozen listing] --> T
  IN[Inspector counts] --> T
  PO[Platform policy] --> T
  T --> RULE{Refund rule}
```

`Trusted[T]` and `Untrusted[T]` are different generic types, and each `Trusted` value names its source. The rule's signature only accepts `Trusted` inputs, so `mypy --strict` rejects code that passes text to it. A promise a model proposes counts only if its quote appears in the listing as bought and the rules read the same number from it; one the rules cannot read on their own is marked `MODEL_MAPPED` and can send a case to a person, never refund.

## The inspector

- ZIP archives up to 3 levels deep and 5,000 entries, with limits on total size and compression ratio. Nothing is written to disk and no external program runs.
- PDFs: pages, and links grouped by service (Canva, Figma, Notion, Google Drive, video sites). The same link twice, or in a different form, counts once.
- Word, PowerPoint and Excel: pages, slides and rows, read from their XML. CSV rows. Audio and video playing time from container headers. Fonts, LUTs, Lightroom presets, PSDs and images by their real signatures.
- Copies (same bytes), empty files, macOS metadata and files whose bytes do not match their name are listed but not counted.
- When a file can be counted two ways, the count kinder to the creator is used ([ADR 17](adr/0017-counting-kind-to-the-creator.md)).

## The ledger

- Each creator has its own chain. An entry hashes its RFC 8785 canonical JSON, hashes that with the previous entry's hash, and signs the result with Ed25519 under a key derived for that purpose.
- Database triggers refuse updates, deletes and truncation. Entries share a transaction with the change they describe.
- A receipt signs a fresh Merkle checkpoint when the chain has grown, and carries inclusion proofs for its entries, the frozen listing and the delivered file's hash.
- The website checks receipts with a separate TypeScript implementation (`@countersign/verify`). `python -m tools.verify_receipt` checks them offline.

## Failure handling

| What fails | What happens |
| --- | --- |
| No model, model slow, out of quota or wrong | Fixed rules and a template run. Model-only promises never refund |
| Razorpay busy or down | Short retries, then the queue retries with growing, random waits. Nothing is paid twice |
| Webhook repeats or arrives before the browser | Stored once by event id. Completes the sale if the browser never came back |
| Worker dies | Its lease ends and another worker takes the job |
| A step fails 12 times | It stops, the case stays open with the payout held, and `/ready` reports it |
| Hostile file | The inspector stops at its limits and the case goes to the creator |

## Tracing

OpenTelemetry spans cover POST requests, each agent step (`agent note`, `agent decide` and so on) and each Razorpay call. The queue carries the trace context, so one report is one trace. The case page shows the same steps with their timings and ledger entries.

## Decisions

See [adr](adr), especially [13](adr/0013-the-listing-decides.md) (the pivot), [14](adr/0014-razorpay-simulator-in-process.md), [15](adr/0015-case-steps-as-durable-jobs.md), [16](adr/0016-limit-on-the-price.md) and [17](adr/0017-counting-kind-to-the-creator.md). Security is in [THREAT_MODEL.md](THREAT_MODEL.md), limits are in [LIMITATIONS.md](LIMITATIONS.md).
