# 6. The claim verifier lists allowed words, not banned ones

**Status:** superseded by [ADR 13](0013-the-listing-decides.md) on Dec 29, 2026. Kept as a record of the earlier design.

**Problem.** Version one banned words such as "admitted". Our own test set showed it kept 18 of 62 false sentences, because there are always more words.

**Decision.** A sentence may only use connecting words and the words of claims its cited entries can prove. It speaks of one kind of event. Numbers, dates and hashes must appear in the cited entry.

**Cost.** Some true sentences are dropped. That is the right way to be wrong: every fact is still in the packet, without the story.
