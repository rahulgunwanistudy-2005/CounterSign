import type { Entry } from "@/lib/api";
import { moment, shortHash } from "@/lib/format";

/** Every signed entry for this order, oldest first. */
export function Ledger({ entries }: { entries: Entry[] }) {
  return (
    <details>
      <summary>{entries.length} signed ledger entries for this order</summary>
      <ol className="entry-list">
        {entries.map((entry) => (
          <li key={entry.seq}>
            <span className="quiet">#{entry.seq}</span>
            <span>
              {entry.kind.replace(".", ": ").replaceAll("_", " ")}
              <br />
              <span className="hash quiet" title={entry.entry_hash}>
                {shortHash(entry.entry_hash, 16)}
              </span>
            </span>
            <span className="quiet">{moment(entry.at)}</span>
          </li>
        ))}
      </ol>
    </details>
  );
}
