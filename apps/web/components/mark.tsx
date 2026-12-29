/** The torn slip from a duplicate bill book, as a small mark beside the name. */
export function Mark({ size = 24 }: { size?: number }) {
  return (
    <svg width={size} height={size} viewBox="0 0 32 32" aria-hidden="true">
      <path d="M5 6h22v20a2 2 0 0 1-2 2H7a2 2 0 0 1-2-2z" fill="#f8dde5" />
      <path d="M5 6h22" stroke="#3b3f8f" strokeWidth="2" strokeDasharray="2 2" />
      <path d="M10 13h12M10 18h7" stroke="#3b3f8f" strokeWidth="2" strokeLinecap="round" />
      <rect
        x="17"
        y="19"
        width="8"
        height="6"
        rx="1.5"
        fill="none"
        stroke="#3b3f8f"
        strokeWidth="1.6"
        transform="rotate(-8 21 22)"
      />
    </svg>
  );
}
