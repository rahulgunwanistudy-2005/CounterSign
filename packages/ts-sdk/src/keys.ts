import { verifyAsync } from "@noble/ed25519";

import { concat, fromBase64Url, sha256Hex, utf8, type Bytes } from "./bytes";
import type { Jwks } from "./types";

export type Purpose =
  "countersign.entry.v1" | "countersign.checkpoint.v1" | "countersign.receipt.v1";

/** Trusted public keys. A key id is the hash of the key, so a key cannot borrow another's id. */
export class KeyRing {
  private constructor(private readonly keys: Map<string, Bytes>) {}

  static async from(jwks: Jwks): Promise<KeyRing> {
    const keys = new Map<string, Bytes>();
    for (const jwk of jwks.keys) {
      if (jwk.kty !== "OKP" || jwk.crv !== "Ed25519") continue;
      const raw = fromBase64Url(jwk.x);
      keys.set(`ed25519-${(await sha256Hex(raw)).slice(0, 16)}`, raw);
    }
    return new KeyRing(keys);
  }

  get ids(): string[] {
    return [...this.keys.keys()];
  }

  async verify(id: string, purpose: Purpose, body: Bytes, signature: string): Promise<boolean> {
    const key = this.keys.get(id);
    if (!key) return false;
    const message = concat(utf8(purpose), new Uint8Array(1), body);
    try {
      return await verifyAsync(fromBase64Url(signature), message, key);
    } catch {
      return false;
    }
  }
}
