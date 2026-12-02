import { describe, expect, it } from "vitest";

import { canonicalize, KeyRing, verifyChain, verifyReceipt } from "../src/index";
import type { Check, Jwks, Receipt, Skeleton } from "../src/index";
import saved from "./fixture.json";

interface Fixture {
  keys: Jwks;
  receipt: Receipt;
  skeleton: Skeleton;
}

// Written by tests/integration/test_ts_fixture.py, so Python and TypeScript must agree.
const load = () => structuredClone(saved) as unknown as Fixture;

async function run(fixture: Fixture): Promise<Check[]> {
  const checks: Check[] = [];
  for await (const check of verifyReceipt(fixture.receipt, await KeyRing.from(fixture.keys))) {
    checks.push(check);
  }
  return checks;
}

const failed = async (fixture: Fixture) =>
  (await run(fixture)).filter((check) => !check.passed).map((check) => check.id);

describe("receipt", () => {
  it("accepts a receipt made by the Python service", async () => {
    const checks = await run(load());
    expect(checks.filter((check) => !check.passed)).toEqual([]);
    expect(checks.map((check) => check.id)).toContain("passkey");
  });

  const tampering: [string, (fixture: Fixture) => void, string][] = [
    ["a changed price", (f) => void (f.receipt.cart.total = 1), "cart"],
    ["a changed amount", (f) => void (f.receipt.order.amount = 1), "receipt"],
    [
      "a changed ledger fact",
      (f) => {
        const entry = f.receipt.entries[1]!;
        entry.payload_jcs = entry.payload_jcs.replace("1900", "1901");
      },
      "entry-2",
    ],
    [
      "a signature moved from another entry",
      (f) => void (f.receipt.entries[0]!.signature = f.receipt.entries[1]!.signature),
      "entry-1",
    ],
    ["a swapped proof", (f) => void (f.receipt.entries[0]!.proof = []), "entry-1"],
    [
      "a checkpoint for another chain",
      (f) => void (f.receipt.checkpoint!.chain = "cr_x"),
      "checkpoint",
    ],
    ["a stronger consent label", (f) => void (f.receipt.consent!.proof.nonce = "AAAA"), "passkey"],
    ["an unknown signer", (f) => void (f.keys.keys = []), "receipt"],
    [
      "a swapped passkey signature",
      (f) => {
        const proof = f.receipt.consent!.proof;
        proof.signature = String(proof.signature).slice(0, -2) + "AA";
      },
      "passkey",
    ],
  ];
  it.each(tampering)("notices %s", async (_, change, id) => {
    const fixture = load();
    change(fixture);
    expect(await failed(fixture)).toContain(id);
  });

  it("does not accept a key that borrows a trusted id", async () => {
    const fixture = load();
    fixture.keys.keys[0]!.x = "A".repeat(43);
    expect(await failed(fixture)).toContain("receipt");
  });
});

describe("chain", () => {
  const check = async (fixture: Fixture) =>
    verifyChain(fixture.skeleton, await KeyRing.from(fixture.keys));

  it("accepts the full chain and its checkpoints", async () => {
    const fixture = load();
    expect(fixture.skeleton.checkpoints.length).toBeGreaterThan(0);
    expect(await check(fixture)).toEqual({ checked: fixture.skeleton.links.length, problem: null });
  });

  it("notices a removed, reordered or cut off entry", async () => {
    const removed = load();
    removed.skeleton.links.splice(2, 1);
    expect((await check(removed)).problem).toContain("Entry 3");
    const swapped = load();
    swapped.skeleton.links.reverse();
    expect((await check(swapped)).problem).toContain("Entry 1");
    const cut = load();
    cut.skeleton.links.length = 2;
    expect((await check(cut)).problem).toContain("Checkpoint");
  });
});

describe("canonical JSON", () => {
  it("sorts keys and refuses fractions", () => {
    expect(canonicalize({ b: [1, null], a: "€\n" })).toBe('{"a":"€\\n","b":[1,null]}');
    expect(() => canonicalize(0.5)).toThrow();
  });
});
