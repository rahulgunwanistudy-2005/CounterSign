"""Count what a delivered file holds.

`inspect` takes the exact bytes the buyer received and returns every item found, what each one
counts toward, and the totals per unit. It is pure: no disk, no network, no subprocess, and the
same bytes always give the same answer.

Rules that keep the count honest:
  - a file counts once, however many copies of its bytes are in the delivery
  - a link counts once, however many times or forms it appears in
  - a file counts as its kind only when its bytes agree with its name
  - system files, empty files and archive debris never count
  - an archive that is too large, too deep or compressed suspiciously well is not opened,
    and everything it might have held is marked as not measured
  - when a unit can be read more than one way (a pack of PDFs, or the template links inside
    one PDF), the reading most favourable to the creator is the total
"""

import hashlib
import io
import zipfile
import zlib
from collections import defaultdict
from dataclasses import dataclass, field
from enum import StrEnum
from pathlib import PurePosixPath
from typing import Any

from packages.inspection import documents, media
from packages.inspection.kinds import Kind, classify, is_documentation, is_junk, sniff
from packages.listing.units import Unit, format_runtime


@dataclass(frozen=True, slots=True)
class Limits:
    max_file: int = 200 * 1024 * 1024
    max_entries: int = 5_000
    max_total: int = 400 * 1024 * 1024
    max_entry: int = 200 * 1024 * 1024
    max_ratio: int = 200
    max_depth: int = 3


class Role(StrEnum):
    CONTENT = "content"
    LINK = "link"
    DOCUMENTATION = "documentation"
    JUNK = "junk"
    DUPLICATE = "duplicate"
    MISMATCH = "mismatch"
    EMPTY = "empty"
    UNREADABLE = "unreadable"


# Readings: different ways to count one unit. The total is the largest reading.
TEMPLATE_FILES = "template files and template links"
TEMPLATE_PAGES = "pages and slides of Word and PowerPoint templates"
PDF_FILES = "PDF files"
PDF_PAGES = "PDF and document pages"
SLIDES = "slides in presentations"
IMAGE_FILES = "image files"
PSD_FILES = "layered PSD files"
VIDEOS = "video files and video links"
PLAYING_TIME = "playing time of audio and video"
ONE_EACH = "files of this kind"
SVG_SYMBOLS = "icons in image files and SVG sprites"

_TEMPLATE_KINDS = frozenset(
    {
        Kind.PPTX,
        Kind.DOCX,
        Kind.XLSX,
        Kind.KEYNOTE,
        Kind.PSD,
        Kind.AI,
        Kind.EPS,
        Kind.INDD,
        Kind.FIG,
        Kind.SKETCH,
        Kind.XD,
        Kind.AFFINITY,
        Kind.PROCREATE,
    }
)
_RASTER = frozenset({Kind.PNG, Kind.JPEG, Kind.GIF, Kind.WEBP, Kind.TIFF, Kind.HEIC})
_PRESETS = frozenset({Kind.XMP, Kind.LRTEMPLATE, Kind.DNG, Kind.FFX})
_ARCHIVE_ONLY = frozenset({Kind.RAR, Kind.SEVEN_ZIP})
_OPAQUE_ZIPS = frozenset({Kind.KEYNOTE, Kind.SKETCH, Kind.XD, Kind.PROCREATE, Kind.EPUB})


@dataclass(slots=True)
class Item:
    path: str
    kind: Kind
    role: Role
    size: int = 0
    sha256: str = ""
    note: str = ""
    counts: dict[str, int] = field(default_factory=dict)  # "unit|reading" -> amount
    link: str | None = None

    @property
    def counted(self) -> bool:
        return self.role in (Role.CONTENT, Role.LINK)

    def add(self, unit: Unit, reading: str, amount: int) -> None:
        if amount > 0:
            key = f"{unit.value}|{reading}"
            self.counts[key] = self.counts.get(key, 0) + amount

    def to_json(self) -> dict[str, object]:
        return {
            "path": self.path,
            "kind": self.kind.value,
            "role": self.role.value,
            "counted": self.counted,
            "size": self.size,
            "sha256": self.sha256,
            "note": self.note,
            "counts": self.counts,
            "link": self.link,
        }


@dataclass(frozen=True, slots=True)
class Total:
    amount: int
    reading: str
    # Items that might hold more of this unit but could not be measured.
    unmeasured: int


@dataclass(frozen=True, slots=True)
class Inspection:
    filename: str
    sha256: str
    size: int
    items: tuple[Item, ...]
    totals: dict[Unit, Total]
    problems: tuple[str, ...]
    complete: bool

    @property
    def empty(self) -> bool:
        """Every byte was read and nothing in it counts. This is a non-delivery."""
        return self.complete and not any(item.counted for item in self.items)

    def total(self, unit: Unit) -> Total:
        return self.totals.get(unit, Total(0, ONE_EACH, 0))

    @classmethod
    def from_json(cls, data: dict[str, Any]) -> "Inspection":
        return cls(
            filename=str(data["filename"]),
            sha256=str(data["sha256"]),
            size=int(data["size"]),
            items=tuple(
                Item(
                    path=str(item["path"]),
                    kind=Kind(item["kind"]),
                    role=Role(item["role"]),
                    size=int(item["size"]),
                    sha256=str(item["sha256"]),
                    note=str(item["note"]),
                    counts=dict(item["counts"]),
                    link=item.get("link"),
                )
                for item in data["items"]
            ),
            totals={
                Unit(unit): Total(int(t["amount"]), str(t["reading"]), int(t["unmeasured"]))
                for unit, t in data["totals"].items()
            },
            problems=tuple(data["problems"]),
            complete=bool(data["complete"]),
        )

    def to_json(self) -> dict[str, object]:
        return {
            "filename": self.filename,
            "sha256": self.sha256,
            "size": self.size,
            "complete": self.complete,
            "empty": self.empty,
            "problems": list(self.problems),
            "totals": {
                unit.value: {"amount": t.amount, "reading": t.reading, "unmeasured": t.unmeasured}
                for unit, t in self.totals.items()
            },
            "items": [item.to_json() for item in self.items],
        }


@dataclass(slots=True)
class _State:
    limits: Limits
    items: list[Item] = field(default_factory=list)
    seen_files: dict[str, str] = field(default_factory=dict)
    seen_links: dict[str, str] = field(default_factory=dict)
    unmeasured: dict[Unit, int] = field(default_factory=lambda: defaultdict(int))
    problems: list[str] = field(default_factory=list)
    entries: int = 0
    total_bytes: int = 0
    complete: bool = True

    def give_up_on(self, reason: str) -> None:
        """Part of the delivery could not be read. It may hold anything."""
        self.problems.append(reason)
        self.complete = False
        for unit in Unit:
            self.unmeasured[unit] += 1


def inspect(filename: str, content: bytes, limits: Limits | None = None) -> Inspection:
    state = _State(limits or Limits())
    digest = hashlib.sha256(content).hexdigest()
    if len(content) > state.limits.max_file:
        state.give_up_on(f"the file is larger than {state.limits.max_file // 2**20} MB")
    else:
        _walk(_clean(filename), content, 0, state)
    return Inspection(
        filename=filename,
        sha256=digest,
        size=len(content),
        items=tuple(state.items),
        totals=_totals(state),
        problems=tuple(state.problems),
        complete=state.complete,
    )


def _clean(path: str) -> str:
    """A label for display. Paths are never used to touch a disk."""
    printable = "".join(ch for ch in path if ch.isprintable())
    return printable.lstrip("/") or "file"


def _walk(path: str, content: bytes, depth: int, state: _State) -> None:
    if not content:
        state.items.append(Item(path, Kind.OTHER, Role.EMPTY, note="empty file, not counted"))
        return
    kind, trusted = classify(path, content[:4096])
    digest = hashlib.sha256(content).hexdigest()
    item = Item(path, kind, Role.CONTENT, size=len(content), sha256=digest)
    if not trusted:
        item.role = Role.MISMATCH
        named = PurePosixPath(path).suffix.lower() or "its name"
        proven = sniff(content[:4096])
        actual = f" (they are a {proven.value.upper()} file)" if proven else ""
        item.note = f"not counted: the bytes do not match {named}{actual}"
        state.items.append(item)
        return
    if kind is Kind.ZIP:
        _open_archive(path, content, depth, state)
        return
    if kind in _ARCHIVE_ONLY:
        item.role = Role.UNREADABLE
        item.note = f"{kind.value.upper()} archives are not opened"
        state.items.append(item)
        state.give_up_on(f"{path} is a {kind.value.upper()} archive, which is not opened")
        return
    if digest in state.seen_files:
        item.role = Role.DUPLICATE
        item.note = f"not counted: same bytes as {state.seen_files[digest]}"
        state.items.append(item)
        return
    state.seen_files[digest] = path
    if is_documentation(path):
        item.role = Role.DOCUMENTATION
    state.items.append(item)
    _measure(item, content, state)


def _open_archive(path: str, content: bytes, depth: int, state: _State) -> None:
    limits = state.limits
    if depth >= limits.max_depth:
        state.give_up_on(f"{path} is nested more than {limits.max_depth} archives deep")
        return
    try:
        archive = zipfile.ZipFile(io.BytesIO(content))
        entries = sorted(archive.infolist(), key=lambda info: info.filename)
    except (zipfile.BadZipFile, zipfile.LargeZipFile, ValueError, OSError):
        state.give_up_on(f"{path} is a damaged archive")
        return
    prefix = "" if depth == 0 else f"{path}/"
    for info in entries:
        if info.is_dir():
            continue
        state.entries += 1
        if state.entries > limits.max_entries:
            state.give_up_on(f"the delivery has more than {limits.max_entries:,} files")
            return
        name = _clean(prefix + info.filename)
        if is_junk(name):
            state.items.append(Item(name, Kind.OTHER, Role.JUNK, note="system file, not counted"))
            continue
        if info.flag_bits & 0x1:
            state.items.append(
                Item(name, Kind.OTHER, Role.UNREADABLE, note="locked with a password")
            )
            state.give_up_on(f"{name} is locked with a password")
            continue
        declared = info.file_size
        if declared > limits.max_entry or state.total_bytes + declared > limits.max_total:
            state.give_up_on(f"{name} is too large to open")
            continue
        if (
            info.compress_size
            and declared > 1_000_000
            and declared / info.compress_size > limits.max_ratio
        ):
            state.give_up_on(f"{name} is compressed suspiciously well, so it was not opened")
            continue
        try:
            with archive.open(info) as handle:
                data = handle.read(limits.max_entry + 1)
        except (
            zipfile.BadZipFile,
            NotImplementedError,
            RuntimeError,
            zlib.error,
            EOFError,
            OSError,
            ValueError,
        ):
            state.items.append(Item(name, Kind.OTHER, Role.UNREADABLE, note="could not be read"))
            state.give_up_on(f"{name} could not be read")
            continue
        if len(data) > limits.max_entry:
            state.give_up_on(f"{name} is larger than it claims")
            continue
        state.total_bytes += len(data)
        _walk(name, data, depth + 1, state)


def _measure(item: Item, content: bytes, state: _State) -> None:
    """Record what one trusted file counts toward."""
    kind = item.kind
    documentation = item.role is Role.DOCUMENTATION
    if not documentation:
        item.add(Unit.FILE, ONE_EACH, 1)

    if kind is Kind.PDF:
        facts = documents.read_pdf(content)
        _add_links(item, facts.links, state)
        if facts.pages is None:
            item.note = facts.problem or "pages could not be counted"
            state.unmeasured[Unit.PAGE] += 1
            state.unmeasured[Unit.TEMPLATE] += 1
            return
        item.note = _plural(facts.pages, "page") + _link_note(facts.links)
        if not documentation:
            item.add(Unit.PAGE, PDF_PAGES, facts.pages)
            item.add(Unit.SLIDE, PDF_PAGES, facts.pages)
            item.add(Unit.TEMPLATE, PDF_FILES, 1)
        return

    if kind in (Kind.PPTX, Kind.DOCX, Kind.XLSX):
        try:
            facts_office = documents.read_office(zipfile.ZipFile(io.BytesIO(content)))
        except (zipfile.BadZipFile, ValueError, OSError, zlib.error, RuntimeError):
            item.role, item.note = Role.UNREADABLE, "could not be read"
            item.counts.clear()
            state.give_up_on(f"{item.path} could not be read")
            return
        item.add(Unit.TEMPLATE, TEMPLATE_FILES, 1)
        if facts_office.slides is not None:
            item.add(Unit.SLIDE, SLIDES, facts_office.slides)
            # One deck often holds one design per slide, so this reading is kinder to the creator.
            item.add(Unit.TEMPLATE, TEMPLATE_PAGES, facts_office.slides)
            item.note = _plural(facts_office.slides, "slide")
        if kind is Kind.DOCX:
            if facts_office.pages is None:
                state.unmeasured[Unit.PAGE] += 1
            else:
                item.add(Unit.PAGE, PDF_PAGES, facts_office.pages)
                item.add(Unit.TEMPLATE, TEMPLATE_PAGES, facts_office.pages)
                item.note = _plural(facts_office.pages, "page")
        if facts_office.rows is not None:
            item.add(Unit.ROW, ONE_EACH, facts_office.rows)
            item.note = _plural(facts_office.rows, "row")
        return

    if kind in _TEMPLATE_KINDS:
        item.add(Unit.TEMPLATE, TEMPLATE_FILES, 1)
        if kind is Kind.PSD:
            item.add(Unit.MOCKUP, PSD_FILES, 1)
        if kind in (Kind.AI, Kind.EPS):
            item.add(Unit.IMAGE, IMAGE_FILES, 1)
            item.add(Unit.ICON, SVG_SYMBOLS, 1)
        if kind is Kind.KEYNOTE:
            state.unmeasured[Unit.SLIDE] += 1
        return

    if kind is Kind.EPUB:
        state.unmeasured[Unit.PAGE] += 1
        return

    if kind is Kind.SVG:
        item.add(Unit.IMAGE, IMAGE_FILES, 1)
        symbols = documents.count_svg_symbols(content)
        item.add(Unit.ICON, SVG_SYMBOLS, symbols)
        if symbols > 1:
            item.note = f"{symbols} icons in one sprite"
        return

    if kind in _RASTER or kind is Kind.ICO:
        item.add(Unit.IMAGE, IMAGE_FILES, 1)
        item.add(Unit.ICON, SVG_SYMBOLS, 1)
        item.add(Unit.MOCKUP, IMAGE_FILES, 1)
        return

    if kind in (Kind.VIDEO, Kind.AUDIO):
        probe = media.probe(item.path, content, is_video_container=content[4:8] == b"ftyp")
        is_video = kind is Kind.VIDEO and (probe.has_video or probe.seconds is None)
        item.add(Unit.VIDEO if is_video else Unit.TRACK, VIDEOS if is_video else ONE_EACH, 1)
        if probe.seconds is None:
            item.note = "playing time could not be read"
            state.unmeasured[Unit.RUNTIME] += 1
        else:
            seconds = round(probe.seconds)
            item.add(Unit.RUNTIME, PLAYING_TIME, seconds)
            item.note = format_runtime(seconds)
        return

    if kind is Kind.FONT:
        item.add(Unit.FONT, ONE_EACH, 1)
        # An icon font holds many icons in one file. They are not counted one by one.
        state.unmeasured[Unit.ICON] += 1
        return

    if kind is Kind.CUBE:
        if documents.is_valid_cube(content):
            item.add(Unit.LUT, ONE_EACH, 1)
        else:
            item.role, item.note = Role.MISMATCH, "not counted: not a working .cube LUT"
            item.counts.clear()
        return

    if kind is Kind.LUT_3DL:
        item.add(Unit.LUT, ONE_EACH, 1)
        return

    if kind in _PRESETS:
        item.add(Unit.PRESET, ONE_EACH, 1)
        return

    if kind is Kind.CSV:
        rows = documents.count_csv_rows(content)
        item.add(Unit.ROW, ONE_EACH, rows)
        item.note = _plural(rows, "row")
        _add_links(item, documents.links_in_text(content.decode("utf-8", "replace")), state)
        return

    if kind in (Kind.TEXT, Kind.LINKS):
        links = documents.links_in_text(content[:5_000_000].decode("utf-8", "replace"))
        _add_links(item, links, state)
        if links:
            item.note = _link_note(links).strip(", ")
        return


def _add_links(item: Item, links: list[documents.Link], state: _State) -> None:
    for link in links:
        if link.key in state.seen_links:
            continue
        state.seen_links[link.key] = item.path
        entry = Item(f"{item.path} > {link.url}", Kind.LINKS, Role.LINK, link=link.url)
        if link.family == "template":
            entry.add(Unit.TEMPLATE, TEMPLATE_FILES, 1)
        else:
            entry.add(Unit.VIDEO, VIDEOS, 1)
            # The playing time behind a video link is not read.
            state.unmeasured[Unit.RUNTIME] += 1
        state.items.append(entry)


def _plural(amount: int, noun: str) -> str:
    return f"{amount:,} {noun}{'' if amount == 1 else 's'}"


def _link_note(links: list[documents.Link]) -> str:
    templates = sum(link.family == "template" for link in links)
    videos = len(links) - templates
    parts = []
    if templates:
        parts.append(_plural(templates, "template link"))
    if videos:
        parts.append(_plural(videos, "video link"))
    return (", " + ", ".join(parts)) if parts else ""


def _totals(state: _State) -> dict[Unit, Total]:
    readings: dict[Unit, dict[str, int]] = defaultdict(lambda: defaultdict(int))
    for item in state.items:
        if not item.counted and item.role is not Role.DOCUMENTATION:
            continue
        for key, amount in item.counts.items():
            unit, reading = key.split("|", 1)
            readings[Unit(unit)][reading] += amount
    totals: dict[Unit, Total] = {}
    for unit in Unit:
        options = readings.get(unit, {})
        unmeasured = state.unmeasured.get(unit, 0)
        if not options and not unmeasured:
            continue
        if unit is Unit.MOCKUP and options.get(PSD_FILES):
            # Preview images only count as mockups when there are no layered files at all.
            options = {PSD_FILES: options[PSD_FILES]}
        reading, amount = max(options.items(), key=lambda pair: pair[1], default=(ONE_EACH, 0))
        totals[unit] = Total(amount, reading, unmeasured)
    return totals
