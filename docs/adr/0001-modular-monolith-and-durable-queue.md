# 1. One codebase, one database, a queue in Postgres

**Status:** accepted

**Problem.** A paid order and the work that follows it must never drift apart.

**Decision.** One Python codebase runs as an API and a worker. Jobs are rows in the same Postgres database, written in the same transaction as the change that needs them. Workers claim jobs with a 90 second lease.

**Why not a message broker.** It would need its own hosting, and a crash between "save" and "send" could lose work.

**Cost.** The queue is as fast as Postgres. That is enough here, and any number of workers can share it.
