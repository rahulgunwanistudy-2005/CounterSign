import type { components } from "./api-types";

export type Schema = components["schemas"];
export type Entry = Schema["EntryView"];
export type Order = Schema["OrderView"];
export type OrderSummary = Schema["OrderSummary"];
export type Dispute = Schema["DisputeView"];
export type DisputeSummary = Schema["DisputeSummary"];
export type Console = Schema["ConsoleView"];
export type Storefront = Schema["StorefrontView"];
export type BuyerOrder = Schema["BuyerView"];

export const API = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";
export const REPOSITORY = "https://github.com/rahulgunwanistudy-2005/CounterSign";

export class ApiError extends Error {
  constructor(
    readonly status: number,
    message: string,
  ) {
    super(message);
  }
}

interface Options {
  method?: "GET" | "POST";
  token?: string;
  body?: unknown;
  signal?: AbortSignal;
}

async function send(path: string, { method = "GET", token, body, signal }: Options) {
  const headers: Record<string, string> = {};
  if (token) headers.Authorization = `Bearer ${token}`;
  if (body !== undefined) headers["Content-Type"] = "application/json";
  let response: Response;
  try {
    response = await fetch(`${API}${path}`, {
      method,
      headers,
      signal,
      cache: "no-store",
      body: body === undefined ? undefined : JSON.stringify(body),
    });
  } catch (error) {
    if (signal?.aborted) throw error;
    throw new ApiError(0, "The Countersign server did not answer. Check your connection.");
  }
  if (!response.ok) {
    const detail = (await response.json().catch(() => null)) as { detail?: string } | null;
    throw new ApiError(response.status, detail?.detail ?? "Something went wrong. Try again.");
  }
  return response;
}

export async function get<T>(path: string, options: Options = {}): Promise<T> {
  return (await send(path, options)).json() as Promise<T>;
}

export async function post<T = null>(path: string, options: Options = {}): Promise<T> {
  const response = await send(path, { ...options, method: "POST" });
  return (response.status === 204 ? null : await response.json()) as T;
}

/** Read server-sent events from any request, including POST. */
export async function* stream(
  path: string,
  options: Options = {},
): AsyncGenerator<{ event: string; data: unknown }> {
  const response = await send(path, options);
  const reader = response.body!.pipeThrough(new TextDecoderStream()).getReader();
  let buffer = "";
  for (;;) {
    const { done, value } = await reader.read();
    if (done) return;
    buffer += value;
    const blocks = buffer.split("\n\n");
    buffer = blocks.pop()!;
    for (const block of blocks) {
      const event = /^event: (.*)$/m.exec(block)?.[1];
      const data = /^data: (.*)$/m.exec(block)?.[1];
      if (event && data) yield { event, data: JSON.parse(data) };
    }
  }
}
