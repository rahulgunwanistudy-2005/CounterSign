# 11. Evidence is frozen when it is compiled

**Status:** accepted

**Decision.** The compile step records which ledger entries it used. Later steps rebuild from that list and produce the same bytes, so a retry uploads identical files. Entries written after that moment are never added.
