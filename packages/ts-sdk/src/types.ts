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

export interface Consent {
  level: string;
  method: string;
  proof: { [key: string]: Json };
}

export interface Receipt {
  v: number;
  chain: string;
  order: {
    id: string;
    channel: string;
    agent: string | null;
    amount: number;
    currency: string;
    paid_at: string | null;
    files: { name: string; sha256: string; fingerprint: string }[];
  };
  cart: {
    lines: { product: string; title: string; unit_amount: number; quantity: number }[];
    total: number;
    currency: string;
    [key: string]: Json;
  };
  cart_hash: string;
  consent: Consent | null;
  entries: ReceiptEntry[];
  checkpoint: Checkpoint | null;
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
