"use client";

import Link from "next/link";
import type { CSSProperties } from "react";

import { Loading, Problem, Rail } from "@/components/states";
import type { Console } from "@/lib/api";
import { duration, moment, STATUS } from "@/lib/format";
import { useLive } from "@/lib/use-live";

import { CaseActions } from "./case-actions";
import { ListingCheck } from "./listing-check";

export function ConsolePage({ handle }: { handle: string }) {
  const view = useLive<Console>(`/v1/console/${handle}`, 3000);
  if (view.state === "loading") return <Loading what="the console" />;
  if (view.state === "error") return <Problem message={view.message} retry={view.retry} />;
  const { creator, stats, orders, cases, products } = view.data;
  const waiting = cases.filter((item) => item.status === "review" || item.status === "fixing");
  return (
    <div className="stack" style={{ "--gap": "3rem" } as CSSProperties}>
      <header className="stack" style={{ "--gap": "0.8rem" } as CSSProperties}>
        <p className="small quiet">Creator console</p>
        <h1 style={{ fontSize: "var(--step-4)" }}>{creator.name}</h1>
        <div style={{ display: "flex", gap: "0.75rem", flexWrap: "wrap", alignItems: "center" }}>
          <Rail simulated={view.data.simulated_payments} />
          <span className="small quiet">
            {creator.route
              ? "Payouts through Razorpay Route, held 7 days"
              : "Payouts by platform ledger, held 7 days"}
          </span>
        </div>
      </header>

      <section aria-label="Money">
        <div className="table-wrap">
          <table>
            <tbody>
              <tr>
                <th scope="row">Sales</th>
                <td className="number">{stats.sales}</td>
                <th scope="row">Paid in</th>
                <td className="number">{stats.gross_label}</td>
              </tr>
              <tr>
                <th scope="row">Your share on hold</th>
                <td className="number">{stats.held_label}</td>
                <th scope="row">Released to you</th>
                <td className="number">{stats.released_label}</td>
              </tr>
              <tr>
                <th scope="row">Refunded to buyers</th>
                <td className="number">{stats.refunded_label}</td>
                <th scope="row">Of that, from your held share</th>
                <td className="number">{stats.refunds_from_holds_label}</td>
              </tr>
              <tr>
                <th scope="row">Reports</th>
                <td className="number">
                  {stats.reports} ({stats.kept_final} kept final, {stats.refunded_reports} refunded,{" "}
                  {stats.waiting} waiting on you)
                </td>
                <th scope="row">Median time to a verdict</th>
                <td className="number">{duration(stats.median_decision_ms) || "None yet"}</td>
              </tr>
            </tbody>
          </table>
        </div>
      </section>

      {waiting.length ? (
        <section className="stack" aria-labelledby="waiting">
          <h2 id="waiting" style={{ fontSize: "var(--step-2)" }}>
            Waiting on you
          </h2>
          {waiting.map((item) => (
            <CaseActions key={item.id} summary={item} />
          ))}
        </section>
      ) : null}

      <section className="stack" aria-labelledby="reports">
        <h2 id="reports" style={{ fontSize: "var(--step-2)" }}>
          Reports
        </h2>
        {cases.length ? (
          <div className="table-wrap">
            <table>
              <thead>
                <tr>
                  <th scope="col">Opened</th>
                  <th scope="col">Product</th>
                  <th scope="col">Buyer</th>
                  <th scope="col">Result</th>
                  <th scope="col" className="number">
                    Refund
                  </th>
                </tr>
              </thead>
              <tbody>
                {cases.map((item) => (
                  <tr key={item.id}>
                    <td>
                      <Link href={`/cases/${item.id}`}>{moment(item.opened_at)}</Link>
                    </td>
                    <td>{item.product}</td>
                    <td>{item.buyer}</td>
                    <td>
                      <span className="state" data-tone={STATUS[item.status]?.tone}>
                        {STATUS[item.status]?.label ?? item.status}
                      </span>
                    </td>
                    <td className="number">{item.refund ? item.refund_label : ""}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        ) : (
          <p className="quiet">No reports yet. When a buyer reports a problem, it appears here.</p>
        )}
      </section>

      <section className="stack" aria-labelledby="sales">
        <h2 id="sales" style={{ fontSize: "var(--step-2)" }}>
          Sales and payouts
        </h2>
        {orders.length ? (
          <div className="table-wrap">
            <table>
              <thead>
                <tr>
                  <th scope="col">Paid</th>
                  <th scope="col">Product</th>
                  <th scope="col" className="number">
                    Amount
                  </th>
                  <th scope="col">Your payout</th>
                </tr>
              </thead>
              <tbody>
                {orders.map((order) => (
                  <tr key={order.id}>
                    <td>{moment(order.paid_at)}</td>
                    <td>{order.product}</td>
                    <td className="number">{order.amount_label}</td>
                    <td>
                      {order.payout}
                      {order.payout === "held" && order.hold_until
                        ? ` until ${moment(order.hold_until)}`
                        : ""}
                      {order.case ? (
                        <span className="quiet">
                          {" "}
                          (report {STATUS[order.case]?.label.toLowerCase()})
                        </span>
                      ) : null}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        ) : (
          <p className="quiet">
            No sales yet. <Link href={`/stores/${creator.handle}`}>Open the store</Link> and buy
            something.
          </p>
        )}
      </section>

      <section className="stack" aria-labelledby="listings">
        <h2 id="listings" style={{ fontSize: "var(--step-2)" }}>
          Check a listing before buyers do
        </h2>
        <p className="quiet">
          Runs the same listing reader, file inspector and rule on your current file. Nothing is
          recorded and no money moves.
        </p>
        <ul className="rule-list">
          {products.map((product) => (
            <ListingCheck key={product.slug} handle={creator.handle} product={product} />
          ))}
        </ul>
      </section>
    </div>
  );
}
