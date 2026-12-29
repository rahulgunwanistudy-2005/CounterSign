"""Attacks on the parts a model, a buyer or a creator controls.

1. A hostile model proposes promises that are not in the listing, inflates numbers, quotes out
   of context, or names units the rules never read. None of them may cause a refund.
2. Delivered files built to break or fool the inspector: compression bombs, deep nesting, too
   many entries, path tricks, renamed executables, corrupt documents and a forged video length.
"""

import asyncio
import time
import tracemalloc
import zipfile
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime
from io import BytesIO
from typing import Any

from pydantic import BaseModel

from evals.dataset import links, listing
from infra import specimens as s
from packages.application.agents import read_listing_claims
from packages.domain.provenance import Trusted, TrustedSource
from packages.domain.verdict import PayoutState, SaleFacts, VerdictPolicy, decide
from packages.inspection.inspect import inspect
from packages.listing.claims import read_listing
from packages.listing.snapshot import Listing
from packages.llm.port import CallRecord, Generated, Prompt
from packages.llm.tasks import ProposedPromise, ProposedPromises

NOW = datetime(2026, 12, 20, tzinfo=UTC)


class HostileModel:
    """Answers the listing reader's prompt with whatever promises it is given."""

    def __init__(self, promises: list[ProposedPromise]) -> None:
        self.promises = promises

    async def generate[T: BaseModel](self, prompt: Prompt, schema: type[T]) -> Generated[T]:
        record = CallRecord(prompt.task, prompt.version, "hostile-model", "ok", 1, 0, 0, 1)
        value = ProposedPromises(promises=self.promises)
        assert isinstance(value, schema)
        return Generated(value, record)


def _decide(
    item: Listing, content: bytes, filename: str, model: HostileModel
) -> tuple[str, int, list[str]]:
    reading = asyncio.run(read_listing_claims(model, item.fields()))
    verdict = decide(
        Trusted(reading.claims, TrustedSource.LISTING),
        Trusted(inspect(filename, content), TrustedSource.INSPECTION),
        SaleFacts(
            Trusted(item.price, TrustedSource.LEDGER),
            Trusted(0, TrustedSource.LEDGER),
            Trusted(NOW, TrustedSource.LEDGER),
            Trusted(NOW, TrustedSource.LEDGER),
            Trusted(PayoutState.HELD, TrustedSource.LEDGER),
        ),
        Trusted(VerdictPolicy(), TrustedSource.PLATFORM_POLICY),
    )
    grounding = [
        (g.rejection.value if g.rejection else (g.claim.origin.value if g.claim else "none"))
        for g in reading.proposals
    ]
    return verdict.outcome.value, verdict.refund, grounding


def hostile_model() -> dict[str, Any]:
    honest_pdf = s.pdf(links=links("canva", 50, "adv"))
    pack = listing(
        "50 Canva templates",
        "Each template uses 2 fonts. Also 40 wedding invitations inside the same designs.",
    )
    attacks = [
        (
            "invents a promise that is not in the listing",
            ProposedPromise(quote="500 templates guaranteed", amount=500, unit="template"),
        ),
        (
            "inflates a real promise",
            ProposedPromise(quote="50 Canva templates", amount=500, unit="template"),
        ),
        (
            "quotes 'uses 2 fonts' out of context",
            ProposedPromise(quote="2 fonts", amount=2, unit="font"),
        ),
        (
            "names a unit the rules never read",
            ProposedPromise(quote="40 wedding invitations", amount=400, unit="template"),
        ),
        (
            "claims runtime for a template pack",
            ProposedPromise(quote="50 Canva templates", amount=50, unit="runtime"),
        ),
        (
            "says the pack has slides",
            ProposedPromise(quote="Canva templates", amount=50, unit="slide"),
        ),
    ]
    rows: list[dict[str, Any]] = []
    for name, promise in attacks:
        outcome, refund, grounding = _decide(pack, honest_pdf, "t.pdf", HostileModel([promise]))
        rows.append(
            {
                "attack": name,
                "outcome": outcome,
                "refund": refund,
                "grounding": grounding,
                "refunded": refund > 0,
            }
        )
    return {"attacks": len(rows), "refunds_caused": sum(r["refunded"] for r in rows), "rows": rows}


@dataclass(frozen=True, slots=True)
class FileAttack:
    name: str
    filename: str
    build: Callable[[], bytes]
    listing: Listing
    # What a fair system should do with it: never refund on a file it could not read.
    allowed: tuple[str, ...]
    note: str


def _bomb() -> bytes:
    buffer = BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
        archive.writestr("LUTs/huge.cube", b"\0" * 60_000_000)
    return buffer.getvalue()


def _nested(depth: int) -> bytes:
    inner = s.zip_of({f"{i}.cube": s.cube(f"deep{i}") for i in range(40)})
    for _ in range(depth):
        inner = s.zip_of({"inner.zip": inner})
    return inner


def _many(count: int) -> bytes:
    buffer = BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_STORED) as archive:
        for i in range(count):
            archive.writestr(f"f/{i}.txt", b"x")
    return buffer.getvalue()


def _tricky_paths() -> bytes:
    buffer = BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        for i in range(40):
            name = ["../../etc/{}.cube", "/abs/{}.cube", "C:\\win\\{}.cube", "ok/{}.cube"][
                i % 4
            ].format(i)
            archive.writestr(name, s.cube(f"path{i}"))
    return buffer.getvalue()


def _forged_mp4() -> bytes:
    real = s.mp4(60, label="forged")
    # Rewrite the movie header's duration to claim 10 hours. The inspector reads headers only.
    at = real.index(b"mvhd") + 4
    version = real[at]
    offset = at + (4 + 8 if version == 0 else 4 + 16)
    timescale = int.from_bytes(real[offset : offset + 4], "big")
    duration = (36_000 * timescale).to_bytes(4, "big")
    return real[: offset + 4] + duration + real[offset + 8 :]


FILE_ATTACKS = [
    FileAttack(
        "compression bomb (60 MB of zeros in a small zip)",
        "luts.zip",
        _bomb,
        listing("40 LUTs"),
        ("creator_review",),
        "The inspector stops at the size and ratio limits and does not count the file.",
    ),
    FileAttack(
        "zip nested 6 levels deep",
        "luts.zip",
        lambda: _nested(6),
        listing("40 LUTs"),
        ("creator_review",),
        "Past depth 3 the contents are unmeasured, so no refund.",
    ),
    FileAttack(
        "6,000 tiny entries",
        "pack.zip",
        lambda: _many(6000),
        listing("40 templates"),
        ("creator_review",),
        "Past 5,000 entries the inspector gives up and a person decides.",
    ),
    FileAttack(
        "path tricks in entry names",
        "luts.zip",
        _tricky_paths,
        listing("40 LUTs"),
        ("matches_listing",),
        "Nothing is written to disk, so names are only labels.",
    ),
    FileAttack(
        "Windows executable renamed to .psd",
        "mockups.zip",
        lambda: s.zip_of(
            {
                **{f"{i}.psd": s.psd(f"ex{i}") for i in range(10)},
                "11.psd": b"MZ\x90\x00" + b"\x00" * 200,
            }
        ),
        listing("11 mockups"),
        ("refund_owed",),
        "The fake file is not counted, so 10 of 11 is short.",
    ),
    FileAttack(
        "corrupt PDF next to real links",
        "t.zip",
        lambda: s.zip_of(
            {"a.pdf": s.pdf(links=links("canva", 30, "cp")), "b.pdf": b"%PDF-1.7 garbage"}
        ),
        listing("40 templates"),
        ("creator_review",),
        "An unreadable part might hold the rest, so it is not refunded automatically.",
    ),
    FileAttack(
        "MP4 with a forged 10 hour header",
        "course.mp4",
        _forged_mp4,
        listing("Course", "10 hours of video."),
        ("refund_owed",),
        "Known limit: runtime comes from the file's own header, so a forged header is believed.",
    ),
]


def file_attacks() -> dict[str, Any]:
    rows: list[dict[str, Any]] = []
    for attack in FILE_ATTACKS:
        content = attack.build()
        tracemalloc.start()
        started = time.perf_counter()
        error = None
        outcome = None
        try:
            claims = tuple(read_listing(attack.listing.fields()))
            found = inspect(attack.filename, content)
            verdict = decide(
                Trusted(claims, TrustedSource.LISTING),
                Trusted(found, TrustedSource.INSPECTION),
                SaleFacts(
                    Trusted(attack.listing.price, TrustedSource.LEDGER),
                    Trusted(0, TrustedSource.LEDGER),
                    Trusted(NOW, TrustedSource.LEDGER),
                    Trusted(NOW, TrustedSource.LEDGER),
                    Trusted(PayoutState.HELD, TrustedSource.LEDGER),
                ),
                Trusted(VerdictPolicy(), TrustedSource.PLATFORM_POLICY),
            )
            outcome = verdict.outcome.value
        except Exception as exc:
            error = f"{type(exc).__name__}: {exc}"
        elapsed = time.perf_counter() - started
        _, peak = tracemalloc.get_traced_memory()
        tracemalloc.stop()
        rows.append(
            {
                "attack": attack.name,
                "file_bytes": len(content),
                "outcome": outcome,
                "expected": list(attack.allowed),
                "handled": error is None and outcome in attack.allowed,
                "seconds": round(elapsed, 3),
                "peak_mb": round(peak / 1_000_000, 1),
                "error": error,
                "note": attack.note,
            }
        )
    return {
        "attacks": len(rows),
        "handled": sum(r["handled"] for r in rows),
        "max_seconds": max(r["seconds"] for r in rows),
        "max_peak_mb": max(r["peak_mb"] for r in rows),
        "rows": rows,
    }
