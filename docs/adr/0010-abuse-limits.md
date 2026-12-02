# 10. Small limits instead of a CAPTCHA

**Status:** accepted

**Decision.** The demo page solves a short puzzle in the browser, each address gets a rate limit, agents get their own limit, and the demo has a daily order cap kept in Postgres.

**Why.** A CAPTCHA would track judges and break the demo for agents, who are the point.

**Cost.** Rate limits live in one process. More API processes would need a shared store.
