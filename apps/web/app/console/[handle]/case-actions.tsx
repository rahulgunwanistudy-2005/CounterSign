"use client";

import Link from "next/link";
import { type FormEvent, useState } from "react";

import { type Case, post, type Schema } from "@/lib/api";
import { inr, moment } from "@/lib/format";
import { useLive } from "@/lib/use-live";
import type { Verdict } from "@/lib/verdict";

/** The two things only a creator can do: decide a review, or send a complete file. */
export function CaseActions({ summary }: { summary: Schema["CaseSummary"] }) {
  const view = useLive<Case>(`/v1/cases/${summary.id}`);
  if (view.state !== "ready") return null;
  return (
    <article className="panel stack" aria-label={`Report on ${summary.product}`}>
      <p className="small quiet">
        {summary.buyer} reported {summary.product}, {moment(summary.opened_at)}.{" "}
        <Link href={`/cases/${summary.id}`}>Open the full report</Link>
      </p>
      <blockquote style={{ margin: 0, fontSize: "var(--step-1)" }}>“{view.data.note}”</blockquote>
      {(view.data.explanation as { creator?: string } | null)?.creator ? (
        <p>{(view.data.explanation as { creator: string }).creator}</p>
      ) : null}
      {view.data.status === "review" ? <Decide view={view.data} /> : <Fix view={view.data} />}
    </article>
  );
}

function Decide({ view }: { view: Case }) {
  const [note, setNote] = useState("");
  const [busy, setBusy] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const proposed =
    (view.verdict as Verdict | null)?.proposed_refund ||
    view.amount - (view.refunds[0]?.amount ?? 0);

  async function decide(action: "refund" | "keep_final") {
    setBusy(action);
    setError(null);
    try {
      await post(`/v1/console/cases/${view.id}/decision`, { body: { action, note } });
    } catch (failure) {
      setError((failure as Error).message);
      setBusy(null);
    }
  }

  return (
    <div className="stack">
      <div className="field">
        <label htmlFor={`note-${view.id}`}>A note for the buyer (optional)</label>
        <textarea
          id={`note-${view.id}`}
          maxLength={1000}
          value={note}
          onChange={(event) => setNote(event.target.value)}
          style={{ minHeight: "4.5rem" }}
        />
      </div>
      <div style={{ display: "flex", gap: "0.75rem", flexWrap: "wrap" }}>
        <button type="button" className="button" disabled={!!busy} onClick={() => decide("refund")}>
          {busy === "refund" ? "Refunding…" : `Refund ${inr(proposed)}`}
        </button>
        <button
          type="button"
          className="button secondary"
          disabled={!!busy}
          onClick={() => decide("keep_final")}
        >
          {busy === "keep_final" ? "Saving…" : "Keep the sale final"}
        </button>
      </div>
      {error ? <p className="error">{error}</p> : null}
    </div>
  );
}

function Fix({ view }: { view: Case }) {
  const [file, setFile] = useState<File | null>(null);
  const [busy, setBusy] = useState(false);
  const [result, setResult] = useState<string | null>(null);

  async function send(event: FormEvent) {
    event.preventDefault();
    if (!file) return;
    setBusy(true);
    setResult(null);
    try {
      const form = new FormData();
      form.append("file", file);
      form.append("filename", file.name);
      const reply = await post<{ passed: boolean }>(`/v1/console/cases/${view.id}/fix`, { form });
      setResult(
        reply.passed
          ? "The new file keeps every promise. The buyer has it now and the sale stays final."
          : "The new file still falls short of the listing, so the buyer is being refunded.",
      );
    } catch (failure) {
      setResult((failure as Error).message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <form className="stack" onSubmit={send}>
      <p>
        The buyer asked for a complete file instead of a refund. Send it before{" "}
        <strong>{moment(view.fix_due)}</strong> or the refund runs by itself. The same checks run on
        the new file.
      </p>
      <div className="field">
        <label htmlFor={`fix-${view.id}`}>Corrected file</label>
        <input
          id={`fix-${view.id}`}
          type="file"
          required
          onChange={(event) => setFile(event.target.files?.[0] ?? null)}
        />
      </div>
      <button type="submit" className="button" disabled={busy || !file}>
        {busy ? "Checking the new file…" : "Send the corrected file"}
      </button>
      {result ? <p role="status">{result}</p> : null}
    </form>
  );
}
