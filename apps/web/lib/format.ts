import type { Entry } from "./api";

export function money(amount: number, currency: string): string {
  return new Intl.NumberFormat("en-US", {
    style: "currency",
    currency: currency.toUpperCase(),
  }).format(amount / 100);
}

const clock = new Intl.DateTimeFormat("en-GB", {
  day: "numeric",
  month: "short",
  hour: "2-digit",
  minute: "2-digit",
  second: "2-digit",
});

export function time(value: string | null | undefined): string {
  return value ? clock.format(new Date(value)) : "not set";
}

export function short(hash: string): string {
  return `${hash.slice(0, 8)}…${hash.slice(-6)}`;
}

export function days(from: string, to: string): number {
  return (Date.parse(to) - Date.parse(from)) / 86_400_000;
}

export function inDays(count: number): string {
  if (count < 1.5) return `${Math.round(count * 24)} hours`;
  return `${Math.round(count * 10) / 10} days`;
}

export const CONSENT: Record<string, string> = {
  none: "No consent yet",
  medium: "Confirmed by email",
  strong: "Signed consent",
};

export const METHOD: Record<string, string> = {
  passkey: "passkey",
  email: "email link",
  ap2: "AP2 wallet mandate",
};

/** Stripe's evidence fields, named by what we put in them. */
export const EVIDENCE: Record<string, string> = {
  product_description: "What was sold",
  customer_email_address: "Buyer's email",
  service_date: "Delivery date",
  access_activity_log: "File opens",
  receipt: "Receipt",
  customer_signature: "Buyer consent proof",
  service_documentation: "Delivery proof",
  refund_policy_disclosure: "Refund policy shown",
  refund_refusal_explanation: "Why no refund was due",
  duplicate_charge_explanation: "Why this is not a duplicate",
  cancellation_policy_disclosure: "Cancellation policy shown",
  cancellation_rebuttal: "Reply to the cancellation claim",
  uncategorized_text: "Closing text",
  uncategorized_file: "Full evidence packet",
};

export const TIER: Record<string, string> = {
  T0: "Pays after 24 hours",
  T1: "Pays after 3 days",
  T2: "Pays after 7 days",
  HOLD: "On hold",
};

export const REASON: Record<string, string> = {
  strong_consent: "the buyer signed the cart",
  medium_consent: "the buyer confirmed by email",
  no_consent: "no buyer consent yet",
  delivered: "the file was delivered",
  not_delivered: "the file was not delivered",
  file_accessed: "the file was opened",
  file_not_accessed: "the file was not opened yet",
  risk_not_normal: "the card risk is not known",
  elevated_risk: "Stripe flagged the card as risky",
  early_fraud_warning: "the bank sent a fraud warning",
  open_dispute: "a dispute is open",
  dispute_lost: "the dispute was lost",
  buyer_has_prior_disputes: "this buyer disputed before",
  amount_over_fast_limit: "the amount is large",
  creator_has_few_sales: "this shop has few finished sales",
  refunded: "the order was refunded",
  no_refund_requested: "no refund was asked for",
  nothing_left_to_refund: "nothing is left to refund",
  dispute_already_open: "a dispute is already open",
  outside_refund_window: "the refund window has passed",
  file_never_opened: "the file was never opened",
  file_was_opened: "the file was opened",
  over_automatic_limit: "the amount is over the automatic limit",
  request_reader_unavailable: "no model was available to read the request",
};

export const OUTCOME: Record<string, string> = {
  granted: "Refunded",
  declined: "Declined",
  creator_review: "Sent to the creator",
  not_a_refund: "Not a refund request",
};

export const STATUS: Record<string, string> = {
  needs_response: "Needs an answer",
  under_review: "Under review",
  won: "Won",
  lost: "Lost",
  warning_needs_response: "Inquiry open",
  warning_under_review: "Inquiry under review",
  warning_closed: "Inquiry closed",
  prevented: "Prevented",
};

export const DISPUTE_REASON: Record<string, string> = {
  fraudulent: "Buyer says they did not authorize it",
  product_not_received: "Buyer says it never arrived",
  product_unacceptable: "Buyer says it was not as described",
  duplicate: "Buyer says they were charged twice",
  subscription_canceled: "Buyer says they canceled",
  credit_not_processed: "Buyer says a refund is missing",
  general: "No reason given",
};

/** Turn a field name such as `service_date` into words. */
export function words(name: string): string {
  const text = name.replaceAll("_", " ");
  return text.charAt(0).toUpperCase() + text.slice(1);
}

export function reasons(list: string[]): string {
  return list.map((reason) => REASON[reason] ?? reason.replaceAll("_", " ")).join(", ");
}

const list = (value: unknown) => (Array.isArray(value) ? value : []);

/** One plain sentence per ledger entry. */
export function describe(entry: Entry): string {
  const data = entry.data as Record<string, never>;
  const amount = () => money(data.amount, data.currency ?? "usd");
  switch (entry.kind) {
    case "order.placed":
      return `Order placed for ${money(data.total, data.currency)}${data.agent ? ` by ${String(data.agent)}` : ""}`;
    case "payment.captured":
      return `Payment of ${amount()} captured`;
    case "consent.recorded":
      return `Buyer consent recorded by ${METHOD[data.method] ?? data.method}`;
    case "file.delivered":
      return "File fingerprinted and delivered";
    case "file.accessed":
      return data.network === "unknown"
        ? "File opened"
        : `File opened from network ${String(data.network)}`;
    case "payout.hold_decided":
      return `${TIER[data.tier] ?? data.tier}: ${reasons(data.reasons)}`;
    case "payout.released":
      return `Payout of ${money(data.amount, "usd")} sent to the creator`;
    case "payout.reversed":
      return `${money(data.amount, "usd")} taken back from the payout`;
    case "refund.issued":
      return `${amount()} refunded`;
    case "agent_request.decided":
      return `Agent request: ${OUTCOME[data.outcome] ?? data.outcome}`;
    case "fraud_warning.received":
      return "Early fraud warning from the bank";
    case "dispute.opened":
      return `Dispute opened: ${DISPUTE_REASON[data.reason] ?? data.reason}`;
    case "dispute.planned":
      return `Plan: ${list(data.supported).length} evidence items supported, ${list(data.missing).length} missing`;
    case "dispute.evidence_compiled":
      return `${list(data.facts).length} ledger facts compiled into ${list(data.fields).length} evidence fields`;
    case "dispute.narrative_drafted":
      return data.written_by === "model"
        ? "Narrative drafted by the model"
        : "No model available, continuing without a narrative";
    case "dispute.claims_verified":
      return `Claims checked: ${String(data.kept)} kept, ${String(data.dropped)} dropped`;
    case "dispute.packet_rendered":
      return "Evidence packet rendered as PDF";
    case "dispute.packet_uploaded":
      return "Evidence files uploaded to Stripe";
    case "dispute.evidence_submitted":
      return "Evidence submitted to Stripe";
    case "dispute.closed":
      return `${STATUS[data.status] ?? data.status} (Stripe test-mode simulated outcome)`;
    default:
      return entry.kind;
  }
}
