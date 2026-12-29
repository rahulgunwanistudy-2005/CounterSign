# 15. Each agent is a durable job, and the rule waits for two of them

**Status:** accepted, Dec 29, 2026.

**Problem.** A report touches a model, a file that may be large, and Razorpay. Any of them can be slow or fail. If the work ran inside the request, a crash or a timeout would leave a payout paused and no verdict. The judges also need to see which agent did what.

**Decision.** Opening a case writes, in one transaction, the case, one `case_step` row for each of the seven agents, the first four jobs (note, hold, listing, inspect) and a signed `CASE_OPENED` entry. Workers claim jobs with `FOR UPDATE SKIP LOCKED`. When a step finishes it records its status, attempts, duration, summary and the ledger entry it wrote, then unblocks the steps that wait on it: the rule runs only when both the listing and the file are done, and the writer and treasurer run after the rule. A failed step retries with backoff. Each step locks the case row, so two workers cannot apply the same step twice.

**Consequences.** The case page is the trace: it reads the step rows, so what a judge sees is what ran. Adding an agent is a new handler and a row in the dependency map.
