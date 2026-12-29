# 5. Each caller gets its own kind of token

**Status:** accepted on Dec 2, amended Dec 29, 2026 for [ADR 13](0013-the-listing-decides.md).

**Problem.** A buyer, a creator and an agent all touch the same case. If one token opened every door, a leaked download link could open a report, or an agent could act as the creator.

**Decision.** Tokens are signed, typed and short-lived, and one kind never opens another's door.

| Token | Who holds it | What it opens |
| --- | --- | --- |
| Buyer | The buyer's order link, after the `#`, so it never reaches a server log | The order, the file, a report, the receipt |
| Download | Made on request from a buyer token | One file, for ten minutes |
| Creator | Issued by the platform that hosts the store | That creator's console, decisions and fix uploads |
| Agent key | Issued by the platform, in `COUNTERSIGN_AGENT_KEYS` | MCP. A report still needs the buyer's order link |

**Also.** No token can name a refund amount. Only the rule, or the creator in review, sets one.
