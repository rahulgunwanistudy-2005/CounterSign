import type { Entry } from "@/lib/api";
import { describe, short, time } from "@/lib/format";

export function Ledger({ entries, live = false }: { entries: Entry[]; live?: boolean }) {
  return (
    <ol className="ledger" aria-live={live ? "polite" : undefined}>
      {entries.map((entry) => (
        <li key={entry.seq} className={live ? "new" : undefined}>
          <span className="seq">{entry.seq}</span>
          <div className="body">
            <p>{describe(entry)}</p>
            <p className="meta">
              <time dateTime={entry.at}>{time(entry.at)}</time>
              <span className="hash" title={entry.entry_hash}>
                {short(entry.entry_hash)}
              </span>
            </p>
            {!live && (
              <details>
                <summary>What was recorded</summary>
                <pre tabIndex={0}>{JSON.stringify(entry.data, null, 2)}</pre>
              </details>
            )}
          </div>
        </li>
      ))}
    </ol>
  );
}
