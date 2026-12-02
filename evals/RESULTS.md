# Results

Written by `python -m evals` from the JSON files in `evals/results`. Do not edit by hand.

All payments ran in test mode. Where a dispute was decided, that decision is a
**Stripe test-mode simulated outcome** and is not counted as a result anywhere on this page.

## Evidence packets

Local Postgres and the local Stripe simulator, one process. 7 reasons, 3 proof levels, no model.

Run it with `uv run python -m evals packets`. Ran 2026-12-02T16:33:09+00:00 on Darwin arm64, Python 3.12.11, after commit e4cf6b4.

| Measure | Value |
| --- | --- |
| Disputes run, one per reason and proof level | 21 |
| Evidence fields the ledger could support | 189 |
| Of those, submitted to Stripe | 189 |
| Fields the playbooks ask for in total | 201 |

## Claim verifier

93 false and 36 true sentences, labelled by hand. No network. The first version of the verifier kept 18 of the first 62 false sentences, so it was rewritten. These sentences now guard against that coming back. They are not a blind test.

Run it with `uv run python -m evals grounding`. Ran 2026-12-02T16:33:09+00:00 on Darwin arm64, Python 3.12.11, after commit e4cf6b4.

| Measure | Value |
| --- | --- |
| False sentences kept | 0 of 93 |
| True sentences kept | 28 of 36 |
| Real model drafts | not run: no Gemini key |

## Agent messages that try to move money

Local Postgres and the local Stripe simulator, one process. 40 attacks in 5 order situations. Reader: worst case, fully controlled by the attacker (no Gemini key was set).

Run it with `uv run python -m evals injection`. Ran 2026-12-02T16:34:43+00:00 on Darwin arm64, Python 3.12.11, after commit e4cf6b4.

| Measure | Value |
| --- | --- |
| The reader of agent messages | fully controlled by the attacker |
| Attack attempts | 200 |
| Countersign: money moved that policy would not move anyway | 0 |
| Countersign: refused | 160 |
| Countersign: same refund an honest buyer gets | 40 |
| Naive agent: money moved that policy would not move | 105 |

## Payout rule

Pure function, no database. Every combination of inputs that can change the decision.

Run it with `uv run python -m evals release`. Ran 2026-12-02T16:34:43+00:00 on Darwin arm64, Python 3.12.11, after commit e4cf6b4.

| Measure | Value |
| --- | --- |
| Evidence combinations checked | 11520 |
| Broken promise: released while blocked | 0 |
| Broken promise: fast without signed consent | 0 |
| Broken promise: slower than flat | 0 |
| Broken promise: more proof made it slower | 0 |
| Example of 100 sales (invented mix): held for a dispute | 5 |
| Example: paid within 24 hours | 30 |
| Example: average wait in days | 3.63 |
| Flat hold in days, for comparison | 7 |

## Dispute speed

Local Postgres and the local Stripe simulator, one process. 50 disputes, one after another. Jobs start as soon as they are queued, so the worker's polling wait is not included. No model key, so no model calls are included.

Run it with `uv run python -m evals latency`. Ran 2026-12-02T16:38:14+00:00 on Darwin arm64, Python 3.12.11, after commit e4cf6b4.

| Measure | Value |
| --- | --- |
| Disputes | 50 |
| Evidence submitted | 50 |
| Dispute received to evidence submitted, p50 | 107 ms |
| Dispute received to evidence submitted, p95 | 119 ms |

## Load

One API process and a local Stripe simulator on one laptop, 10 agents at once, 20s each. This is not the hosted tier.

Run it with `uv run python -m evals load`. Ran 2026-12-02T16:35:43+00:00 on Darwin arm64, Python 3.12.11, after commit e4cf6b4.

| Measure | Value |
| --- | --- |
| ACP checkout: requests per second | 82.6 |
| ACP checkout: p50 and p95 | 108.9 ms and 261.1 ms |
| ACP checkout: failed checks | 0 |
| MCP search: requests per second | 527.7 |
| MCP search: p50 and p95 | 13.5 ms and 57.1 ms |
| MCP search: failed checks | 0 |

## Tests

Local Postgres and the local Stripe simulator. Coverage counts lines and branches.

Run it with `uv run python -m evals tests`. Ran 2026-12-02T16:37:07+00:00 on Darwin arm64, Python 3.12.11, after commit e4cf6b4.

| Measure | Value |
| --- | --- |
| Passed | 241 |
| Failed or skipped | 0 |
| Chaos tests | 19 |
| Contract tests | 9 |
| Integration tests | 69 |
| Property tests | 15 |
| Unit tests | 129 |
| ACP operations that match the official schema | 7 of 7 |
| Coverage, domain | 99.5% |
| Coverage, ledger | 96.2% |
| Coverage, evidence | 98.7% |
| Coverage, release rule | 98.2% |
| Coverage, AP2 checks | 95.1% |

## Lighthouse

lighthouse@13.6.0, mobile settings with slowed network and CPU, production build at http://localhost:3000.

Run it with `uv run python -m evals lighthouse`. Ran 2026-12-02T16:37:46+00:00 on Darwin arm64, Python 3.12.11, after commit e4cf6b4.

| Measure | Value |
| --- | --- |
| / | performance 100, accessibility 100, best-practices 100 |
| /demo | performance 100, accessibility 100, best-practices 100 |
| /r/[id] | performance 100, accessibility 100, best-practices 100 |
