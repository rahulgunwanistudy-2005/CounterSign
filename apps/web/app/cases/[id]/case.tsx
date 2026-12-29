"use client";

import Link from "next/link";
import { type CSSProperties, useState } from "react";

import { AgentTrace } from "@/components/agent-trace";
import { InspectionList } from "@/components/inspection-list";
import { Ledger } from "@/components/ledger";
import { ListingCopy } from "@/components/listing-copy";
import { Slip, VerdictSlip } from "@/components/slip";
import { Loading, Problem, Rail } from "@/components/states";
import type { Case } from "@/lib/api";
import { tokenForCase } from "@/lib/buyer";
import { useBrowser } from "@/lib/client";
import { describe, moment, REASONS, STATUS } from "@/lib/format";
import type { ClaimsReading, Inspection, Verdict } from "@/lib/verdict";
import { useLive } from "@/lib/use-live";

const MOVING = new Set(["checking", "refunding"]);

function pace(view: Case): number {
  const moving =
    MOVING.has(view.status) ||
    view.steps.some((step) => step.status !== "done" && step.status !== "waiting");
  return moving ? 700 : 4000;
}

export function CasePage({ id }: { id: string }) {
  const token = useBrowser(() => tokenForCase(id) ?? "");
  const view = useLive<Case>(
    token === undefined ? null : `/v1/cases/${id}`,
    pace,
    token || undefined,
  );
  // The stamp lands only for a verdict that arrives while this page is open.
  const [openedAt] = useState(() => Date.now());
  if (view.state === "loading") return <Loading what="the report" />;
  if (view.state === "error") return <Problem message={view.message} retry={view.retry} />;
  const decided = view.data.decided_at ? Date.parse(view.data.decided_at) : 0;
  return <CaseView view={view.data} landing={decided > openedAt - 1500} />;
}

function CaseView({ view, landing }: { view: Case; landing: boolean }) {
  const verdict = view.verdict as Verdict | null;
  const claims = view.claims as ClaimsReading | null;
  const inspection = view.inspection as Inspection | null;
  const status = STATUS[view.status];
  const explanation = view.explanation as { buyer: string; creator: string } | null;
  const reading = view.note_reading as { topic: string; summary: string } | null;
  return (
    <div className="stack" style={{ "--gap": "2.5rem" } as CSSProperties}>
      <header className="stack" style={{ "--gap": "0.8rem" } as CSSProperties}>
        <p className="small quiet">
          Report on order {view.order_id} from {view.creator.name}, opened {moment(view.opened_at)}
        </p>
        <h1 style={{ fontSize: "var(--step-4)" }}>{view.product}</h1>
        <div style={{ display: "flex", gap: "0.75rem", flexWrap: "wrap", alignItems: "center" }}>
          <span className="state" data-tone={status?.tone}>
            {status?.label ?? view.status}
          </span>
          <Rail simulated={view.simulated} />
        </div>
      </header>

      <section className="columns" aria-label="The check">
        <div className="stack">
          <h2 style={{ fontSize: "var(--step-2)" }}>The agents</h2>
          <AgentTrace steps={view.steps} />
        </div>
        <div className="stack" style={{ "--gap": "1.25rem" } as CSSProperties}>
          {verdict ? (
            <VerdictSlip view={view} landing={landing} />
          ) : (
            <Slip
              title={`Case ${view.id.slice(-8)}`}
              copy="Buyer's copy"
              rows={[
                { label: "Paid", value: view.amount_label },
                {
                  label: "Listing",
                  value: claims ? `${claims.claims.length} promises found` : "Reading",
                },
                { label: "File", value: inspection ? "Counted" : "Counting" },
              ]}
              foot="The rule decides once the listing and the file are both read."
            />
          )}
          {explanation ? <p style={{ fontSize: "var(--step-1)" }}>{explanation.buyer}</p> : null}
          {verdict?.reasons.length ? (
            <p className="small quiet">
              Why: {verdict.reasons.map((reason) => REASONS[reason] ?? reason).join("; ")}.
            </p>
          ) : null}
        </div>
      </section>

      {verdict?.results.length ? (
        <section className="stack" aria-labelledby="counted">
          <h2 id="counted" style={{ fontSize: "var(--step-2)" }}>
            Promised and counted
          </h2>
          {verdict.results.map((result) => (
            <div key={result.claim.unit} className="tally">
              <div>
                <span className="count">{describe(result.claim.unit, result.claim.amount)}</span>
                <span className="quiet">promised in “{result.claim.quotes[0]?.text}”</span>
              </div>
              <div className={result.status === "short" ? "short" : undefined}>
                <span className="count">
                  {result.status === "not_checkable"
                    ? "Unclear"
                    : describe(result.claim.unit, result.delivered)}
                </span>
                <span className="quiet">
                  {result.status === "met" ? "counted, promise kept" : null}
                  {result.status === "short" ? "counted, promise not kept" : null}
                  {result.status === "not_checkable"
                    ? "part of the file could not be measured"
                    : null}
                </span>
              </div>
            </div>
          ))}
        </section>
      ) : null}

      <section className="columns-even" aria-label="Evidence">
        <div className="stack">
          <h2 style={{ fontSize: "var(--step-2)" }}>The listing as bought</h2>
          <ListingCopy listing={view.listing} claims={claims?.claims ?? []} />
          <p className="small quiet">
            Marked words are the promises the rule counted. A promise only a model found is marked
            in amber and cannot refund by itself.
          </p>
        </div>
        <div className="stack">
          <h2 style={{ fontSize: "var(--step-2)" }}>What the buyer wrote</h2>
          <blockquote className="listing-copy" style={{ margin: 0 }}>
            {view.note}
          </blockquote>
          {reading ? (
            <p className="small quiet">
              Read as “{reading.topic.replaceAll("_", " ")}”. Shown to the creator, never used to
              decide.
            </p>
          ) : null}
          {inspection ? <InspectionList inspection={inspection} /> : null}
        </div>
      </section>

      <Money view={view} />

      <section className="stack" aria-label="Records">
        <Ledger entries={view.entries} />
        <p>
          <Link href={`/receipt/${view.order_id}`}>Check the signed receipt in your browser</Link>
          {" or "}
          <Link href={`/console/${view.creator.handle}`}>see the creator&apos;s side</Link>
        </p>
      </section>
    </div>
  );
}

function Money({ view }: { view: Case }) {
  const payout = view.payout;
  if (!payout && !view.refunds.length) return null;
  return (
    <section className="stack" aria-labelledby="money">
      <h2 id="money" style={{ fontSize: "var(--step-2)" }}>
        Money
      </h2>
      <ul className="rule-list">
        {view.refunds.map((refund) => (
          <li key={refund.razorpay_refund}>
            Refund {refund.amount_label} on Razorpay,{" "}
            <span className="hash">{refund.razorpay_refund}</span>, {refund.status}.{" "}
            {refund.from_creator_label} came back from the creator&apos;s held share
            {refund.reversal_id ? (
              <>
                {" "}
                by transfer reversal <span className="hash">{refund.reversal_id}</span>
              </>
            ) : null}
            , and {refund.from_platform_label} from the platform fee.
          </li>
        ))}
        {payout ? (
          <li>
            Creator&apos;s share {payout.amount_label}, paid by{" "}
            {payout.mode === "route" ? "Razorpay Route" : "the platform ledger"}
            {payout.transfer_id ? (
              <>
                {" "}
                (<span className="hash">{payout.transfer_id}</span>)
              </>
            ) : null}
            .{" "}
            {payout.reversed >= payout.amount
              ? "All of it went back to the buyer, so nothing is paid out."
              : payout.released_at
                ? `Released ${moment(payout.released_at)}.`
                : payout.hold_until
                  ? `Held until ${moment(payout.hold_until)}.`
                  : "Held while the report is open."}
          </li>
        ) : null}
      </ul>
    </section>
  );
}
