import type { ReactNode } from "react";

import type { Case } from "@/lib/api";
import { describe, inr } from "@/lib/format";
import { STAMP, type Verdict } from "@/lib/verdict";

export interface SlipRow {
  label: ReactNode;
  value: ReactNode;
}

interface SlipProps {
  title: string;
  copy: string;
  rows: SlipRow[];
  total?: SlipRow;
  stamp?: { text: string; tone: string } | null;
  foot?: ReactNode;
  /** Play the stamp landing once, when a verdict arrives while the page is open. */
  landing?: boolean;
  label?: string;
}

/** The carbon copy from a duplicate bill book: what was promised, what came, what is owed. */
export function Slip({ title, copy, rows, total, stamp, foot, landing, label }: SlipProps) {
  return (
    <section className="slip" aria-label={label ?? title}>
      <div className="slip-head">
        <span className="slip-title">{title}</span>
        <span className="slip-copy">{copy}</span>
      </div>
      <dl className="slip-rows">
        {rows.map((row, index) => (
          <SlipLine key={index} row={row} />
        ))}
        {total ? (
          <div className="slip-total" style={{ display: "contents" }}>
            <SlipLine row={total} />
          </div>
        ) : null}
      </dl>
      {foot ? <p className="slip-foot">{foot}</p> : null}
      {stamp ? (
        <span className={`stamp stamp-${stamp.tone}`} data-landing={landing ? "true" : undefined}>
          {stamp.text}
        </span>
      ) : null}
    </section>
  );
}

function SlipLine({ row }: { row: SlipRow }) {
  return (
    <>
      <dt>{row.label}</dt>
      <dd>{row.value}</dd>
    </>
  );
}

/** The slip for a decided case, built only from what the server recorded. */
export function VerdictSlip({ view, landing }: { view: Case; landing?: boolean }) {
  const verdict = view.verdict as Verdict | null;
  if (!verdict) return null;
  const rows: SlipRow[] = [{ label: "Paid", value: view.amount_label }];
  for (const result of verdict.results) {
    rows.push({ label: `Promised: ${result.claim.label}`, value: delivered(result) });
  }
  if (!verdict.results.length) rows.push({ label: "Countable promises", value: "None found" });
  const refund = view.refunds[0];
  if (refund) {
    rows.push({ label: "From the creator's held share", value: refund.from_creator_label });
    rows.push({ label: "From the platform fee", value: refund.from_platform_label });
  }
  let total: SlipRow;
  if (verdict.outcome === "refund_owed" || view.refund) {
    total = {
      label: refund ? "Refunded" : "Refund owed",
      value: inr(refund?.amount ?? view.refund),
    };
  } else if (verdict.outcome === "creator_review" && verdict.proposed_refund) {
    total = { label: "Proposed refund", value: inr(verdict.proposed_refund) };
  } else {
    total = { label: "Refund", value: inr(0) };
  }
  return (
    <Slip
      title={`Case ${view.id.slice(-8)}`}
      copy="Buyer's copy"
      label="Verdict"
      rows={rows}
      total={total}
      stamp={stampFor(view, verdict)}
      landing={landing}
      foot={
        <>
          Decided by fixed rules ({verdict.rule}) under Rule 6(3) of the Consumer Protection
          (E-Commerce) Rules, 2020. No model can authorise a refund.
        </>
      }
    />
  );
}

function delivered(result: Verdict["results"][number]): string {
  if (result.status === "not_checkable") return "Could not measure";
  return `${describe(result.claim.unit, result.delivered)} delivered`;
}

function stampFor(view: Case, verdict: Verdict): { text: string; tone: string } {
  if (view.refunds.length) return { text: "Refunded", tone: "refund" };
  if (view.status === "kept_final") return { text: "Kept final", tone: "final" };
  if (view.status === "fixed") return { text: "Fixed", tone: "final" };
  if (view.status === "fixing") return { text: "Fix due", tone: "review" };
  return STAMP[verdict.outcome];
}
