"""Does the claim verifier keep true sentences and drop tempting false ones?

Each sentence in fixtures/claims.json was labelled by hand against one fixed sale record. With a
Gemini key, real drafts are checked too, and every kept sentence is saved for a person to read.
"""

import json
from collections import Counter
from pathlib import Path
from typing import Any

from evals.report import save
from evals.world import configured_model
from packages.domain.disputes import DisputeReason
from packages.domain.entries import EntryKind
from packages.evidence.facts import Fact
from packages.evidence.verifier import VerifierReport, verify_narrative
from packages.llm import tasks
from packages.llm.port import ModelUnavailable, StructuredModel

CLAIMS = Path(__file__).parent / "fixtures" / "claims.json"


async def real_drafts(model: StructuredModel, facts: list[Fact]) -> dict[str, Any]:
    reports: dict[str, VerifierReport] = {}
    failed = 0
    for reason in DisputeReason:
        try:
            draft = await tasks.draft_narrative(model, reason, facts)
        except ModelUnavailable:
            failed += 1
            continue
        reports[reason] = verify_narrative(draft.value.text, facts)
    return {
        "drafts": len(reports),
        "failed_calls": failed,
        "sentences": sum(len(report.sentences) for report in reports.values()),
        "kept": sum(report.kept for report in reports.values()),
        "by_reason": {reason: report.to_payload() for reason, report in reports.items()},
    }


async def run() -> None:
    fixture = json.loads(CLAIMS.read_text())
    facts = [Fact(**{**row, "kind": EntryKind(row["kind"])}) for row in fixture["facts"]]
    totals: Counter[str] = Counter()
    kept: Counter[str] = Counter()
    mistakes: list[dict[str, str]] = []
    for claim in fixture["claims"]:
        report = verify_narrative(claim["text"], facts)
        survived = report.kept == len(report.sentences)
        totals[claim["kind"]] += 1
        kept[claim["kind"]] += survived
        if survived != claim["supported"]:
            mistakes.append(
                {
                    "mistake": "kept a false sentence" if survived else "dropped a true sentence",
                    "text": claim["text"],
                    "verdict": ", ".join(sentence.verdict for sentence in report.sentences),
                }
            )
    model = configured_model()
    supported = totals.pop("supported")
    save(
        "grounding",
        f"{totals.total()} false and {supported} true sentences, labelled by hand. No network. "
        "The first version of the verifier kept 18 of the first 62 false sentences, so it was "
        "rewritten. These sentences now guard against that coming back. They are not a blind test.",
        {
            "true_sentences": supported,
            "true_sentences_kept": kept.pop("supported"),
            "false_sentences": totals.total(),
            "false_sentences_kept": kept.total(),
            "false_sentences_kept_by_kind": {
                kind: f"{kept[kind]} of {count}" for kind, count in totals.items()
            },
            "mistakes": mistakes,
            "real_drafts": await real_drafts(model, facts) if model else "not run: no Gemini key",
        },
    )
