"""Pages, slides, rows and links inside documents."""

import csv
import io
import re
import zipfile
from dataclasses import dataclass, field
from urllib.parse import parse_qs, urlsplit

from pypdf import PdfReader
from pypdf.errors import PyPdfError

MAX_PDF_PAGES = 5000
MAX_TEXT_PAGES = 300
MAX_ROWS = 2_000_000
_URL = re.compile(r"https?://[^\s<>\"'()\]\[{}]+", re.IGNORECASE)


@dataclass(frozen=True, slots=True)
class Link:
    url: str
    key: str  # what makes two links the same item
    family: str  # "template" or "video"


@dataclass(slots=True)
class PdfFacts:
    pages: int | None = None
    links: list[Link] = field(default_factory=list)
    problem: str | None = None


def read_pdf(content: bytes) -> PdfFacts:
    facts = PdfFacts()
    try:
        reader = PdfReader(io.BytesIO(content), strict=False)
        if reader.is_encrypted and not reader.decrypt(""):
            facts.problem = "the PDF is locked with a password"
            return facts
        pages = reader.pages
        count = len(pages)
        if count > MAX_PDF_PAGES:
            facts.problem = f"the PDF has more than {MAX_PDF_PAGES:,} pages"
            return facts
        facts.pages = count
        urls: list[str] = []
        for index, page in enumerate(pages):
            for annotation in page.get("/Annots") or []:
                action = annotation.get_object().get("/A")
                if action is not None:
                    uri = action.get_object().get("/URI")
                    if uri:
                        urls.append(str(uri))
            if index < MAX_TEXT_PAGES:
                urls.extend(_URL.findall(page.extract_text() or ""))
        facts.links = unique_links(urls)
    except (PyPdfError, ValueError, KeyError, TypeError, AttributeError, RecursionError) as exc:
        facts.problem = f"the PDF could not be read ({type(exc).__name__})"
    return facts


def links_in_text(text: str) -> list[Link]:
    return unique_links(_URL.findall(text))


def unique_links(urls: list[str]) -> list[Link]:
    seen: dict[str, Link] = {}
    for url in urls:
        link = classify_link(url.rstrip(".,;:"))
        if link is not None and link.key not in seen:
            seen[link.key] = link
    return list(seen.values())


def classify_link(url: str) -> Link | None:
    """Template and video links, keyed so that two forms of one link count once."""
    try:
        parts = urlsplit(url)
    except ValueError:
        return None
    host = (parts.hostname or "").lower().removeprefix("www.")
    segments = [s for s in parts.path.split("/") if s]
    if host == "canva.com" and len(segments) >= 2 and segments[0] == "design":
        return Link(url, f"canva:{segments[1]}", "template")
    if (host == "notion.so" or host.endswith(".notion.site")) and segments:
        page = segments[-1].rsplit("-", 1)[-1]
        return Link(url, f"notion:{page.lower()}", "template")
    if host == "figma.com" and len(segments) >= 2 and segments[0] in ("file", "design", "proto"):
        return Link(url, f"figma:{segments[1]}", "template")
    if host == "figma.com" and len(segments) >= 3 and segments[0] == "community":
        return Link(url, f"figma:{segments[2]}", "template")
    google = ("document", "presentation", "spreadsheets")
    if host == "docs.google.com" and len(segments) >= 3 and segments[0] in google:
        return Link(url, f"google:{segments[2]}", "template") if segments[1] == "d" else None
    if host == "youtube.com" and segments[:1] == ["watch"]:
        video = parse_qs(parts.query).get("v", [""])[0]
        return Link(url, f"youtube:{video}", "video") if video else None
    if host == "youtu.be" and segments:
        return Link(url, f"youtube:{segments[0]}", "video")
    if host == "vimeo.com" and segments and segments[0].isdigit():
        return Link(url, f"vimeo:{segments[0]}", "video")
    if host == "loom.com" and len(segments) >= 2 and segments[0] == "share":
        return Link(url, f"loom:{segments[1]}", "video")
    return None


@dataclass(frozen=True, slots=True)
class OfficeFacts:
    slides: int | None = None
    pages: int | None = None
    rows: int | None = None


_SLIDE = re.compile(r"^ppt/slides/slide\d+\.xml$")
_SHEET = re.compile(r"^xl/worksheets/sheet\d+\.xml$")
_DIMENSION = re.compile(rb'<dimension ref="[A-Z]+\d+(?::[A-Z]+(\d+))?"')
_PAGES = re.compile(rb"<Pages>(\d+)</Pages>")
_ROW = re.compile(rb"<row[ >]")
MAX_XML = 50_000_000


def read_office(archive: zipfile.ZipFile) -> OfficeFacts:
    names = archive.namelist()
    slides = sum(1 for name in names if _SLIDE.match(name))
    if slides:
        return OfficeFacts(slides=slides)
    if "docProps/app.xml" in names and any(n.startswith("word/") for n in names):
        match = _PAGES.search(_read(archive, "docProps/app.xml"))
        return OfficeFacts(pages=int(match.group(1)) if match else None)
    sheets = [name for name in names if _SHEET.match(name)]
    if sheets:
        rows = 0
        for name in sheets:
            xml = _read(archive, name)
            match = _DIMENSION.search(xml)
            count = int(match.group(1)) if match and match.group(1) else len(_ROW.findall(xml))
            # The first row of a sheet is taken as its header.
            rows += max(count - 1, 0)
        return OfficeFacts(rows=min(rows, MAX_ROWS))
    return OfficeFacts()


def _read(archive: zipfile.ZipFile, name: str) -> bytes:
    with archive.open(name) as handle:
        return handle.read(MAX_XML)


def office_kind(archive: zipfile.ZipFile) -> str | None:
    names = set(archive.namelist())
    if "[Content_Types].xml" not in names:
        return None
    for prefix, kind in (("ppt/", "pptx"), ("word/", "docx"), ("xl/", "xlsx")):
        if any(name.startswith(prefix) for name in names):
            return kind
    return None


def count_csv_rows(content: bytes) -> int:
    text = content.decode("utf-8", errors="replace")
    sample = text[:8192]
    try:
        dialect: type[csv.Dialect] | csv.Dialect = csv.Sniffer().sniff(sample, delimiters=",;\t|")
    except csv.Error:
        dialect = csv.excel
    rows = 0
    first: list[str] | None = None
    for row in csv.reader(io.StringIO(text), dialect):
        if not any(cell.strip() for cell in row):
            continue
        if first is None:
            first = row
        rows += 1
        if rows > MAX_ROWS:
            break
    if first is not None and not any(re.search(r"\d", cell) for cell in first):
        rows -= 1
    return max(rows, 0)


def count_svg_symbols(content: bytes) -> int:
    """A sprite sheet holds one icon per <symbol>. A plain SVG is one image."""
    return max(content.count(b"<symbol"), 1)


def is_valid_cube(content: bytes) -> bool:
    head = content[:65536]
    return b"LUT_3D_SIZE" in head or b"LUT_1D_SIZE" in head
