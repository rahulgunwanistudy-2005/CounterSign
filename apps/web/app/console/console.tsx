"use client";

import Link from "next/link";
import { useState } from "react";

import { ProofMeter } from "@/components/proof";
import { Loaded } from "@/components/states";
import type { Console, OrderSummary } from "@/lib/api";
import {
  days,
  DISPUTE_REASON,
  inDays,
  money,
  OUTCOME,
  reasons,
  STATUS,
  TIER,
  time,
} from "@/lib/format";
import { useLive } from "@/lib/use-live";

const CHANNEL: Record<string, string> = { web: "Web shop", acp: "ACP", mcp: "MCP" };

const FIRST = 10;

function Sales({ orders }: { orders: OrderSummary[] }) {
  const [all, setAll] = useState(false);
  return (
    <>
      <div className="scroll" role="region" aria-label="Sales table" tabIndex={0}>
        <table className="sales stacked">
          <thead>
            <tr>
              <th scope="col">Sale</th>
              <th scope="col">Came in by</th>
              <th scope="col">Proof</th>
              <th scope="col">Payout</th>
            </tr>
          </thead>
          <tbody>
            {(all ? orders : orders.slice(0, FIRST)).map((order) => (
              <tr key={order.id}>
                <td>
                  <Link href={`/console/orders/${order.id}`}>{order.title}</Link>
                  <div className="small quiet number">
                    {money(order.amount, order.currency)} to {order.creator}
                    <br />
                    {time(order.paid_at)}
                  </div>
                </td>
                <td>
                  {CHANNEL[order.channel] ?? order.channel}
                  <div className="small quiet">{order.agent ?? "A person"}</div>
                </td>
                <td>
                  <ProofMeter
                    consent={order.consent}
                    delivered={order.delivered}
                    opened={order.opened}
                  />
                </td>
                <td>
                  {order.tier ? TIER[order.tier] : "Deciding"}
                  <div className="small quiet">{reasons(order.reasons)}</div>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {!all && orders.length > FIRST && (
        <button type="button" onClick={() => setAll(true)}>
          Show all {orders.length} sales
        </button>
      )}
    </>
  );
}

function Comparison({ orders }: { orders: OrderSummary[] }) {
  const lengths = orders
    .filter((order) => order.paid_at && order.policy_release_at)
    .map((order) => days(order.paid_at!, order.policy_release_at!));
  const held = orders.filter((order) => order.tier === "HOLD").length;
  const groups: [string, number][] = [
    ["24 hours", lengths.filter((length) => length < 2).length],
    ["3 days", lengths.filter((length) => length >= 2 && length < 5).length],
    ["7 days", lengths.filter((length) => length >= 5).length],
    ["On hold", held],
  ];
  const most = Math.max(...groups.map(([, count]) => count), 1);
  const average = lengths.reduce((sum, length) => sum + length, 0) / (lengths.length || 1);
  return (
    <div className="columns">
      <div className="stack">
        {lengths.length > 0 ? (
          <p>
            The {lengths.length} sales with a payout date wait {inDays(average)} on average. A flat
            hold would make every one of them wait 7 days.
          </p>
        ) : (
          <p>No sale has a payout date yet.</p>
        )}
        <p className="small quiet">
          These are test sales from the demo, not a forecast. Sales on hold have no payout date, so
          they are left out of the average.
        </p>
      </div>
      <dl className="dots" aria-label="Sales by payout time">
        {groups.map(([label, count]) => (
          <div className="lane" key={label}>
            <dt>{label}</dt>
            <dd className="bar" aria-hidden="true">
              <span style={{ width: `${(count / most) * 100}%` }} />
            </dd>
            <dd className="number">
              {count} {count === 1 ? "sale" : "sales"}
            </dd>
          </div>
        ))}
      </dl>
    </div>
  );
}

function Page({ data }: { data: Console }) {
  return (
    <>
      <dl className="facts">
        <div>
          <dt>Paid sales</dt>
          <dd>{data.paid_orders}</dd>
        </div>
        <div>
          <dt>Waiting to pay out</dt>
          <dd>{money(data.held_amount, "usd")}</dd>
        </div>
        <div>
          <dt>Paid to creators</dt>
          <dd>{money(data.released_amount, "usd")}</dd>
        </div>
        <div>
          <dt>Disputes answered</dt>
          <dd>
            {data.submitted_disputes} of {data.disputes.length}
          </dd>
        </div>
      </dl>

      <section className="stack wide section" aria-labelledby="sales">
        <h2 id="sales">Sales</h2>
        {data.orders.length ? (
          <Sales orders={data.orders} />
        ) : (
          <p>
            No sales in the last day. <Link href="/demo">Make one in the demo</Link>.
          </p>
        )}
      </section>

      <section className="stack wide section" aria-labelledby="payouts">
        <h2 id="payouts">Payouts by proof, next to a flat 7 day hold</h2>
        <Comparison orders={data.orders} />
      </section>

      <section className="stack wide section" aria-labelledby="disputes">
        <h2 id="disputes">Disputes</h2>
        {data.disputes.length ? (
          <div className="scroll" role="region" aria-label="Disputes table" tabIndex={0}>
            <table className="stacked">
              <thead>
                <tr>
                  <th scope="col">Reason</th>
                  <th scope="col">Amount</th>
                  <th scope="col">Opened</th>
                  <th scope="col">Status</th>
                </tr>
              </thead>
              <tbody>
                {data.disputes.map((dispute) => (
                  <tr key={dispute.id}>
                    <td>
                      <Link href={`/console/disputes/${dispute.id}`}>
                        {DISPUTE_REASON[dispute.reason] ?? dispute.reason}
                      </Link>
                    </td>
                    <td className="number">{money(dispute.amount, dispute.currency)}</td>
                    <td>{time(dispute.opened_at)}</td>
                    <td>
                      {STATUS[dispute.status] ?? dispute.status}
                      {["won", "lost"].includes(dispute.status) && (
                        <div className="small quiet">Stripe test-mode simulated outcome</div>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        ) : (
          <p>No disputes in the last day.</p>
        )}
      </section>

      <section className="stack wide section" aria-labelledby="requests">
        <h2 id="requests">What agents asked for</h2>
        <p className="quiet">
          Text from agents is never trusted. It is read once by a model that has no tools, and only
          a label comes out.
        </p>
        {data.requests.length ? (
          <div className="scroll" role="region" aria-label="Agent requests table" tabIndex={0}>
            <table className="stacked">
              <thead>
                <tr>
                  <th scope="col">Untrusted text</th>
                  <th scope="col">Read by</th>
                  <th scope="col">Rule decided</th>
                </tr>
              </thead>
              <tbody>
                {data.requests.map((request) => (
                  <tr key={request.id}>
                    <td>
                      <span className="tag">Untrusted</span>
                      <p className="quote" style={{ marginTop: 8 }}>
                        {request.text}
                      </p>
                      <p className="small quiet">{request.agent ?? "Unknown agent"}</p>
                    </td>
                    <td>{request.extractor}</td>
                    <td>
                      {OUTCOME[request.outcome] ?? request.outcome}, {money(request.amount, "usd")}
                      <div className="small quiet">{reasons(request.reasons)}</div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        ) : (
          <p>No requests in the last day.</p>
        )}
      </section>

      <section className="stack section" aria-labelledby="explore">
        <h2 id="explore">Ledger</h2>
        <p>
          Open any sale to read its entries. To check a whole shop&apos;s chain in your browser, go
          to <Link href="/trust">Trust</Link>.
        </p>
      </section>
    </>
  );
}

export function ConsolePage() {
  const live = useLive<Console>("/v1/console", 5000);
  return (
    <>
      <div className="stack" style={{ marginBottom: 32 }}>
        <h1>Console</h1>
        <p className="lede">
          What a creator sees: the last day of sales across the demo shops. Buyer emails are masked.
        </p>
      </div>
      <Loaded live={live} what="sales">
        {(data) => <Page data={data} />}
      </Loaded>
    </>
  );
}
