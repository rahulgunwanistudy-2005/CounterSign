import { bytes, describe } from "@/lib/format";
import type { Inspection } from "@/lib/verdict";

const ROLE: Record<string, string> = {
  content: "Counted",
  link: "Counted link",
  documentation: "Instructions, not counted",
  junk: "System junk, not counted",
  duplicate: "Copy, not counted again",
  mismatch: "Not what its name says",
  empty: "Empty",
  unreadable: "Could not be read",
};

export function InspectionList({ inspection }: { inspection: Inspection }) {
  const counted = inspection.items.filter((item) => item.counted).length;
  return (
    <details>
      <summary>
        Every item in {inspection.filename}: {counted} counted, {inspection.items.length - counted}{" "}
        set aside
      </summary>
      {inspection.problems.length ? (
        <ul>
          {inspection.problems.map((problem) => (
            <li key={problem} className="error">
              {problem}
            </li>
          ))}
        </ul>
      ) : null}
      <div className="table-wrap" style={{ marginTop: "0.75rem" }}>
        <table>
          <thead>
            <tr>
              <th scope="col">Item</th>
              <th scope="col">Result</th>
              <th scope="col">Counts</th>
            </tr>
          </thead>
          <tbody>
            {inspection.items.map((item, index) => (
              <tr key={index}>
                <td style={{ overflowWrap: "anywhere" }}>
                  {item.link ?? item.path}
                  <div className="quiet">{item.link ? item.kind : bytes(item.size)}</div>
                </td>
                <td>
                  {ROLE[item.role] ?? item.role}
                  {item.note ? <div className="quiet">{item.note}</div> : null}
                </td>
                <td>
                  {Object.entries(item.counts)
                    .map(([key, amount]) => describe(key.split("|")[0]!, amount))
                    .join(", ")}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {inspection.items_total ? (
        <p className="small quiet">
          Showing the first {inspection.items.length} of {inspection.items_total} items.
        </p>
      ) : null}
    </details>
  );
}
