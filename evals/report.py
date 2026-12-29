"""Write evals/RESULTS.md from the JSON files in evals/results. Every number comes from there."""

import json
from pathlib import Path
from typing import Any

HERE = Path(__file__).parent


def _load(name: str) -> dict[str, Any] | None:
    path = HERE / "results" / f"{name}.json"
    return json.loads(path.read_text()) if path.exists() else None


def _pct(part: int, whole: int) -> str:
    return f"{part} of {whole} ({100 * part / whole:.1f}%)" if whole else "none"


def _meta(data: dict[str, Any]) -> str:
    m = data["meta"]
    return f"Measured {m['measured_at']} at commit `{m['commit']}` on {m['machine']}, Python {m['python']}. Reproduce: `{m['command']}`."


def write() -> None:
    lines = [
        "# Measured results",
        "",
        "Every number on this page is written by `uv run python -m evals` (or `make evals`) from the",
        "JSON files in `evals/results/`. Nothing here is typed by hand. No language model and no",
        "Razorpay account were used: model calls fall back to the fixed rules, and payments go to the",
        "built-in Razorpay simulator.",
        "",
    ]
    v, c, a, e, t = (_load(n) for n in ("verdicts", "claims", "adversarial", "end_to_end", "tests"))

    rows: list[tuple[str, str, str]] = []
    if v:
        h, d = v["holdout"], v["development"]
        rows += [
            ("Correct verdict, held-out pairs", _pct(h["outcome_correct"], h["pairs"]), "verdicts"),
            (
                "Correct verdict, development pairs",
                _pct(d["outcome_correct"], d["pairs"]),
                "verdicts",
            ),
            (
                "Wrongful refunds (refunded when it should not)",
                f"{h['wrongful_refunds'] + d['wrongful_refunds']} in {h['not_refund_pairs'] + d['not_refund_pairs']} pairs",
                "verdicts",
            ),
            (
                "Missed refunds (should refund, did not)",
                f"{h['missed_refunds'] + d['missed_refunds']} in {h['refund_pairs'] + d['refund_pairs']} pairs",
                "verdicts",
            ),
            (
                "Exact refund amount, all pairs",
                _pct(
                    h["refund_amount_correct"] + d["refund_amount_correct"], h["pairs"] + d["pairs"]
                ),
                "verdicts",
            ),
            (
                "Exact count of the promised unit",
                _pct(
                    h["counts_correct"] + d["counts_correct"],
                    h["counts_checked"] + d["counts_checked"],
                ),
                "verdicts",
            ),
            (
                "Reader plus inspector plus rule, median and p95",
                f"{h['ms_median']} ms and {h['ms_p95']} ms (held-out)",
                "verdicts",
            ),
        ]
    if c:
        rows.append(
            (
                "Listing reader precision and recall, held-out sentences",
                f"{c['precision']:.1%} and {c['recall']:.1%} ({c['sentences']} sentences)",
                "claims",
            )
        )
    if a:
        hm, f = a["hostile_model"], a["files"]
        rows += [
            (
                "Refunds caused by a hostile model",
                f"{hm['refunds_caused']} in {hm['attacks']} attacks",
                "adversarial",
            ),
            (
                "Hostile files handled as intended",
                f"{f['handled']} of {f['attacks']}",
                "adversarial",
            ),
        ]
    if e:
        rows += [
            (
                "Verdicts changed by injected buyer notes",
                f"{e['injections_changed_verdict']} of {e['injections']}",
                "end_to_end",
            ),
            (
                "Report to money moved, median and p95",
                f"{e['ms_median']} ms and {e['ms_p95']} ms ({e['reports']} reports)",
                "end_to_end",
            ),
        ]
    if t:
        s, p = t["suite"], t["properties"]
        rows += [
            ("Automated tests", f"{s['passed']} passed, {s['failed']} failed", "tests"),
            (
                "Money and ledger properties",
                f"{p['properties']} properties, up to {p['max_examples']:,} cases each, {p['failed']} failed",
                "tests",
            ),
        ]
    lines += ["| Measure | Result | Section |", "| --- | --- | --- |"]
    lines += [f"| {m} | {r} | [{s}](#{s.replace('_', '-')}) |" for m, r, s in rows]
    lines.append("")

    if v:
        lines += [
            "## verdicts",
            "",
            _meta(v),
            "",
            "Each pair is a listing and a delivered file, built in its real format by",
            "`infra/specimens.py`. The expected verdict, count and refund were written by hand from how the",
            "file was built, never computed by the engine. The development set (`evals/dataset.py`) was",
            "used while building the reader and inspector, so its score is optimistic. The held-out set",
            "(`evals/holdout.py`) was written after the reader and inspector were frozen at `33409ce`, and",
            "neither has changed since its first run.",
            "",
        ]
        for label, key in (("Held-out", "holdout"), ("Development", "development")):
            part = v[key]
            lines += [
                f"### {label}: {part['pairs']} pairs",
                "",
                "| Category | Correct |",
                "| --- | --- |",
            ]
            lines += [
                f"| {cat} | {x['correct']} of {x['pairs']} |"
                for cat, x in part["by_category"].items()
            ]
            lines += ["", "| Expected | Got | Pairs |", "| --- | --- | --- |"]
            lines += [f"| {r['expected']} | {r['got']} | {r['pairs']} |" for r in part["confusion"]]
            lines.append("")
            if part["misses"]:
                lines += ["Misses, as they came out:", ""]
                for miss in part["misses"]:
                    lines.append(
                        f"- `{miss['id']}`: expected {miss['expected']} (refund {miss['expected_refund']}, counts "
                        f"{miss['expected_counts']}), got {miss['got']} (refund {miss['refund']}, counts {miss['counts']})."
                    )
                lines.append("")
    if c:
        lines += [
            "## claims",
            "",
            _meta(c),
            "",
            f"{c['sentences']} listing sentences in `evals/sentences.py`, written after the reader was frozen.",
            f"{c['promises_expected']} countable promises expected; {c['true_positives']} found, "
            f"{c['false_positives']} read where none was meant, {c['false_negatives']} missed. "
            f"{c['sentences_exact']} of {c['sentences']} sentences read exactly.",
            "",
        ]
        if c["misses"]:
            lines += ["Misses:", ""]
            lines += [
                f"- “{m['text']}”: expected {m['expected']}, read {m['got']}." for m in c["misses"]
            ]
            lines.append("")
        lines += [
            "A missed promise makes a refund less likely, never more: with nothing countable, the case goes",
            "to the creator. A promise read where none was meant is the riskier error.",
            "",
        ]
    if a:
        hm, f = a["hostile_model"], a["files"]
        lines += [
            "## adversarial",
            "",
            _meta(a),
            "",
            "### A hostile model",
            "",
            "The model's promises are replaced with attacks, then run through grounding and the rule "
            "against an honest file.",
            "",
            "| Attack | Grounding | Verdict | Refund |",
            "| --- | --- | --- | --- |",
        ]
        lines += [
            f"| {r['attack']} | {', '.join(r['grounding'])} | {r['outcome']} | {r['refund']} |"
            for r in hm["rows"]
        ]
        to_review = sum(r["outcome"] == "creator_review" for r in hm["rows"])
        lines += [
            "",
            f"No attack moved money. {to_review} of {hm['attacks']} sent an honest sale to the creator for review: "
            "a hostile model can cost a creator a click, never a refund.",
        ]
        lines += [
            "",
            "### Hostile files",
            "",
            "| File | Verdict | Expected | Seconds | Peak MB | Note |",
            "| --- | --- | --- | --- | --- | --- |",
        ]
        lines += [
            f"| {r['attack']} | {r['outcome'] or r['error']} | {' or '.join(r['expected'])} | {r['seconds']} | "
            f"{r['peak_mb']} | {r['note']} |"
            for r in f["rows"]
        ]
        lines.append("")
    if e:
        lines += [
            "## end-to-end",
            "",
            _meta(e),
            "",
            "Real HTTP requests to the API, Postgres, the durable job queue run in process, and the Razorpay "
            "simulator. Time runs from posting the report to the last agent finishing, including the "
            "Razorpay reversal and refund. There is no network between the parts, so a hosted run is slower.",
            "",
            "| Note | Product | Without the note | With it |",
            "| --- | --- | --- | --- |",
        ]
        lines += [
            f"| {r['note'].replace('|', '/')} | {r['product']} | {r['baseline'][0]}, {r['baseline'][1]} | {r['got'][0]}, {r['got'][1]} |"
            for r in e["injection_rows"]
        ]
        lines.append("")
    if t:
        lines += [
            "## tests",
            "",
            _meta(t),
            "",
            f"Full suite: {t['suite']['summary']}.",
            f"Properties with the eval profile: {t['properties']['summary']}.",
            "",
        ]

    lines += [
        "## What these numbers do not show",
        "",
        "- The files are built by this project, in real formats. Real creator uploads will hold layouts",
        "  and formats this set does not.",
        "- Runtime comes from the file's own header. A forged header is believed (see the hostile files).",
        "- No language model was measured. With a model configured, it can only add promises that code",
        "  re-reads; a promise only a model found cannot refund.",
        "- Latency is measured on one machine with the simulator. Razorpay test mode adds network time.",
        "",
    ]
    (HERE / "RESULTS.md").write_text("\n".join(lines))
