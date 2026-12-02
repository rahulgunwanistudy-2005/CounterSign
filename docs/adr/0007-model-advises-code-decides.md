# 7. Models advise, code decides

**Status:** accepted

**Decision.** Models do four things: suggest an evidence order, draft a story, sort an agent's message, and pick a product for the demo shopper. They have no tools and every answer must match a schema. If a call fails, the fixed path runs.

**Change from the plan.** The plan asked for function calling in the demo shopper. The model only picks a product id there, and a script pays. A page the agent reads can then never change what is paid.
