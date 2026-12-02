import { get, type Schema } from "./api";

/** Solve the demo's small puzzle in the browser. Takes well under a second. */
export async function solvePuzzle(): Promise<{ challenge: string; answer: string }> {
  const { challenge, bits } = await get<Schema["Puzzle"]>("/v1/demo/puzzle");
  const encoder = new TextEncoder();
  for (let number = 0; ; number += 1) {
    const answer = String(number);
    const hash = await crypto.subtle.digest("SHA-256", encoder.encode(`${challenge}.${answer}`));
    if (new DataView(hash).getUint32(0) >>> (32 - bits) === 0) return { challenge, answer };
  }
}
