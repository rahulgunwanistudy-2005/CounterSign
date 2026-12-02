import type { ReactNode } from "react";

import type { Live } from "@/lib/use-live";

export function Loading({ what }: { what: string }) {
  return (
    <div className="placeholder" role="status">
      Loading {what}
    </div>
  );
}

export function Problem({ message, retry }: { message: string; retry?: () => void }) {
  return (
    <div className="note stack" role="alert">
      <p>{message}</p>
      {retry && (
        <button type="button" onClick={retry}>
          Try again
        </button>
      )}
    </div>
  );
}

/** Show loading, error or the loaded data. */
export function Loaded<T>({
  live,
  what,
  children,
}: {
  live: Live<T>;
  what: string;
  children: (data: T) => ReactNode;
}) {
  if (live.state === "loading") return <Loading what={what} />;
  if (live.state === "error") return <Problem message={live.message} retry={live.retry} />;
  return children(live.data);
}

export function Hash({ value }: { value: string }) {
  return <span className="hash">{value}</span>;
}
