import type { Metadata } from "next";

import { ReceiptLookup } from "./lookup";

export const metadata: Metadata = { title: "Check a receipt" };

export default function Page() {
  return (
    <div className="columns">
      <div className="stack">
        <h1>Check a receipt</h1>
        <p className="lede">
          Every order has a signed receipt: its ledger entries, a proof that each sits in the
          creator&apos;s signed ledger, the hash of the listing as bought and the hash of the file
          as delivered. Anyone can check it, here or offline.
        </p>
        <ReceiptLookup />
      </div>
      <div className="panel stack">
        <h2 style={{ fontSize: "var(--step-1)" }}>Offline, without this site</h2>
        <p className="small">
          Save the receipt and the public keys from <code>/.well-known/countersign-keys.json</code>,
          then run:
        </p>
        <pre className="hash" style={{ whiteSpace: "pre-wrap", margin: 0 }}>
          python -m tools.verify_receipt receipt.json --keys keys.json
        </pre>
      </div>
    </div>
  );
}
