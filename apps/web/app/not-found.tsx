import Link from "next/link";

export default function NotFound() {
  return (
    <div className="stack">
      <h1>No such page</h1>
      <p>The link may be incomplete, or the demo data behind it was reset.</p>
      <Link className="button" href="/stores">
        Open the demo stores
      </Link>
    </div>
  );
}
