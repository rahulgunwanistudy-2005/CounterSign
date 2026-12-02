"use client";

import Link from "next/link";

import { Ledger } from "@/components/ledger";
import { Hash, Loaded, Loading } from "@/components/states";
import { API, type Dispute, type Entry } from "@/lib/api";
import { DISPUTE_REASON, EVIDENCE, money, STATUS, time, words } from "@/lib/format";
import { useLive } from "@/lib/use-live";

interface Sentence {
  text: string;
  citations: number[];
  verdict: string;
  detail: string;
}

interface Report {
  kept: number;
  dropped: number;
  sentences: Sentence[];
}

interface Plan {
  source: string;
  ranked: { item: string; why: string }[];
  gaps: { item: string; why: string }[];
}

interface ModelCall {
  task: string;
  outcome: string;
  reason?: string;
  model?: string;
}

export function DisputePage({ id }: { id: string }) {
  const live = useLive<Dispute>(`/v1/console/disputes/${encodeURIComponent(id)}`, 5000);
  const orderId = live.state === "ready" ? live.data.order_id : null;
  const timeline = useLive<Entry[]>(orderId && `/v1/console/orders/${orderId}/timeline`, 5000);
  return (
    <Loaded live={live} what="the dispute">
      {(dispute) => {
        const report = dispute.verifier as Report | null;
        const plan = dispute.plan as Plan | null;
        const calls = dispute.model_calls as unknown as ModelCall[];
        return (
          <>
            <div className="stack">
              <h1>{DISPUTE_REASON[dispute.reason] ?? dispute.reason}</h1>
              <p className="lede">
                {money(dispute.amount, dispute.currency)} disputed on {time(dispute.opened_at)}
              </p>
              <div className="row">
                {dispute.has_packet && (
                  <a
                    className="button primary"
                    href={`${API}/v1/console/disputes/${dispute.id}/packet.pdf`}
                  >
                    Read the evidence PDF
                  </a>
                )}
                <Link className="button" href={`/console/orders/${dispute.order_id}`}>
                  See the sale
                </Link>
              </div>
            </div>

            <dl className="facts section">
              <div>
                <dt>Status at Stripe</dt>
                <dd>{STATUS[dispute.status] ?? dispute.status}</dd>
                {["won", "lost"].includes(dispute.status) && (
                  <dd className="small quiet">{dispute.outcome_source}</dd>
                )}
              </div>
              <div>
                <dt>Our step</dt>
                <dd>
                  {words(dispute.stage)} ({dispute.stages.indexOf(dispute.stage) + 1} of{" "}
                  {dispute.stages.length})
                </dd>
              </div>
              <div>
                <dt>Submitted</dt>
                <dd>{time(dispute.submitted_at)}</dd>
              </div>
              <div>
                <dt>Stripe deadline</dt>
                <dd>{time(dispute.due_by)}</dd>
              </div>
            </dl>

            <div className="columns main-first section">
              <div className="stack" style={{ gap: 48 }}>
                <section className="stack wide" aria-labelledby="claims">
                  <h2 id="claims">Every claim, checked</h2>
                  {!report ? (
                    <p>The claims have not been checked yet.</p>
                  ) : report.sentences.length ? (
                    <ol className="ledger">
                      {report.sentences.map((sentence, index) => (
                        <li key={index}>
                          <span className="seq">{sentence.citations.join(", ")}</span>
                          <div className="body">
                            <div className="line">
                              <span>{sentence.text}</span>
                              <span
                                className={`verdict ${sentence.verdict === "kept" ? "passed" : "failed"}`}
                              >
                                {sentence.verdict === "kept" ? "✓ Kept" : "✗ Dropped"}
                              </span>
                            </div>
                            {sentence.verdict !== "kept" && (
                              <p className="meta">{sentence.detail || words(sentence.verdict)}</p>
                            )}
                          </div>
                        </li>
                      ))}
                    </ol>
                  ) : (
                    <p>
                      No model was available, so the packet has no written story. The facts, the
                      documents and the signatures were submitted as they are.
                    </p>
                  )}
                </section>
                <section className="stack wide" aria-labelledby="entries">
                  <h2 id="entries">Ledger entries</h2>
                  {timeline.state === "ready" ? (
                    <Ledger entries={timeline.data} />
                  ) : (
                    <Loading what="ledger entries" />
                  )}
                </section>
              </div>
              <aside className="stack">
                {plan && (
                  <div className="panel stack">
                    <h2>Evidence plan</h2>
                    <p className="small quiet">
                      {plan.source === "playbook"
                        ? "Order set by our fixed playbook."
                        : "The model suggested an order. Fixed code chose what to include."}
                    </p>
                    <ol className="tight">
                      {plan.ranked.map((item) => (
                        <li key={item.item}>{EVIDENCE[item.item] ?? words(item.item)}</li>
                      ))}
                    </ol>
                    {dispute.missing.length > 0 && (
                      <p>
                        Missing:{" "}
                        {dispute.missing.map((item) => EVIDENCE[item] ?? words(item)).join(", ")}
                      </p>
                    )}
                  </div>
                )}
                {Object.keys(dispute.files).length > 0 && (
                  <div className="panel stack">
                    <h2>Files at Stripe</h2>
                    {Object.entries(dispute.files).map(([name, file]) => (
                      <p key={name}>
                        {EVIDENCE[name] ?? words(name)}
                        <br />
                        <Hash value={file} />
                      </p>
                    ))}
                  </div>
                )}
                {calls.length > 0 && (
                  <div className="panel stack">
                    <h2>Model calls</h2>
                    {calls.map((call, index) => (
                      <p key={index}>
                        {words(call.task)}: {call.model ?? words(call.outcome)}
                        {call.reason && <span className="small quiet"> ({call.reason})</span>}
                      </p>
                    ))}
                  </div>
                )}
              </aside>
            </div>
          </>
        );
      }}
    </Loaded>
  );
}
