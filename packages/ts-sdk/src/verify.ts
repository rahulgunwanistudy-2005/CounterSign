import { concat, equal, fromBase64Url, fromHex, sha256, sha256Hex, toHex, utf8 } from "./bytes";
import { canonicalize, type Json } from "./canonical";
import type { KeyRing } from "./keys";
import type { Check, Checkpoint, Link, ProofStep, Receipt, Skeleton } from "./types";

const GENESIS = "0".repeat(64);

async function linkError(link: Link, keys: KeyRing): Promise<string | null> {
  const expected = await sha256Hex(concat(fromHex(link.prev_hash), fromHex(link.payload_hash)));
  if (expected !== link.entry_hash) return "The hash does not match its contents";
  const signed = await keys.verify(
    link.key_id,
    "countersign.entry.v1",
    fromHex(link.entry_hash),
    link.signature,
  );
  return signed ? null : "The signature is not valid";
}

async function included(entryHash: string, proof: ProofStep[], root: string): Promise<boolean> {
  let current = await sha256(concat(new Uint8Array([0]), fromHex(entryHash)));
  for (const step of proof) {
    const sibling = fromHex(step.hash);
    const pair = step.side === "left" ? [sibling, current] : [current, sibling];
    current = await sha256(concat(new Uint8Array([1]), ...pair));
  }
  return toHex(current) === root;
}

async function merkleRoot(hashes: string[]): Promise<string> {
  const leaves = await Promise.all(
    hashes.map((hash) => sha256(concat(new Uint8Array([0]), fromHex(hash)))),
  );
  // Pairing neighbours and promoting an odd last node gives the RFC 6962 tree.
  let level = leaves;
  while (level.length > 1) {
    const next = [];
    for (let index = 0; index < level.length; index += 2) {
      const left = level[index]!;
      const right = level[index + 1];
      next.push(right ? await sha256(concat(new Uint8Array([1]), left, right)) : left);
    }
    level = next;
  }
  return toHex(level[0]!);
}

function checkpointSigned(checkpoint: Checkpoint, keys: KeyRing): Promise<boolean> {
  const { chain, size, root, at } = checkpoint;
  const body = utf8(canonicalize({ chain, size, root, at }));
  return keys.verify(checkpoint.key_id, "countersign.checkpoint.v1", body, checkpoint.signature);
}

async function passkeySigned(proof: { [key: string]: Json }): Promise<boolean> {
  const text = (name: string) => String(proof[name]);
  const clientData = fromBase64Url(text("client_data"));
  const authenticator = fromBase64Url(text("authenticator_data"));
  const challenge = await sha256(
    concat(
      utf8("countersign.consent.v1\0"),
      fromHex(text("cart_hash")),
      fromBase64Url(text("nonce")),
    ),
  );
  const client = JSON.parse(new TextDecoder().decode(clientData)) as {
    type: string;
    challenge: string;
    origin: string;
  };
  const relyingParty = await sha256(utf8(text("rp_id")));
  const userVerified = ((authenticator[32] ?? 0) & 0x05) === 0x05;
  if (
    client.type !== "webauthn.get" ||
    client.origin !== text("origin") ||
    !equal(fromBase64Url(client.challenge), challenge) ||
    !equal(authenticator.slice(0, 32), relyingParty) ||
    !userVerified
  ) {
    return false;
  }
  const algorithm = { name: "ECDSA", namedCurve: "P-256" };
  const jwk = proof.public_key as JsonWebKey;
  const key = await crypto.subtle.importKey("jwk", jwk, algorithm, false, ["verify"]);
  return crypto.subtle.verify(
    { name: "ECDSA", hash: "SHA-256" },
    key,
    derToRaw(fromBase64Url(text("signature"))),
    concat(authenticator, await sha256(clientData)),
  );
}

/** Passkeys sign in DER. WebCrypto wants the two 32 byte numbers side by side. */
export function derToRaw(der: Uint8Array): Uint8Array<ArrayBuffer> {
  const raw = new Uint8Array(64);
  let offset = 2;
  for (const half of [0, 1]) {
    const length = der[offset + 1]!;
    const number = der.slice(offset + 2, offset + 2 + length);
    const trimmed = number.slice(Math.max(0, length - 32));
    raw.set(trimmed, (half + 1) * 32 - trimmed.length);
    offset += 2 + length;
  }
  return raw;
}

/** Every check, one at a time, so a page can show progress. Nothing here calls a server. */
export async function* verifyReceipt(receipt: Receipt, keys: KeyRing): AsyncGenerator<Check> {
  const { signature, ...body } = receipt;
  yield {
    id: "receipt",
    label: "Receipt is signed by the shop",
    passed: await keys.verify(
      receipt.key_id,
      "countersign.receipt.v1",
      utf8(canonicalize(body as unknown as Json)),
      signature,
    ),
    detail: receipt.key_id,
  };
  const cartHash = await sha256Hex(utf8(canonicalize(receipt.cart)));
  yield {
    id: "cart",
    label: "Cart has not changed",
    passed: cartHash === receipt.cart_hash,
    detail: cartHash,
  };
  let previous = 0;
  const recorded: { [key: string]: Json }[] = [];
  for (const entry of receipt.entries) {
    const payload = JSON.parse(entry.payload_jcs) as { kind: string; data: never };
    recorded.push(payload.data);
    let error: string | null = null;
    if ((await sha256Hex(utf8(entry.payload_jcs))) !== entry.payload_hash) {
      error = "The contents do not match their hash";
    } else if (entry.seq <= previous) {
      error = "Entries are out of order";
    } else if (
      receipt.checkpoint &&
      entry.seq <= receipt.checkpoint.size &&
      !(await included(entry.entry_hash, entry.proof, receipt.checkpoint.root))
    ) {
      error = "The entry is missing from the published ledger";
    }
    error ??= await linkError(entry, keys);
    previous = entry.seq;
    yield {
      id: `entry-${entry.seq}`,
      label: `Entry ${entry.seq}: ${payload.kind}`,
      passed: error === null,
      detail: error ?? entry.entry_hash,
    };
  }
  if (receipt.consent) {
    const { method, proof } = receipt.consent;
    const proofHash = await sha256Hex(utf8(canonicalize(proof)));
    const matches = recorded.some(
      (data) => data.proof_hash === proofHash && data.cart_hash === receipt.cart_hash,
    );
    yield {
      id: "consent",
      label: "Consent matches the ledger",
      passed: matches,
      detail: proofHash,
    };
    if (method === "passkey") {
      yield {
        id: "passkey",
        label: "Passkey signed this cart",
        passed: await passkeySigned(proof).catch(() => false),
        detail: String(proof.credential_id),
      };
    }
  }
  if (receipt.checkpoint) {
    yield {
      id: "checkpoint",
      label: "Ledger checkpoint is signed",
      passed:
        receipt.checkpoint.chain === receipt.chain &&
        (await checkpointSigned(receipt.checkpoint, keys)),
      detail: receipt.checkpoint.root,
    };
  }
}

export interface ChainResult {
  checked: number;
  problem: string | null;
}

/** Check a whole public chain and every published checkpoint of it. */
export async function verifyChain(
  skeleton: Skeleton,
  keys: KeyRing,
  onProgress: (checked: number) => void = () => undefined,
): Promise<ChainResult> {
  let previous = GENESIS;
  for (const [index, link] of skeleton.links.entries()) {
    const fail = (problem: string) => ({
      checked: index,
      problem: `Entry ${index + 1}: ${problem}`,
    });
    if (link.seq !== index + 1) return fail("a number is missing");
    if (link.prev_hash !== previous) return fail("it does not follow the one before it");
    const error = await linkError(link, keys);
    if (error) return fail(error);
    previous = link.entry_hash;
    onProgress(index + 1);
  }
  const checked = skeleton.links.length;
  for (const checkpoint of skeleton.checkpoints) {
    const hashes = skeleton.links.slice(0, checkpoint.size).map((link) => link.entry_hash);
    const ok =
      checkpoint.chain === skeleton.chain &&
      hashes.length === checkpoint.size &&
      (await checkpointSigned(checkpoint, keys)) &&
      (await merkleRoot(hashes)) === checkpoint.root;
    if (!ok) return { checked, problem: `Checkpoint ${checkpoint.size} does not match the chain` };
  }
  return { checked, problem: null };
}
