import type { Step } from "@/lib/api";
import { duration } from "@/lib/format";

const WAITING: Record<string, string> = {
  waiting: "Waits for the steps before it",
  queued: "Queued",
  running: "Working",
  retrying: "Retrying after an error",
};

interface Worker {
  name?: string;
  fallback_reason?: string | null;
}

function who(step: Step): string | null {
  const worker = (step.detail as { worker?: Worker }).worker;
  if (!worker?.name) return null;
  const fallback = worker.fallback_reason ? ` (model unavailable: ${worker.fallback_reason})` : "";
  return `Done by ${worker.name}${fallback}`;
}

/** The seven agents of one case, in the order they can run. */
export function AgentTrace({ steps }: { steps: Step[] }) {
  return (
    <ol className="agents" aria-label="Agent steps" aria-live="polite">
      {steps.map((step) => {
        const worker = who(step);
        return (
          <li key={step.step} className="agent" data-status={step.status}>
            <span className="agent-mark" aria-hidden="true" />
            <div>
              <div className="agent-name">{step.agent}</div>
              <div className="agent-role">{step.role}</div>
            </div>
            <div className="agent-meta">
              {step.status === "done"
                ? [duration(step.duration_ms), step.ledger_seq ? `ledger #${step.ledger_seq}` : ""]
                    .filter(Boolean)
                    .join(", ")
                : (WAITING[step.status] ?? step.status)}
              {step.attempts > 1 ? `, attempt ${step.attempts}` : ""}
            </div>
            {step.summary ? <p className="agent-summary">{step.summary}</p> : null}
            {worker ? <p className="agent-extra">{worker}</p> : null}
            {step.error && step.status !== "done" ? (
              <p className="agent-extra error">Last error: {step.error}</p>
            ) : null}
          </li>
        );
      })}
    </ol>
  );
}
