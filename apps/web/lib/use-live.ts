"use client";

import { useCallback, useEffect, useMemo, useState } from "react";

import { get } from "./api";

export type Live<T> =
  | { state: "loading" }
  | { state: "error"; message: string; retry: () => void }
  | { state: "ready"; data: T };

/** Load once, and again every few seconds when `every` is set. */
export function useLive<T>(path: string | null, every?: number): Live<T> {
  const [result, setResult] = useState<{ path: string; data?: T; error?: string } | null>(null);
  const [attempt, setAttempt] = useState(0);
  const retry = useCallback(() => {
    setResult(null);
    setAttempt((count) => count + 1);
  }, []);

  useEffect(() => {
    if (!path) return;
    const abort = new AbortController();
    let timer: ReturnType<typeof setTimeout>;
    const load = async () => {
      try {
        const data = await get<T>(path, { signal: abort.signal });
        setResult({ path, data });
      } catch (error) {
        if (abort.signal.aborted) return;
        // Keep showing the last good data if a refresh fails.
        setResult((previous) =>
          previous?.data ? previous : { path, error: (error as Error).message },
        );
      }
      if (every && !abort.signal.aborted) timer = setTimeout(load, every);
    };
    void load();
    return () => {
      abort.abort();
      clearTimeout(timer);
    };
  }, [path, every, attempt]);

  return useMemo(() => {
    if (!result || result.path !== path) return { state: "loading" };
    if (result.data !== undefined) return { state: "ready", data: result.data };
    return { state: "error", message: result.error ?? "", retry };
  }, [result, path, retry]);
}
