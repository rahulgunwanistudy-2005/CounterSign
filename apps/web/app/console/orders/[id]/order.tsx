"use client";

import Link from "next/link";

import { Ledger } from "@/components/ledger";
import { PayoutAxis, ProofMeter } from "@/components/proof";
import { Hash, Loaded, Loading } from "@/components/states";
import type { Entry, Order, Schema } from "@/lib/api";
import { DISPUTE_REASON, money, reasons } from "@/lib/format";
import { useLive } from "@/lib/use-live";

function Trace({ id }: { id: string }) {
  const trace = useLive<Schema["SpanView"][]>(`/v1/console/traces/${id}`);
  return (
    <Loaded live={trace} what="the trace">
      {(spans) => {
        if (!spans.length) return <p className="quiet">No trace was saved for this sale.</p>;
        const start = Math.min(...spans.map((span) => Date.parse(span.started_at)));
        const end = Math.max(
          ...spans.map((span) => Date.parse(span.started_at) + span.duration_ms),
        );
        const percent = (value: number) => `${(value / Math.max(end - start, 1)) * 100}%`;
        return (
          <ol className="waterfall">
            {spans.map((span) => (
              <li key={span.id}>
                <span>
                  {span.name}
                  {span.status === "ERROR" && <span className="quiet"> (failed)</span>}
                </span>
                <span className="track" aria-hidden="true">
                  <span
                    style={{
                      left: percent(Date.parse(span.started_at) - start),
                      width: percent(span.duration_ms),
                    }}
                  />
                </span>
                <span className="number">{Math.round(span.duration_ms)} ms</span>
              </li>
            ))}
          </ol>
        );
      }}
    </Loaded>
  );
}

export function OrderPage({ id }: { id: string }) {
  const path = `/v1/console/orders/${encodeURIComponent(id)}`;
  const order = useLive<Order>(path, 5000);
  const timeline = useLive<Entry[]>(`${path}/timeline`, 5000);
  return (
    <Loaded live={order} what="the sale">
      {(data) => (
        <>
          <div className="stack">
            <h1>{data.title}</h1>
            <p className="lede">
              {money(data.amount, data.currency)} to {data.creator}, bought by{" "}
              {data.agent ? `${data.agent} for ${data.buyer}` : data.buyer}
            </p>
            <Link href={`/r/${data.id}`}>Verify the receipt</Link>
          </div>
          <div className="columns main-first section">
            <section className="stack" aria-labelledby="ledger">
              <h2 id="ledger">Ledger entries</h2>
              {timeline.state === "ready" ? (
                <Ledger entries={timeline.data} />
              ) : (
                <Loading what="ledger entries" />
              )}
            </section>
            <aside className="stack">
              <div className="panel stack">
                <h2>Payout</h2>
                {data.tier ? (
                  <PayoutAxis
                    tier={data.tier}
                    paidAt={data.paid_at}
                    releaseAt={data.policy_release_at}
                  />
                ) : (
                  <p>Deciding</p>
                )}
                <p className="small">Because {reasons(data.reasons)}.</p>
                {data.transfer && (
                  <p className="small">
                    Sent {money(data.transfer.amount, data.currency)} as{" "}
                    <Hash value={data.transfer.id} />
                  </p>
                )}
              </div>
              <div className="panel stack">
                <h2>Proof</h2>
                <ProofMeter
                  consent={data.consent}
                  delivered={data.delivered}
                  opened={data.opened}
                />
                {data.files.map((file) => (
                  <div key={file.id} className="wide">
                    <p>{file.filename}</p>
                    <p className="small quiet">
                      SHA-256 of this buyer&apos;s copy: <Hash value={file.sha256} />
                    </p>
                  </div>
                ))}
                <p className="small">
                  Opened {data.access_count} {data.access_count === 1 ? "time" : "times"}
                </p>
              </div>
              {data.refunds.length + data.disputes.length > 0 && (
                <div className="panel stack">
                  <h2>Problems</h2>
                  {data.refunds.map((refund) => (
                    <p key={refund.at}>
                      {money(refund.amount, data.currency)} refunded: {reasons([refund.reason])}
                    </p>
                  ))}
                  {data.disputes.map((dispute) => (
                    <Link key={dispute.id} href={`/console/disputes/${dispute.id}`}>
                      {DISPUTE_REASON[dispute.reason] ?? dispute.reason}
                    </Link>
                  ))}
                </div>
              )}
            </aside>
          </div>
          {data.trace_id && (
            <section className="stack wide section" aria-labelledby="trace">
              <h2 id="trace">Where the time went</h2>
              <Trace id={data.trace_id} />
            </section>
          )}
        </>
      )}
    </Loaded>
  );
}
