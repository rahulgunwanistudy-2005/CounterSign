"use client";

import { useCallback, useEffect, useRef, useState } from "react";

import { stream, type Entry } from "@/lib/api";
import { solvePuzzle } from "@/lib/work";

export interface Step {
  tool: string;
  summary: string;
  data: Record<string, unknown>;
}

interface Finished {
  order_id: string;
  order_token: string;
  inbox_url: string;
}

export interface Run {
  busy: boolean;
  steps: Step[];
  done: Finished | null;
  entries: Entry[];
  error: string | null;
}

const IDLE: Run = { busy: false, steps: [], done: null, entries: [], error: null };

/** One agent purchase, followed by the live ledger of the order it made. */
export function useRun(scenario: "purchase" | "dispute") {
  const [run, setRun] = useState<Run>(IDLE);
  const abort = useRef<AbortController | null>(null);

  useEffect(() => () => abort.current?.abort(), []);

  const start = useCallback(
    async (request: string) => {
      abort.current?.abort();
      const controller = new AbortController();
      abort.current = controller;
      const { signal } = controller;
      const update = (change: (run: Run) => Run) => {
        if (!signal.aborted) setRun(change);
      };
      setRun({ ...IDLE, busy: true });
      try {
        const puzzle = await solvePuzzle();
        let done: Finished | null = null;
        const body = { scenario, request, ...puzzle };
        for await (const { event, data } of stream("/v1/demo/runs", {
          method: "POST",
          body,
          signal,
        })) {
          if (event === "step") update((run) => ({ ...run, steps: [...run.steps, data as Step] }));
          if (event === "failed") throw new Error((data as { message: string }).message);
          if (event === "done") done = data as Finished;
        }
        if (!done) throw new Error("The demo agent stopped early. Try again.");
        const { order_id } = done;
        update((run) => ({ ...run, busy: false, done }));
        for await (const { data } of stream(`/v1/demo/orders/${order_id}/events`, { signal })) {
          update((run) => ({ ...run, entries: [...run.entries, data as Entry] }));
        }
      } catch (error) {
        update((run) => ({ ...run, busy: false, error: (error as Error).message }));
      }
    },
    [scenario],
  );

  return { ...run, start };
}
