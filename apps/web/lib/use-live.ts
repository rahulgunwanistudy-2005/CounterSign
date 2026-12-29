"use client";

import { useCallback, useEffect, useMemo, useState } from "react";

import { get } from "./api";

export type Live<T> =
  | { state: "loading" }
  | { state: "error"; message: string; retry: () => void }
  | { state: "ready"; data: T };

/**
 * Load once, and again after `every` milliseconds when it is set. `every` may look at the
 * latest data, so a page can poll quickly while work is moving and slowly once it settles.
 */
export function useLive<T>(
  path: string | null,
  every?: number | ((data: T) => number | undefined),
  token?: string,
): Live<T> {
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
      let delay = typeof every === "number" ? every : undefined;
      try {
        const data = await get<T>(path, { signal: abort.signal, token });
        setResult({ path, data });
        if (typeof every === "function") delay = every(data);
      } catch (error) {
        if (abort.signal.aborted) return;
        // Keep showing the last good data if a refresh fails.
        setResult((previous) =>
          previous?.data ? previous : { path, error: (error as Error).message },
        );
      }
      if (delay && !abort.signal.aborted) timer = setTimeout(load, delay);
    };
    void load();
    return () => {
      abort.abort();
      clearTimeout(timer);
    };
  }, [path, every, attempt, token]);

  return useMemo(() => {
    if (!result || result.path !== path) return { state: "loading" };
    if (result.data !== undefined) return { state: "ready", data: result.data };
    return { state: "error", message: result.error ?? "", retry };
  }, [result, path, retry]);
}
