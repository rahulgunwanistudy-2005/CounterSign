# 11. Evidence is frozen when it is compiled

**Status:** superseded by [ADR 13](0013-the-listing-decides.md) on Dec 29, 2026. Kept as a record of the earlier design.

**Decision.** The compile step records which ledger entries it used. Later steps rebuild from that list and produce the same bytes, so a retry uploads identical files. Entries written after that moment are never added.
