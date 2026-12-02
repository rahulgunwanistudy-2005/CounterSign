import type { Metadata } from "next";

import { REPOSITORY } from "@/lib/api";

import { Chains, Keys } from "./trust";

export const metadata: Metadata = {
  title: "Trust",
  description: "Public keys, ledger checkpoints and how to verify everything yourself.",
};

const THREATS = [
  "Someone edits or deletes a ledger entry. Every later hash breaks, the database refuses updates, and published checkpoints stop matching.",
  "An agent lies about what the buyer agreed to. Consent only counts when the buyer signs the exact cart. The agent never receives that link.",
  "An agent message tells the shop to send money. The text can only become a label. A fixed rule decides refunds and payouts.",
  "A model invents a fact for a dispute. Each sentence must cite entries that contain the fact, or it is dropped.",
  "We lose our signing key. Receipts name their key, so a replaced key stays listed for old receipts. We cannot protect against someone who holds the live key.",
  "We rewrite our own history. Save a checkpoint today and compare it later. Without a saved copy, you are trusting us for that part.",
];

export default function Trust() {
  return (
    <>
      <div className="stack">
        <h1>Do not take our word for it</h1>
        <p className="lede">
          Every entry is signed and linked to the one before it. You can check all of that here or
          on your own computer.
        </p>
      </div>

      <section className="section stack wide" aria-labelledby="chains">
        <h2 id="chains">Check a whole ledger</h2>
        <p>
          This loads the hashes and signatures for one shop, with no buyer data, and checks each one
          in your browser.
        </p>
        <Chains />
      </section>

      <section className="section stack wide" aria-labelledby="keys">
        <h2 id="keys">Public keys</h2>
        <p>Save these if you want to check receipts without trusting this site later.</p>
        <Keys />
      </section>

      <section className="section stack wide" aria-labelledby="offline">
        <h2 id="offline">Check a receipt offline</h2>
        <p>Download a receipt and the keys, disconnect, then run our small command.</p>
        <pre tabIndex={0}>uv run python -m tools.verify_receipt receipt.json --keys keys.json</pre>
        <p>
          The code is in <a href={REPOSITORY}>the repository</a>. The browser check and this command
          are two separate programs that must agree.
        </p>
      </section>

      <section className="section stack" aria-labelledby="threats">
        <h2 id="threats">What could go wrong</h2>
        <ul className="bullets">
          {THREATS.map((threat) => (
            <li key={threat}>{threat}</li>
          ))}
        </ul>
        <p className="quiet">
          A won or lost dispute on this site is a Stripe test-mode simulated outcome. It does not
          predict what a bank would decide.
        </p>
      </section>
    </>
  );
}
