import type { components } from "./api-types";

export type Schema = components["schemas"];
export type Store = Schema["StorefrontView"];
export type Creator = Schema["CreatorCard"];
export type ProductCard = Schema["ProductCard"];
export type Product = Schema["ProductView"];
export type Listing = Schema["ListingView"];
export type Order = Schema["OrderView"];
export type Case = Schema["CaseView"];
export type Step = Schema["StepView"];
export type Entry = Schema["EntryView"];
export type Console = Schema["ConsoleView"];
export type Preflight = Schema["PreflightView"];
export type CheckoutStarted = Schema["CheckoutStarted"];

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
  form?: FormData;
  signal?: AbortSignal;
}

async function send(path: string, { method = "GET", token, body, form, signal }: Options) {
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
      body: form ?? (body === undefined ? undefined : JSON.stringify(body)),
    });
  } catch (error) {
    if (signal?.aborted) throw error;
    throw new ApiError(0, "The CounterSign server did not answer. Check your connection.");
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
