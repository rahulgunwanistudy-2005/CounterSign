// Agents buying through ACP: create a checkout, pay, read it back.
import { check } from "k6";
import http from "k6/http";

import { API, options as shared, unique } from "./shared.js";

export const options = shared();

const HEADERS = {
  Authorization: "Bearer demo-agent-key",
  "API-Version": "2026-04-17",
  "Content-Type": "application/json",
};

function post(path, body) {
  return http.post(`${API}/acp/checkout_sessions${path}`, JSON.stringify(body), {
    headers: { ...HEADERS, "Idempotency-Key": unique() },
    tags: { name: path.includes("complete") ? "complete" : "create" },
  });
}

export default function () {
  const created = post("", {
    buyer: { email: "load@example.com" },
    line_items: [{ id: "pr_exam_planner" }],
    currency: "usd",
    capabilities: {},
  });
  if (!check(created, { created: (reply) => reply.status === 201 })) return;
  const paid = post(`/${created.json("id")}/complete`, {
    payment_data: {
      handler_id: "stripe_test",
      instrument: { type: "card", credential: { type: "spt", token: "pm_card_visa" } },
    },
  });
  check(paid, { completed: (reply) => reply.status === 200 });
}
