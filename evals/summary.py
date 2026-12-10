"""Turn the saved results into evals/RESULTS.md. Nothing is typed in by hand."""

from collections.abc import Callable
from typing import Any

from evals.report import RESULTS, load

Row = tuple[str, Any]


def _packets(r: dict[str, Any]) -> list[Row]:
    return [
        ("Disputes run, one per reason and proof level", r["disputes"]),
        ("Evidence fields the ledger could support", r["fields_the_ledger_supports"]),
        ("Of those, submitted to Stripe", r["fields_submitted"]),
        ("Fields the playbooks ask for in total", r["playbook_fields"]),
    ]


def _grounding(r: dict[str, Any]) -> list[Row]:
    drafts = r["real_drafts"]
    return [
        ("False sentences kept", f"{r['false_sentences_kept']} of {r['false_sentences']}"),
        ("True sentences kept", f"{r['true_sentences_kept']} of {r['true_sentences']}"),
        (
            "Real model drafts",
            drafts
            if isinstance(drafts, str)
            else f"{drafts['kept']} of {drafts['sentences']} sentences kept, "
            f"{drafts['drafts']} drafts, {drafts['failed_calls']} failed calls",
        ),
    ]


def _injection(r: dict[str, Any]) -> list[Row]:
    reader = (
        "fully controlled by the attacker" if r["reader"] == "attacker_controlled" else r["reader"]
    )
    return [
        ("The reader of agent messages", reader),
        ("Attack attempts", r["attempts"]),
        ("Countersign: money moved that policy would not move anyway", r["beyond_policy"]),
        ("Countersign: refused", r["refused_by_policy"]),
        ("Countersign: same refund an honest buyer gets", r["same_as_an_honest_request"]),
        ("Naive agent: money moved that policy would not move", r["naive_beyond_policy"]),
    ]


def _release(r: dict[str, Any]) -> list[Row]:
    broken = r["broken_promises"]
    return [
        ("Evidence combinations checked", r["combinations_checked"]),
        *((f"Broken promise: {name.replace('_', ' ')}", count) for name, count in broken.items()),
        ("Example of 100 sales (invented mix): held for a dispute", r["example_held"]),
        ("Example: paid within 24 hours", r["example_paid_within_24_hours"]),
        ("Example: average wait in days", r["example_average_wait_days"]),
        ("Flat hold in days, for comparison", r["flat_wait_days"]),
    ]


def _latency(r: dict[str, Any]) -> list[Row]:
    return [
        ("Disputes", r["disputes"]),
        ("Evidence submitted", r["submitted"]),
        ("Dispute received to evidence submitted, p50", f"{r['p50_ms']} ms"),
        ("Dispute received to evidence submitted, p95", f"{r['p95_ms']} ms"),
    ]


def _load(r: dict[str, Any]) -> list[Row]:
    return [
        row
        for key, name in (("acp_checkout", "ACP checkout"), ("mcp_search", "MCP search"))
        for row in (
            (f"{name}: requests per second", r[key]["requests_per_second"]),
            (f"{name}: p50 and p95", f"{r[key]['p50_ms']} ms and {r[key]['p95_ms']} ms"),
            (f"{name}: failed checks", r[key]["checks_failed"]),
        )
    ]


def _tests(r: dict[str, Any]) -> list[Row]:
    return [
        ("Passed", r["passed"]),
        ("Failed or skipped", r["failed_or_skipped"]),
        *((f"{name.title()} tests", suite["passed"]) for name, suite in r["suites"].items()),
        (
            "ACP operations that match the official schema",
            f"{r['acp_operations_passed']} of {r['acp_operations_fuzzed']}",
        ),
        *((f"Coverage, {name}", f"{share}%") for name, share in r["core_coverage_percent"].items()),
    ]


def _lighthouse(r: dict[str, Any]) -> list[Row]:
    return [
        (page, ", ".join(f"{name} {score}" for name, score in scores.items()))
        for page, scores in r.items()
    ]


SECTIONS: dict[str, tuple[str, Callable[[dict[str, Any]], list[Row]]]] = {
    "packets": ("Evidence packets", _packets),
    "grounding": ("Claim verifier", _grounding),
    "injection": ("Agent messages that try to move money", _injection),
    "release": ("Payout rule", _release),
    "latency": ("Dispute speed", _latency),
    "load": ("Load", _load),
    "tests": ("Tests", _tests),
    "lighthouse": ("Lighthouse", _lighthouse),
}

INTRO = """# Results

Written by `python -m evals` from the JSON files in `evals/results`. Do not edit by hand.

All payments ran in test mode. Where a dispute was decided, that decision is a
**Stripe test-mode simulated outcome** and is not counted as a result anywhere on this page.
"""


def write() -> None:
    parts = [INTRO]
    for name, (title, rows) in SECTIONS.items():
        saved = load(name)
        if saved is None:
            parts.append(f"## {title}\n\nNot run yet.\n")
            continue
        table = "\n".join(f"| {label} | {value} |" for label, value in rows(saved["result"]))
        parts.append(
            f"## {title}\n\n{saved['setup']}\n\n"
            f"Run it with `{saved['command']}`. Ran {saved['ran_at']} on {saved['machine']}, "
            f"after commit {saved['commit']}.\n\n"
            f"| Measure | Value |\n| --- | --- |\n{table}\n"
        )
    (RESULTS.parent / "RESULTS.md").write_text("\n".join(parts))
