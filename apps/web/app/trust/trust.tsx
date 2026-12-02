"use client";

import { KeyRing, verifyChain, type Jwks, type Skeleton } from "@countersign/verify";
import { useEffect, useState } from "react";

import { Hash, Loaded } from "@/components/states";
import { API, get, type Schema } from "@/lib/api";
import { short, time } from "@/lib/format";
import { useLive } from "@/lib/use-live";

type Chain = Schema["ChainView"];

function ChainRow({ chain }: { chain: Chain }) {
  const [status, setStatus] = useState<{ text: string; verdict: string } | null>(null);
  const [busy, setBusy] = useState(false);

  const check = async () => {
    setBusy(true);
    try {
      const [skeleton, jwks] = await Promise.all([
        get<Skeleton>(`/v1/ledger/${chain.handle}`),
        get<Jwks>("/.well-known/countersign-keys.json"),
      ]);
      const result = await verifyChain(skeleton, await KeyRing.from(jwks), (checked) =>
        setStatus({ text: `Checked ${checked} of ${skeleton.links.length}`, verdict: "" }),
      );
      setStatus(
        result.problem
          ? { text: `✗ ${result.problem}`, verdict: "failed" }
          : { text: `✓ All ${result.checked} entries hold`, verdict: "passed" },
      );
    } catch (problem) {
      setStatus({ text: (problem as Error).message, verdict: "" });
    }
    setBusy(false);
  };

  return (
    <tr>
      <td>{chain.name}</td>
      <td className="number">{chain.size}</td>
      <td>
        {chain.checkpoint_size
          ? `Entry ${chain.checkpoint_size}, ${time(chain.checkpoint_at)}`
          : "None yet"}
      </td>
      <td>
        <span className="hash" title={chain.head_hash}>
          {short(chain.head_hash)}
        </span>
      </td>
      <td>
        <button type="button" disabled={busy} onClick={() => void check()}>
          Check this ledger
        </button>
        <p className={`small verdict ${status?.verdict ?? ""}`} role="status">
          {status?.text}
        </p>
      </td>
    </tr>
  );
}

export function Chains() {
  const trust = useLive<Schema["TrustView"]>("/v1/trust");
  return (
    <Loaded live={trust} what="ledgers">
      {(data) => (
        <div className="scroll" role="region" aria-label="Ledgers table" tabIndex={0}>
          <table>
            <thead>
              <tr>
                <th scope="col">Shop</th>
                <th scope="col">Entries</th>
                <th scope="col">Latest checkpoint</th>
                <th scope="col">Newest hash</th>
                <th scope="col">Check</th>
              </tr>
            </thead>
            <tbody>
              {data.chains.map((chain) => (
                <ChainRow key={chain.creator} chain={chain} />
              ))}
            </tbody>
          </table>
        </div>
      )}
    </Loaded>
  );
}

export function Keys() {
  const keys = useLive<Jwks>("/.well-known/countersign-keys.json");
  const [pinned, setPinned] = useState<string[]>([]);

  useEffect(() => {
    if (keys.state !== "ready") return;
    let live = true;
    void KeyRing.from(keys.data).then((ring) => live && setPinned(ring.ids));
    return () => {
      live = false;
    };
  }, [keys]);

  return (
    <Loaded live={keys} what="keys">
      {(data) => (
        <>
          <ul className="stack">
            {pinned.map((id) => (
              <li key={id}>
                <Hash value={id} />
              </li>
            ))}
          </ul>
          <pre tabIndex={0}>{JSON.stringify(data, null, 2)}</pre>
          <a href={`${API}/.well-known/countersign-keys.json`}>Key file (JSON)</a>
        </>
      )}
    </Loaded>
  );
}
