# Prior art

Checked on Dec 27 to 29, 2026.

| Product or work | What it does well | What CounterSign adds |
| --- | --- | --- |
| [eBay, item condition verification](https://www.patents-review.com/a/20250292200-item-condition-verification.html) (patent application US20250292200A1) | Uses models to compare a listing with the condition of a delivered physical item, to decide "significantly not as described" | Digital goods, counted from the delivered bytes by fixed code, with the refund paid from a held payout |
| [Kestra, customer refund request desk](https://kestra.io/blueprints/customer-refund-request-desk) | A workflow that classifies refund requests, applies policy rules and calls a payment refund | Never trusts the request. Inspects the file itself and compares it with the frozen listing |
| [Razorpay Agent Studio](https://razorpay.com/newsroom/razorpay-launches-the-worlds-first-ai-native-agent-studio-for-payments-at-ftx26-powered-by-anthropics-claude/), Dispute Responder | Agents that help a merchant answer chargebacks, in a review-first mode | Settles the complaint before it becomes a chargeback, and refunds when the merchant is wrong |
| [Culpa](https://devpost.com/software/culpa) and other dispute rule engines | Rules that route or decide disputes | A byte-level count of the delivered file against the listing's own promises, under Rule 6(3), with a Route reversal |
| Zyrelyx today ([store](https://www.zyrelyx.com/), [launch post](https://www.linkedin.com/posts/zyrelyx_buildinpublic-saasproduct-creatoreconomy-activity-7458441474901245952-CTbh)) | A 7 day protected hold on Razorpay Route, and "Missing a download or spotted an issue? Contact us directly." | Turns that line into a decision, and uses the hold it already has |

We found no tool that checks a delivered digital file against the countable promises in the listing it was sold with and moves money from a held payout. We may have missed one.

## Sources for the problem

- [Consumer Protection (E-Commerce) Rules, 2020](https://consumeraffairs.gov.in/public/upload/files/E%20commerce%20rules_0_1732704315.pdf), Rule 6(3) and Rule 2(1)(a).
- Consumer commissions striking down no-refund clauses: [LiveLaw, FIITJEE](https://www.livelaw.in/consumer-cases/delhi-state-commission-upholds-order-against-fiitjee-student-gets-refund-310550), [LiveLaw, EduBridge](https://www.livelaw.in/consumer-cases/hyderabad-district-commission-edubridge-learning-refund-fee-dissatisfied-student-262340).
- Razorpay Route: [transfers](https://razorpay.com/docs/api/payments/route/transfers/), [settlement hold](https://razorpay.com/docs/api/payments/route/modify-settlement-hold), [reversal](https://razorpay.com/docs/api/payments/route/reverse-a-transfer).
