import type { Metadata } from "next";
import Link from "next/link";
import type { CSSProperties } from "react";

import { REPOSITORY } from "@/lib/api";

export const metadata: Metadata = { title: "How it works" };

const OUTCOMES = [
  [
    "Every counted promise is met",
    "The sale stays final. The payout goes back on its 7-day schedule.",
  ],
  ["A promise is short by 10% or more", "Full refund, from the creator's held share first."],
  [
    "A promise is short by less than 10%",
    "A refund of the missing share, rounded up to the paisa.",
  ],
  ["The file holds nothing usable", "Full refund."],
  [
    "No countable promise, or only a model found it",
    "The creator decides, with the evidence in front of them.",
  ],
  [
    "A sale over ₹10,000, a report after 7 days, or a payout already released",
    "The creator decides. The rule's proposed amount is shown.",
  ],
];

const TOOLS = [
  ["list_stores, list_products", "Browse what is for sale"],
  ["read_listing_promises", "The countable promises in a listing, with their exact words"],
  ["report_problem", "Open a report with the buyer's order link. The agent cannot name an amount."],
  ["get_case", "Steps, verdict and refund for the latest report"],
  ["check_listing_before_publishing", "For creators: the buyer's check, with no money moved"],
];

export default function HowItWorks() {
  return (
    <div className="stack" style={{ "--gap": "0" } as CSSProperties}>
      <h1>How CounterSign decides</h1>
      <p className="lede" style={{ marginTop: "1.25rem" }}>
        A refund is a fact about two things that do not change after the sale: the listing the buyer
        paid for and the file they received. CounterSign reads both, counts, and lets fixed code
        decide.
      </p>

      <section className="section stack" aria-labelledby="rule">
        <h2 id="rule">The rule</h2>
        <p>
          Rule 6(3) of the Consumer Protection (E-Commerce) Rules, 2020 stops a seller from refusing
          a refund for goods that are not as advertised, whatever the store policy says. CounterSign
          turns “as advertised” into something countable: templates, presets, LUTs, fonts, icons,
          images, mockups, pages, slides, tracks, videos, rows and minutes of runtime.
        </p>
        <div className="table-wrap">
          <table>
            <thead>
              <tr>
                <th scope="col">When the file and the listing are compared</th>
                <th scope="col">What happens</th>
              </tr>
            </thead>
            <tbody>
              {OUTCOMES.map(([when, then]) => (
                <tr key={when}>
                  <td>{when}</td>
                  <td>{then}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>

      <section className="section columns-even" aria-labelledby="reading">
        <div className="stack">
          <h2 id="reading">Reading the listing</h2>
          <p>
            A rule-based reader finds numbers next to the nouns creators use: “50 Canva templates”,
            “over 3 hours of video”, “a dozen fonts”. It skips prices, ratios, years, ranges, “up
            to”, “each template uses 2 fonts” and anything marked “not included”.
          </p>
          <p>
            A model may also point at quotes. Code finds the quote in the listing and reads the
            whole field again. If the rules read the same number there, the promise counts. If only
            the model saw it, it can keep a sale final but never refund one.
          </p>
        </div>
        <div className="stack">
          <h2>Counting the file</h2>
          <p>
            The inspector opens the delivered bytes in memory and never runs anything. It reads zip
            archives (with limits on size, depth, entries and compression ratio), PDF pages and the
            links inside them, slides, document pages, spreadsheet rows, fonts, LUT cubes, presets,
            images, MP4 runtime and audio length.
          </p>
          <p>
            Each file is identified by its bytes, not its name. Copies count once, a renamed file
            that is not what it claims is set aside, and Mac and Windows junk is ignored. When a
            unit can be counted two ways, the larger count wins, because that reading is kinder to
            the creator.
          </p>
        </div>
      </section>

      <section className="section stack" aria-labelledby="money">
        <h2 id="money">Where the money comes from</h2>
        <p>
          The creator&apos;s share of each sale is sent as a Razorpay Route transfer held for 7
          days. A report pauses that hold. A refund reverses the creator&apos;s transfer first and
          then refunds the buyer, so the platform does not pay for a broken promise.
        </p>
        <div className="table-wrap">
          <table>
            <tbody>
              <tr>
                <th scope="row">Price paid</th>
                <td className="number">₹1,499</td>
              </tr>
              <tr>
                <th scope="row">Platform fee, 10%</th>
                <td className="number">₹149.90</td>
              </tr>
              <tr>
                <th scope="row">Creator&apos;s held share</th>
                <td className="number">₹1,349.10</td>
              </tr>
              <tr>
                <th scope="row">Full refund: reversed from the creator</th>
                <td className="number">₹1,349.10</td>
              </tr>
              <tr>
                <th scope="row">Full refund: returned from the platform fee</th>
                <td className="number">₹149.90</td>
              </tr>
            </tbody>
          </table>
        </div>
        <p className="small quiet">
          Every Razorpay call is check-then-act on a key built from the amount refunded before it,
          so a timeout or a crash never refunds twice.
        </p>
      </section>

      <section className="section columns-even" aria-labelledby="agents">
        <div className="stack">
          <h2 id="agents">Seven agents on a durable queue</h2>
          <p>
            Each agent is a job in Postgres. Note reader, hold keeper, listing reader and file
            inspector start together. The refund rule starts when the listing and the file are both
            read, and the writer and treasurer follow it. A step saves its result, its timing and a
            signed ledger entry in one transaction, so a crash picks up where it stopped and a
            finished step never runs twice.
          </p>
          <p>
            Every model call has a fixed fallback. With no model at all, the rules read the note and
            the listing and a template writes the explanation. The page says which one did the work.
          </p>
        </div>
        <div className="stack">
          <h2>A ledger anyone can check</h2>
          <p>
            Every sale, delivery, hold, report step and refund is an entry in the creator&apos;s
            hash chain, signed with Ed25519 and covered by signed Merkle checkpoints. The database
            refuses to edit or delete entries.
          </p>
          <p>
            A receipt carries an order&apos;s entries, their proofs and the hashes of the listing
            and file. <Link href="/receipt">Check one in your browser</Link>, or offline with the
            Python tool in the repository.
          </p>
        </div>
      </section>

      <section className="section stack" aria-labelledby="zyrelyx">
        <h2 id="zyrelyx">Adding it to Zyrelyx</h2>
        <p>
          The platform needs three things: send its Razorpay webhooks to CounterSign, publish each
          listing version when it changes, and put one button on the order page. Agents get the same
          actions over MCP at <code>/mcp</code>, with an agent key the platform issues.
        </p>
        <div className="table-wrap">
          <table>
            <thead>
              <tr>
                <th scope="col">MCP tool</th>
                <th scope="col">What it does</th>
              </tr>
            </thead>
            <tbody>
              {TOOLS.map(([name, what]) => (
                <tr key={name}>
                  <td>
                    <code>{name}</code>
                  </td>
                  <td>{what}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>

      <section className="section stack" aria-labelledby="results">
        <h2 id="results">Measured results</h2>
        <p>
          Every number about accuracy, wrongful refunds, attacks and speed comes from an evaluation
          you can run yourself with one command. The figures, the data and the commands are in{" "}
          <a href={`${REPOSITORY}/blob/main/evals/RESULTS.md`}>evals/RESULTS.md</a>.
        </p>
      </section>
    </div>
  );
}
