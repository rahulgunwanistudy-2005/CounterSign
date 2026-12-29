/**
 * The buyer's order link carries a signed token in the URL fragment, so it never reaches a
 * server log. The browser also keeps it, keyed by order, to open cases and receipts later.
 */

const KEY = "countersign.orders";

type Saved = Record<string, string>;

function read(): Saved {
  try {
    return JSON.parse(localStorage.getItem(KEY) ?? "{}") as Saved;
  } catch {
    return {};
  }
}

export function remember(orderId: string, token: string): void {
  localStorage.setItem(KEY, JSON.stringify({ ...read(), [orderId]: token }));
}

export function tokenFor(orderId: string): string | undefined {
  return read()[orderId];
}

export function orderLink(token: string): string {
  return `/order#${token}`;
}

const CASES = "countersign.cases";

export function rememberCase(caseId: string, token: string): void {
  let saved: Saved = {};
  try {
    saved = JSON.parse(localStorage.getItem(CASES) ?? "{}") as Saved;
  } catch {
    saved = {};
  }
  localStorage.setItem(CASES, JSON.stringify({ ...saved, [caseId]: token }));
}

export function tokenForCase(caseId: string): string | undefined {
  try {
    return (JSON.parse(localStorage.getItem(CASES) ?? "{}") as Saved)[caseId];
  } catch {
    return undefined;
  }
}
