export type Json = null | boolean | number | string | Json[] | { [key: string]: Json };

/** RFC 8785 JSON. The ledger holds whole numbers only, so anything else is refused. */
export function canonicalize(value: Json): string {
  if (value === null || typeof value === "boolean") return String(value);
  if (typeof value === "number") {
    if (!Number.isSafeInteger(value)) throw new Error("numbers must be whole");
    return String(value);
  }
  if (typeof value === "string") return JSON.stringify(value);
  if (Array.isArray(value)) return `[${value.map(canonicalize).join(",")}]`;
  // Default sort compares UTF-16 code units, which is the order the RFC requires.
  const members = Object.keys(value)
    .sort()
    .map((key) => `${JSON.stringify(key)}:${canonicalize(value[key] as Json)}`);
  return `{${members.join(",")}}`;
}
