import type { Metadata } from "next";
import Link from "next/link";

import { API } from "@/lib/api";

import { Shops } from "./shops";

export const metadata: Metadata = {
  title: "Connect an agent",
  description: "Point an AI agent at the demo shops over MCP or ACP.",
};

const TOOLS: [string, string][] = [
  ["search_products", "Find products by words"],
  ["get_product", "Read one product and its refund policy"],
  ["create_checkout", "Start a cart for a buyer's email"],
  ["complete_checkout", "Pay with a Stripe test payment method"],
  ["get_order", "Read the order's status"],
  ["ask_for_help", "Ask the shop about an order"],
];

export default function Connect() {
  return (
    <>
      <div className="stack">
        <h1>Connect an agent</h1>
        <p className="lede">
          The demo shops accept orders from any agent that speaks MCP or ACP. All payments are
          Stripe test payments.
        </p>
      </div>

      <section className="section stack wide" aria-labelledby="mcp">
        <h2 id="mcp">MCP</h2>
        <p>Add this to an MCP client. No key is needed to shop.</p>
        <pre tabIndex={0}>
          {JSON.stringify(
            { mcpServers: { countersign: { type: "http", url: `${API}/mcp/` } } },
            null,
            2,
          )}
        </pre>
        <p>
          Then ask it to buy a planner for an email address you own, with the payment method{" "}
          <code>pm_card_visa</code>.
        </p>
        <div className="scroll">
          <table>
            <thead>
              <tr>
                <th scope="col">Tool</th>
                <th scope="col">What it does</th>
              </tr>
            </thead>
            <tbody>
              {TOOLS.map(([name, purpose]) => (
                <tr key={name}>
                  <td>
                    <code>{name}</code>
                  </td>
                  <td>{purpose}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>

      <section className="section stack wide" aria-labelledby="acp">
        <h2 id="acp">ACP</h2>
        <p>
          The Agentic Commerce Protocol endpoints need a key, because the spec requires one. The
          full list is in <a href={`${API}/docs`}>the API reference</a>.
        </p>
        <pre tabIndex={0}>{`curl ${API}/acp/checkout_sessions \\
  -H "Authorization: Bearer $AGENT_KEY" \\
  -H "API-Version: 2026-04-17" \\
  -H "Idempotency-Key: $(uuidgen)" \\
  -H "Content-Type: application/json" \\
  -d '{"line_items":[{"id":"pr_exam_planner"}],"currency":"usd","capabilities":{}}'`}</pre>
      </section>

      <section className="section stack wide" aria-labelledby="ucp">
        <h2 id="ucp">UCP</h2>
        <p>
          Agents can discover the shops from <a href={`${API}/.well-known/ucp`}>the UCP profile</a>.
          We publish discovery only. Checkout goes through MCP or ACP.
        </p>
      </section>

      <section className="section stack" aria-labelledby="rules">
        <h2 id="rules">What an agent can and cannot do</h2>
        <ul className="bullets">
          <li>It can buy, read the order and ask for help.</li>
          <li>It cannot confirm the purchase. Only the buyer&apos;s link can do that.</li>
          <li>It cannot decide a refund. A fixed rule does.</li>
          <li>
            A wallet that signs AP2 mandates can prove consent at checkout. The demo trusts only its
            own test wallet.
          </li>
        </ul>
      </section>

      <section className="section stack" aria-labelledby="shops">
        <h2 id="shops">Demo shops</h2>
        <Shops />
        <p className="quiet small">
          Prefer to watch first? <Link href="/demo">Run the demo</Link>.
        </p>
      </section>
    </>
  );
}
