import { CONSENT, days, inDays, TIER } from "@/lib/format";

const FLAT_DAYS = 7;

/** Five marks: one for delivery, one for opening the file, up to three for consent. */
export function ProofMeter({
  consent,
  delivered,
  opened,
}: {
  consent: string;
  delivered: boolean;
  opened: boolean;
}) {
  const strength = { none: 0, medium: 1, strong: 3 }[consent] ?? 0;
  const score = strength + Number(delivered) + Number(opened);
  const words = [
    CONSENT[consent],
    delivered ? "delivered" : "not delivered",
    opened ? "opened" : "not opened",
  ].join(", ");
  return (
    <div className="meter">
      <div className="bars" role="img" aria-label={`Proof strength ${score} of 5`}>
        {[1, 2, 3, 4, 5].map((mark) => (
          <span key={mark} className={mark <= score ? "on" : undefined} />
        ))}
      </div>
      <span className="small quiet">{words}</span>
    </div>
  );
}

/** When the creator is paid, next to a flat seven day hold. */
export function PayoutAxis({
  tier,
  paidAt,
  releaseAt,
}: {
  tier: string;
  paidAt?: string | null;
  releaseAt?: string | null;
}) {
  const planned = { T0: 1, T1: 3, T2: 7 }[tier];
  const held = planned === undefined;
  const length = paidAt && releaseAt ? days(paidAt, releaseAt) : (planned ?? FLAT_DAYS);
  return (
    <div className="axis">
      <p>{held ? TIER.HOLD : `Pays after ${inDays(length)}`}</p>
      <div className="track" aria-hidden="true">
        <span
          className={held ? "ours held" : "ours"}
          style={{ width: `${Math.min(length / FLAT_DAYS, 1) * 100}%` }}
        />
        <span className="flat" />
      </div>
      <div className="scale" aria-hidden="true">
        <span>Sale</span>
        <span>Day 7</span>
      </div>
      <div className="key small quiet">
        <span>
          <span className="swatch" aria-hidden="true" />
          This sale
        </span>
        <span>
          <span className="swatch flat" aria-hidden="true" />
          Flat 7 day hold
        </span>
      </div>
    </div>
  );
}
