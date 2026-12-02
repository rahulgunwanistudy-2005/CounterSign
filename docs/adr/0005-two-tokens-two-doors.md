# 5. Agents and buyers get different tokens

**Status:** accepted

**Problem.** If the agent could open the file or confirm the order, consent and delivery would prove nothing about the buyer.

**Decision.** The agent gets an order token: read the order, ask for a refund. Only the buyer's inbox gets the buyer token: confirm, get the file. It sits after the `#` in the link, so it never reaches a server log.

**Also.** Consent is refused once a dispute is open, so evidence cannot be made after the fact.
