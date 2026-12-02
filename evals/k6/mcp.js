// Agents reading the shop through MCP.
import { check } from "k6";
import http from "k6/http";

import { API, options as shared } from "./shared.js";

export const options = shared();

const HEADERS = {
  Accept: "application/json, text/event-stream",
  Authorization: "Bearer demo-agent-key",
  "Content-Type": "application/json",
};

export default function () {
  const body = {
    jsonrpc: "2.0",
    id: 1,
    method: "tools/call",
    params: { name: "search_products", arguments: { query: "planner" } },
  };
  const reply = http.post(`${API}/mcp/`, JSON.stringify(body), { headers: HEADERS });
  check(reply, {
    found: (item) => item.status === 200 && item.body.includes("pr_exam_planner"),
  });
}
