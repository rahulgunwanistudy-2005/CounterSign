/** Typed views of the JSON the case API stores for claims, inspections and verdicts. */

export interface Quote {
  field: string;
  start: number;
  end: number;
  text: string;
}

export interface Claim {
  unit: string;
  amount: number;
  minimum: number;
  comparator: "at_least" | "about";
  origin: "rule" | "model_located" | "model_mapped";
  label: string;
  quotes: Quote[];
}

export interface ClaimResult {
  claim: Claim;
  status: "met" | "short" | "not_checkable";
  delivered: number;
  reading: string;
  unmeasured: number;
  shortfall_bps: number;
}

export interface Verdict {
  outcome: "matches_listing" | "refund_owed" | "creator_review" | "nothing_left";
  reasons: string[];
  results: ClaimResult[];
  refund: number;
  proposed_refund: number;
  rule: string;
}

export interface Item {
  path: string;
  kind: string;
  role: string;
  counted: boolean;
  size: number;
  sha256: string | null;
  note: string;
  counts: Record<string, number>;
  link: string | null;
}

export interface Inspection {
  filename: string;
  sha256: string;
  size: number;
  complete: boolean;
  empty: boolean;
  problems: string[];
  totals: Record<string, { amount: number; reading: string; unmeasured: number }>;
  items: Item[];
  items_total?: number;
}

export interface ClaimsReading {
  claims: Claim[];
  rule_claims: number;
  listing_hash: string;
  proposals: {
    quote: string;
    amount: number;
    unit: string;
    accepted: boolean;
    origin: string | null;
    rejection: string | null;
  }[];
}

export const STAMP: Record<Verdict["outcome"], { text: string; tone: string }> = {
  refund_owed: { text: "Refund owed", tone: "refund" },
  matches_listing: { text: "Stays final", tone: "final" },
  creator_review: { text: "Creator decides", tone: "review" },
  nothing_left: { text: "Already refunded", tone: "final" },
};
