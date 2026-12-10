import type { Jwks, Receipt } from "@countersign/verify";
import specimen from "@countersign/verify/specimen";
import Link from "next/link";

import { ReceiptCheck } from "@/components/receipt-check";
import { REPOSITORY } from "@/lib/api";

const receipt = specimen.receipt as unknown as Receipt;
const keys = specimen.keys as Jwks;

export default function Home() {
  return (
    <>
      <div className="columns hero">
        <div className="stack" style={{ gap: 24 }}>
          <h1>When an AI agent buys from you, keep proof that the buyer said yes.</h1>
          <p className="lede">
            Countersign lets a creator&apos;s shop sell files to AI agents. It records what the
            buyer signed and what they received, answers chargebacks with that record, and pays the
            creator sooner when the proof is strong.
          </p>
          <div className="row">
            <Link className="button primary" href="/demo">
              Run the demo
            </Link>
            <Link className="button" href="/console">
              Open the console
            </Link>
          </div>
          <p className="small quiet">
            The receipt on this page came from our tests. Your browser checks its signatures and
            hashes while you read.
          </p>
          <section className="stack" style={{ marginTop: 48 }} aria-labelledby="problem">
            <h2 id="problem">The problem</h2>
            <p>
              An agent buys a file. Weeks later the cardholder says they never agreed to it. The
              creator has no signature, no delivery record and no time to write a reply, so they
              lose the sale and pay a dispute fee. Platforms protect themselves by holding every
              payout for the same number of days, including the sales that were never at risk.
            </p>
          </section>
          <section className="stack" style={{ marginTop: 32 }} aria-labelledby="tiers">
            <h2 id="tiers">Better proof, faster payout</h2>
            <p>
              A fixed, tested rule picks the payout time from the evidence in the ledger. No AI
              model has a say in it.
            </p>
            <div className="scroll">
              <table>
                <thead>
                  <tr>
                    <th scope="col">Paid after</th>
                    <th scope="col">What the ledger must show</th>
                  </tr>
                </thead>
                <tbody>
                  <tr>
                    <td className="number">24 hours</td>
                    <td>
                      The buyer signed the cart, the file was delivered and opened, the card risk is
                      normal, and the shop has a track record.
                    </td>
                  </tr>
                  <tr>
                    <td className="number">3 days</td>
                    <td>
                      The buyer signed or confirmed by email and the file was delivered, but one of
                      the other signals above is missing.
                    </td>
                  </tr>
                  <tr>
                    <td className="number">7 days</td>
                    <td>
                      No consent yet, or a buyer who has disputed before. This matches a flat 7 day
                      hold.
                    </td>
                  </tr>
                  <tr>
                    <td>On hold</td>
                    <td>
                      An open or lost dispute, a fraud warning, a risky card, or a file that was not
                      delivered.
                    </td>
                  </tr>
                </tbody>
              </table>
            </div>
          </section>
        </div>
        <ReceiptCheck receipt={receipt} keys={keys} title="Specimen receipt" automatic />
      </div>

      <section className="section stack" aria-labelledby="works">
        <h2 id="works">How it fits together</h2>
        <figure className="map">
          <div className="stage">
            <h3>Buyers come in through</h3>
            <ul>
              <li>ACP checkout for agents</li>
              <li>MCP tools for agents</li>
              <li>UCP profile for discovery</li>
              <li>AP2 signed mandates</li>
              <li>A normal web checkout</li>
            </ul>
          </div>
          <div className="stage core">
            <h3>Countersign</h3>
            <ul>
              <li>Checkout and delivery</li>
              <li>Passkey and email consent</li>
              <li>Signed, hash-chained ledger</li>
              <li>Payout rules</li>
              <li>Refund rules</li>
              <li>Dispute packet builder</li>
              <li>Claim checker</li>
              <li>Durable job queue</li>
            </ul>
          </div>
          <div className="stage">
            <h3>It works with</h3>
            <ul>
              <li>Stripe Payments and Radar</li>
              <li>Stripe Connect transfers</li>
              <li>Stripe Disputes and Files</li>
              <li>Any language model, to read and draft only</li>
              <li>Postgres</li>
            </ul>
          </div>
        </figure>
      </section>

      <section className="section stack" aria-labelledby="check">
        <h2 id="check">Check our work</h2>
        <ul className="bullets">
          <li>
            <Link href="/trust">Verify a whole ledger</Link> in your browser against the published
            keys.
          </li>
          <li>
            <Link href="/connect">Point your own agent</Link> at the shop over MCP or ACP.
          </li>
          <li>
            <a href={REPOSITORY}>Read the code</a>, the tests and the measured results.
          </li>
        </ul>
      </section>
    </>
  );
}
