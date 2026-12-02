# 2. Hash the payload first, then the chain

**Status:** accepted

**Problem.** The plan was `SHA-256(previous || payload)`. Checking any entry would then need its full contents.

**Decision.** `payload_hash = SHA-256(canonical JSON)`, then `entry_hash = SHA-256(previous || payload_hash)`. Signatures name their purpose (entry, checkpoint or receipt), so one kind can never pass as another.

**Result.** A chain can be checked from hashes alone, so private details can stay out of public pages.
