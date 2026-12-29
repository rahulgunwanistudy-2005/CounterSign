import type { CSSProperties, ReactNode } from "react";

import type { Listing } from "@/lib/api";
import type { Claim } from "@/lib/verdict";

interface Mark {
  start: number;
  end: number;
  model: boolean;
}

/** Underline the exact words each counted promise came from. */
function marked(text: string, marks: Mark[]): ReactNode[] {
  const sorted = [...marks].sort((a, b) => a.start - b.start);
  const parts: ReactNode[] = [];
  let at = 0;
  for (const mark of sorted) {
    if (mark.start < at) continue;
    parts.push(text.slice(at, mark.start));
    parts.push(
      <mark key={mark.start} data-model={mark.model ? "true" : undefined}>
        {text.slice(mark.start, mark.end)}
      </mark>,
    );
    at = mark.end;
  }
  parts.push(text.slice(at));
  return parts;
}

export function ListingCopy({ listing, claims = [] }: { listing: Listing; claims?: Claim[] }) {
  const marksFor = (field: string) =>
    claims.flatMap((claim) =>
      claim.quotes
        .filter((quote) => quote.field === field)
        .map((quote) => ({ start: quote.start, end: quote.end, model: claim.origin !== "rule" })),
    );
  return (
    <div className="listing-copy stack" style={{ "--gap": "0.7rem" } as CSSProperties}>
      <h3>{marked(listing.title, marksFor("title"))}</h3>
      <p>{marked(listing.description, marksFor("description"))}</p>
      {listing.highlights.length ? (
        <ul style={{ margin: 0 }}>
          {listing.highlights.map((line, index) => (
            <li key={index}>{marked(line, marksFor(`highlight.${index}`))}</li>
          ))}
        </ul>
      ) : null}
      <p className="policy">
        {listing.price_label}. {listing.policy}
        <br />
        Listing hash <span className="hash">{listing.hash}</span>
      </p>
    </div>
  );
}
