"""Run labelled listing and file pairs through the real reader, inspector and refund rule."""

import statistics
import time
from collections import Counter
from datetime import UTC, datetime
from typing import Any

from evals.dataset import FINAL, REFUND, Pair
from packages.domain.provenance import Trusted, TrustedSource
from packages.domain.verdict import PayoutState, SaleFacts, Verdict, VerdictPolicy, decide
from packages.inspection.inspect import inspect
from packages.listing.claims import read_listing
from packages.listing.units import Unit

NOW = datetime(2026, 12, 20, 12, 0, tzinfo=UTC)


def judge(pair: Pair) -> tuple[Verdict, dict[str, int], float]:
    started = time.perf_counter()
    claims = tuple(read_listing(pair.listing.fields()))
    found = inspect(pair.filename, pair.content)
    sale = SaleFacts(
        paid=Trusted(pair.listing.price, TrustedSource.LEDGER),
        refunded=Trusted(0, TrustedSource.LEDGER),
        paid_at=Trusted(NOW, TrustedSource.LEDGER),
        reported_at=Trusted(NOW, TrustedSource.LEDGER),
        payout=Trusted(PayoutState.HELD, TrustedSource.LEDGER),
    )
    verdict = decide(
        Trusted(claims, TrustedSource.LISTING),
        Trusted(found, TrustedSource.INSPECTION),
        sale,
        Trusted(VerdictPolicy(), TrustedSource.PLATFORM_POLICY),
    )
    elapsed = (time.perf_counter() - started) * 1000
    counts = {unit: found.total(Unit(unit)).amount for unit in pair.counts}
    return verdict, counts, elapsed


def run(pairs: list[Pair]) -> dict[str, Any]:
    rows: list[dict[str, Any]] = []
    confusion: Counter[tuple[str, str]] = Counter()
    timings = []
    for pair in pairs:
        verdict, counts, elapsed = judge(pair)
        timings.append(elapsed)
        got = verdict.outcome.value
        confusion[(pair.expected, got)] += 1
        rows.append(
            {
                "id": pair.id,
                "category": pair.category,
                "expected": pair.expected,
                "got": got,
                "outcome_ok": got == pair.expected,
                "expected_refund": pair.refund,
                "refund": verdict.refund,
                "refund_ok": verdict.refund == pair.refund,
                "expected_counts": pair.counts,
                "counts": counts,
                "counts_ok": counts == pair.counts,
                "reasons": [r.value for r in verdict.reasons],
                "ms": round(elapsed, 2),
                "why": pair.why,
            }
        )
    total = len(rows)
    should_not_refund = [r for r in rows if r["expected"] != REFUND]
    should_refund = [r for r in rows if r["expected"] == REFUND]
    count_rows = [r for r in rows if r["expected_counts"]]
    ordered = sorted(timings)
    return {
        "pairs": total,
        "outcome_correct": sum(r["outcome_ok"] for r in rows),
        "refund_amount_correct": sum(r["refund_ok"] for r in rows),
        "counts_checked": len(count_rows),
        "counts_correct": sum(r["counts_ok"] for r in count_rows),
        "wrongful_refunds": sum(r["got"] == REFUND for r in should_not_refund),
        "honest_pairs": sum(r["expected"] == FINAL for r in rows),
        "not_refund_pairs": len(should_not_refund),
        "missed_refunds": sum(r["got"] != REFUND for r in should_refund),
        "refund_pairs": len(should_refund),
        "confusion": [
            {"expected": expected, "got": got, "pairs": n}
            for (expected, got), n in sorted(confusion.items())
        ],
        "by_category": {
            category: {
                "pairs": sum(r["category"] == category for r in rows),
                "correct": sum(r["category"] == category and r["outcome_ok"] for r in rows),
            }
            for category in sorted({r["category"] for r in rows})
        },
        "ms_median": round(statistics.median(timings), 2),
        "ms_p95": round(ordered[max(0, round(0.95 * len(ordered)) - 1)], 2),
        "misses": [r for r in rows if not (r["outcome_ok"] and r["refund_ok"] and r["counts_ok"])],
        "rows": rows,
    }
