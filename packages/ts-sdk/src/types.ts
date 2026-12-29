import type { Json } from "./canonical";

export interface Link {
  seq: number;
  prev_hash: string;
  payload_hash: string;
  entry_hash: string;
  key_id: string;
  signature: string;
}

export interface ProofStep {
  side: "left" | "right";
  hash: string;
}

export interface ReceiptEntry extends Link {
  payload_jcs: string;
  proof: ProofStep[];
}

export interface Checkpoint {
  chain: string;
  size: number;
  root: string;
  at: string;
  key_id: string;
  signature: string;
}

export interface Subject {
  order: string;
  amount: number;
  refunded: number;
  currency: string;
  listing_hash: string;
  file_sha256: string | null;
  case: string | null;
  outcome: string | null;
  payments: "razorpay_simulator" | "razorpay_test_mode";
}

export interface Receipt {
  v: number;
  chain: string;
  subject: Subject;
  entries: ReceiptEntry[];
  checkpoint: Checkpoint;
  key_id: string;
  signature: string;
}

export interface Skeleton {
  chain: string;
  links: Link[];
  checkpoints: Checkpoint[];
}

export interface Jwks {
  keys: { kty: string; crv: string; kid: string; x: string }[];
}

export interface Check {
  id: string;
  label: string;
  passed: boolean;
  detail: string;
}
