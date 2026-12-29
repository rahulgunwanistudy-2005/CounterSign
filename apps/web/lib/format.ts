const whole = new Intl.NumberFormat("en-IN", {
  style: "currency",
  currency: "INR",
  maximumFractionDigits: 0,
});
const exact = new Intl.NumberFormat("en-IN", {
  style: "currency",
  currency: "INR",
  minimumFractionDigits: 2,
});

/** Paise to rupees with Indian grouping: 149900 is ₹1,499 and 134910 is ₹1,349.10. */
export function inr(paise: number): string {
  return (paise % 100 === 0 ? whole : exact).format(paise / 100);
}

const when = new Intl.DateTimeFormat("en-IN", {
  day: "numeric",
  month: "short",
  hour: "numeric",
  minute: "2-digit",
  timeZone: "Asia/Kolkata",
});

export function moment(iso: string | null | undefined): string {
  return iso ? `${when.format(new Date(iso))} IST` : "";
}

export function shortHash(hash: string, size = 10): string {
  return `${hash.slice(0, size)}…${hash.slice(-4)}`;
}

export function bytes(size: number): string {
  if (size < 1024) return `${size} B`;
  if (size < 1024 * 1024) return `${(size / 1024).toFixed(1)} KB`;
  return `${(size / 1024 / 1024).toFixed(1)} MB`;
}

export function duration(ms: number | null | undefined): string {
  if (ms === null || ms === undefined) return "";
  return ms < 1000 ? `${ms} ms` : `${(ms / 1000).toFixed(1)} s`;
}

/** Plain words for a case status, as a buyer or creator would say it. */
export const STATUS: Record<
  string,
  { label: string; tone: "refund" | "final" | "review" | "open" }
> = {
  checking: { label: "Being checked", tone: "open" },
  refunding: { label: "Refunding", tone: "refund" },
  refunded: { label: "Refunded", tone: "refund" },
  fixing: { label: "Waiting for a fixed file", tone: "review" },
  fixed: { label: "Fixed file delivered", tone: "final" },
  review: { label: "Creator to decide", tone: "review" },
  final: { label: "Matches the listing", tone: "final" },
  kept_final: { label: "Creator kept it final", tone: "final" },
};

export const REASONS: Record<string, string> = {
  all_met: "Every promise is met",
  shortfall: "A promise is not met",
  small_shortfall: "A promise is slightly short",
  not_delivered: "Nothing usable was delivered",
  no_claims: "The listing makes no countable promise",
  not_checkable: "Part of the file could not be measured",
  model_reading_only: "Only a model read this promise",
  over_limit: "Above the automatic refund limit",
  outside_window: "Reported after the 7-day window",
  after_release: "The payout was already released",
  already_refunded: "Already refunded",
};

const UNITS: Record<string, [string, string]> = {
  template: ["template", "templates"],
  preset: ["preset", "presets"],
  lut: ["LUT", "LUTs"],
  font: ["font", "fonts"],
  icon: ["icon", "icons"],
  image: ["image", "images"],
  mockup: ["mockup", "mockups"],
  page: ["page", "pages"],
  slide: ["slide", "slides"],
  track: ["track", "tracks"],
  video: ["video", "videos"],
  row: ["row", "rows"],
  file: ["file", "files"],
};

export function runtime(seconds: number): string {
  const hours = Math.floor(seconds / 3600);
  const minutes = Math.floor((seconds % 3600) / 60);
  const rest = seconds % 60;
  if (hours && minutes) return `${hours} h ${minutes} min`;
  if (hours) return `${hours} h`;
  if (minutes) return rest ? `${minutes} min ${rest} s` : `${minutes} min`;
  return `${rest} s`;
}

/** The same words the server uses: "12 templates", "3 h 2 min of runtime". */
export function describe(unit: string, amount: number): string {
  if (unit === "runtime") return `${runtime(amount)} of runtime`;
  const [one, many] = UNITS[unit] ?? [unit, unit];
  return `${amount.toLocaleString("en-IN")} ${amount === 1 ? one : many}`;
}
