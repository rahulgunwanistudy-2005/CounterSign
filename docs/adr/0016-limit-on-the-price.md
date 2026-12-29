# 16. The automatic refund limit looks at the price

**Status:** accepted, Dec 29, 2026.

**Problem.** Large refunds should be seen by a person. The first rule sent a case to the creator when the refund was above ₹10,000. A Hypothesis property, "delivering more never makes a refund more likely", failed on a ₹10,000.01 sale: 9 of 11 files owed a full refund above the limit and went to a person, while 10 of 11 owed a small partial refund under the limit and was paid automatically. Delivering more had made an automatic refund more likely.

**Decision.** The limit applies to the sale price. On a sale above ₹10,000, any refund the rule finds goes to the creator with the proposed amount shown. Honest sales above the limit still stay final.

**Consequences.** The rule is monotone again, and the property passes at 1,000 cases. Unit tests cover both sides of the limit.
