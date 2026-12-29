"""Precision and recall of the rule-based listing reader on held-out sentences."""

from typing import Any

from evals.sentences import SENTENCES
from packages.listing.claims import read_listing


def run() -> dict[str, Any]:
    true_positive = false_positive = false_negative = 0
    rows = []
    for text, expected in SENTENCES:
        got = {(c.unit.value, c.amount) for c in read_listing({"description": text})}
        want = set(expected)
        tp, fp, fn = len(got & want), len(got - want), len(want - got)
        true_positive += tp
        false_positive += fp
        false_negative += fn
        rows.append(
            {
                "text": text,
                "expected": sorted(want),
                "got": sorted(got),
                "ok": got == want,
            }
        )
    precision = (
        true_positive / (true_positive + false_positive) if true_positive + false_positive else 1.0
    )
    recall = (
        true_positive / (true_positive + false_negative) if true_positive + false_negative else 1.0
    )
    return {
        "sentences": len(rows),
        "sentences_exact": sum(r["ok"] for r in rows),
        "promises_expected": true_positive + false_negative,
        "true_positives": true_positive,
        "false_positives": false_positive,
        "false_negatives": false_negative,
        "precision": round(precision, 4),
        "recall": round(recall, 4),
        "misses": [r for r in rows if not r["ok"]],
    }
