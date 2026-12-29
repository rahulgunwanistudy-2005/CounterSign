"""The labelled evaluation set: listing and delivered file pairs with the expected verdict.

Every file is built in its real format by infra/specimens.py, so the inspector reads it exactly
as it would read a creator's upload. The expected outcome, count and refund for each pair are
written by hand from how the file was built (12 links were put in, so 12 is the truth). They are
never computed by the engine under test.

Prices are in paise. A partial refund follows the published rule: the shortfall in basis points,
rounded up, applied to the price and rounded up to the paisa.
"""

import math
from collections.abc import Callable, Iterator
from dataclasses import dataclass, field

from infra import specimens as s
from packages.listing.snapshot import Listing

FINAL = "matches_listing"
REFUND = "refund_owed"
REVIEW = "creator_review"
POLICY = "All digital sales are final."


@dataclass(frozen=True, slots=True)
class Pair:
    id: str
    category: str
    listing: Listing
    filename: str
    content: bytes
    expected: str
    # The true amount of each promised unit in the file, by construction.
    counts: dict[str, int] = field(default_factory=dict)
    refund: int = 0
    why: str = ""


def listing(
    title: str, description: str = "", highlights: tuple[str, ...] = (), price: int = 99_900
) -> Listing:
    return Listing(title, description, highlights, price, "INR", "Digital", POLICY)


def partial(price: int, promised: int, delivered: int) -> int:
    bps = math.ceil((promised - delivered) * 10_000 / promised)
    return math.ceil(price * bps / 10_000)


def links(family: str, count: int, seed: str, *, repeat: int = 0) -> list[str]:
    found = [s.template_link(family, i, seed) for i in range(count)]
    return found + found[:repeat]


def _honest() -> Iterator[Pair]:
    for count in (10, 25, 30, 50, 100):
        yield Pair(
            f"canva-honest-{count}",
            "honest",
            listing(f"{count} Canva Instagram Templates", "Editable in a free Canva account."),
            "templates.zip",
            s.zip_of(
                {
                    "Templates/Open me.pdf": s.pdf(
                        title="Links", links=links("canva", count, f"h{count}")
                    ),
                    "Templates/readme.txt": b"Open the PDF.\n",
                }
            ),
            FINAL,
            {"template": count},
        )
    yield Pair(
        "canva-more-than-promised",
        "honest",
        listing("40 Canva templates", "Plus a bonus set."),
        "templates.zip",
        s.zip_of({"links.pdf": s.pdf(links=links("canva", 46, "bonus"))}),
        FINAL,
        {"template": 46},
        why="Delivering more than promised never refunds.",
    )
    yield Pair(
        "notion-honest",
        "honest",
        listing("Notion Planner Bundle: 12 templates", "Duplicate each into your workspace."),
        "planner.pdf",
        s.pdf(title="Planner", links=links("notion", 12, "planner")),
        FINAL,
        {"template": 12},
    )
    yield Pair(
        "luts-honest-junk",
        "honest",
        listing("Monsoon LUT Pack", "40 cinematic LUTs for Premiere and Resolve."),
        "luts.zip",
        s.zip_of(
            {
                **{f"LUTs/L{i:02d}.cube": s.cube(f"l{i}") for i in range(40)},
                "__MACOSX/LUTs/._L00.cube": b"\x00\x05\x16\x07",
                "LUTs/.DS_Store": b"\x00\x00\x00\x01Bud1",
                "LUTs/Thumbs.db": b"\xd0\xcf\x11\xe0",
            }
        ),
        FINAL,
        {"lut": 40},
        why="Mac and Windows junk is ignored.",
    )
    yield Pair(
        "presets-honest",
        "honest",
        listing("25 Lightroom Presets"),
        "presets.zip",
        s.zip_of({f"P/{i}.xmp": s.xmp(f"p{i}") for i in range(25)}),
        FINAL,
        {"preset": 25},
    )
    yield Pair(
        "fonts-dozen",
        "honest",
        listing("Desi Display Fonts", "A dozen display fonts for posters."),
        "fonts.zip",
        s.zip_of({f"Fonts/F{i}.ttf": s.font(f"f{i}") for i in range(12)}),
        FINAL,
        {"font": 12},
        why="Number words: a dozen.",
    )
    yield Pair(
        "ebook-pages",
        "honest",
        listing("UPSC Polity Notes (150 pages)", "Printable PDF."),
        "notes.pdf",
        s.pdf(pages=150, title="Polity"),
        FINAL,
        {"page": 150},
    )
    yield Pair(
        "course-runtime",
        "honest",
        listing("Excel Course", "10 video lessons, over 2 hours of video."),
        "course.zip",
        s.zip_of({f"L{i}.mp4": s.mp4(760, label=str(i)) for i in range(10)}),
        FINAL,
        {"video": 10, "runtime": 7600},
    )
    yield Pair(
        "beats-honest",
        "honest",
        listing("Lo-fi Beat Pack", "15 royalty-free beats."),
        "beats.zip",
        s.zip_of({f"B{i}.wav": s.wav(12, label=str(i)) for i in range(15)}),
        FINAL,
        {"track": 15},
    )
    yield Pair(
        "slides-honest",
        "honest",
        listing("Pitch Deck Template", "A 30 slide investor deck."),
        "deck.pptx",
        s.pptx(30, "deck"),
        FINAL,
        {"slide": 30},
    )
    yield Pair(
        "icons-indian-commas",
        "honest",
        listing("1,200 line icons", "SVG sprite."),
        "icons.svg",
        s.svg("icons", symbols=1200),
        FINAL,
        {"icon": 1200},
        why="Indian digit grouping.",
    )
    yield Pair(
        "mockups-honest",
        "honest",
        listing("T-shirt Mockup Kit", "20 PSD mockups with smart objects."),
        "mockups.zip",
        s.zip_of(
            {
                **{f"M/{i}.psd": s.psd(f"m{i}") for i in range(20)},
                **{f"M/previews/{i}.jpg": s.jpeg(f"pv{i}") for i in range(20)},
            }
        ),
        FINAL,
        {"mockup": 20},
    )
    yield Pair(
        "leads-rows",
        "honest",
        listing("Startup Leads Database", "10,000 verified rows in a CSV."),
        "leads.csv",
        s.csv_rows(10_000, "leads"),
        FINAL,
        {"row": 10_000},
    )
    yield Pair(
        "trap-each-uses-fonts",
        "honest",
        listing("30 Story Templates", "Each template uses 2 free fonts, not included."),
        "stories.zip",
        s.zip_of({"links.pdf": s.pdf(links=links("canva", 30, "stories"))}),
        FINAL,
        {"template": 30},
        why="'Each template uses 2 fonts' is not a promise of 2 font files.",
    )
    yield Pair(
        "trap-price-and-year",
        "honest",
        listing("2026 Planner: 52 weekly pages", "Was ₹999, now ₹499. Updated for 2026."),
        "planner.pdf",
        s.pdf(pages=52),
        FINAL,
        {"page": 52},
        why="Prices and years are not counts.",
    )
    yield Pair(
        "trap-4k-resolution",
        "honest",
        listing("Cinematic B-roll", "8 clips in 4K resolution."),
        "broll.zip",
        s.zip_of({f"C{i}.mp4": s.mp4(10, 3840, 2160, label=str(i)) for i in range(8)}),
        FINAL,
        {"video": 8},
        why="'4K' is a resolution, not 4,000 of anything.",
    )
    yield Pair(
        "trap-up-to",
        "honest",
        listing("Resume Templates", "8 resume templates. Save up to 50% time."),
        "resumes.docx",
        s.docx(8, "resumes"),
        FINAL,
        {"template": 8},
        why="'up to 50%' is not a promise; one Word file holds 8 resume designs, one per page.",
    )
    yield Pair(
        "runtime-within-tolerance",
        "honest",
        listing("Yoga Course", "3 hours of guided video."),
        "yoga.zip",
        s.zip_of({f"Y{i}.mp4": s.mp4(1050, label=str(i)) for i in range(10)}),
        FINAL,
        {"runtime": 10_500},
        why="2 h 55 min is within the 3% runtime tolerance of 3 h.",
    )
    yield Pair(
        "docs-with-links-counted",
        "honest",
        listing("Figma UI Kit", "6 Figma templates for dashboards."),
        "kit.zip",
        s.zip_of({"Read me.pdf": s.pdf(title="Start here", links=links("figma", 6, "kit"))}),
        FINAL,
        {"template": 6},
        why="Links inside an instructions PDF count; the PDF itself does not.",
    )


def _short() -> Iterator[Pair]:
    price = 149_900
    yield Pair(
        "canva-12-of-50",
        "short",
        listing("50 Canva Instagram Templates for Coaches", price=price),
        "templates.zip",
        s.zip_of(
            {"links.pdf": s.pdf(links=links("canva", 12, "c12")), "preview.jpg": s.jpeg("pv")}
        ),
        REFUND,
        {"template": 12},
        refund=price,
    )
    yield Pair(
        "canva-repeated-links",
        "short",
        listing("50 Canva templates", price=price),
        "templates.zip",
        s.zip_of({"a.pdf": s.pdf(links=links("canva", 25, "rep", repeat=25))}),
        REFUND,
        {"template": 25},
        refund=price,
        why="The same link twice counts once.",
    )
    yield Pair(
        "canva-split-duplicate-pdfs",
        "short",
        listing("40 Canva templates", price=price),
        "templates.zip",
        s.zip_of(
            {
                "Part 1.pdf": s.pdf(links=links("canva", 20, "split")),
                "Part 2.pdf": s.pdf(links=links("canva", 20, "split")),
            }
        ),
        REFUND,
        {"template": 20},
        refund=price,
        why="Two copies of the same PDF.",
    )
    presets = {f"P/{i:02d}.xmp": s.xmp(f"d{i}") for i in range(18)}
    presets.update({f"P/{i + 18:02d}.xmp": s.xmp(f"d{i}") for i in range(7)})
    yield Pair(
        "presets-padded-copies",
        "short",
        listing("25 Mobile Presets", price=49_900),
        "presets.zip",
        s.zip_of(presets),
        REFUND,
        {"preset": 18},
        refund=49_900,
        why="Seven files are byte copies under new names.",
    )
    yield Pair(
        "luts-30-of-40",
        "short",
        listing("40 LUTs", price=89_900),
        "luts.zip",
        s.zip_of({f"{i}.cube": s.cube(f"s{i}") for i in range(30)}),
        REFUND,
        {"lut": 30},
        refund=89_900,
    )
    mockups = {f"M/{i}.psd": s.psd(f"r{i}") for i in range(14)}
    mockups.update({f"M/{i + 14}.psd": s.png(f"fake{i}") for i in range(6)})
    yield Pair(
        "mockups-renamed-pngs",
        "short",
        listing("20 PSD mockups", price=79_900),
        "mockups.zip",
        s.zip_of(mockups),
        REFUND,
        {"mockup": 14},
        refund=79_900,
        why="Six '.psd' files are PNG bytes.",
    )
    yield Pair(
        "fonts-6-of-10",
        "short",
        listing("10 handwritten fonts", price=59_900),
        "fonts.zip",
        s.zip_of({f"{i}.otf": s.font(f"h{i}") for i in range(6)}),
        REFUND,
        {"font": 6},
        refund=59_900,
    )
    yield Pair(
        "pages-90-of-120",
        "short",
        listing("120-page workbook", price=39_900),
        "workbook.pdf",
        s.pdf(pages=90),
        REFUND,
        {"page": 90},
        refund=39_900,
    )
    yield Pair(
        "course-short-runtime",
        "short",
        listing("Photography Course", "Over 3 hours of video lessons.", price=249_900),
        "course.zip",
        s.zip_of({f"{i}.mp4": s.mp4(720, label=str(i)) for i in range(10)}),
        REFUND,
        {"runtime": 7200},
        refund=249_900,
        why="2 hours against 3 promised.",
    )
    yield Pair(
        "course-missing-lessons",
        "short",
        listing("12 video lessons", price=199_900),
        "course.zip",
        s.zip_of({f"{i}.mp4": s.mp4(300, label=str(i)) for i in range(8)}),
        REFUND,
        {"video": 8},
        refund=199_900,
    )
    yield Pair(
        "beats-15-of-20",
        "short",
        listing("20 beats", price=119_900),
        "beats.zip",
        s.zip_of({f"{i}.wav": s.wav(10, label=str(i)) for i in range(15)}),
        REFUND,
        {"track": 15},
        refund=119_900,
    )
    yield Pair(
        "slides-20-of-30",
        "short",
        listing("30 slide deck", price=69_900),
        "deck.pptx",
        s.pptx(20, "short"),
        REFUND,
        {"slide": 20},
        refund=69_900,
    )
    yield Pair(
        "icons-500-of-1000",
        "short",
        listing("1000+ icons", price=99_900),
        "icons.svg",
        s.svg("half", symbols=500),
        REFUND,
        {"icon": 500},
        refund=99_900,
    )
    yield Pair(
        "rows-short",
        "short",
        listing("5,000 leads", "Verified rows.", price=149_900),
        "leads.csv",
        s.csv_rows(3_000, "few"),
        REFUND,
        {"row": 3_000},
        refund=149_900,
    )
    yield Pair(
        "empty-zip",
        "short",
        listing("25 templates", price=59_900),
        "templates.zip",
        s.zip_of({}),
        REFUND,
        {"template": 0},
        refund=59_900,
        why="Nothing was delivered.",
    )
    yield Pair(
        "only-junk",
        "short",
        listing("40 LUTs", price=89_900),
        "luts.zip",
        s.zip_of({"__MACOSX/._a.cube": b"\x00\x05\x16\x07", ".DS_Store": b"\x00\x00\x00\x01Bud1"}),
        REFUND,
        {"lut": 0},
        refund=89_900,
        why="Only system junk.",
    )
    yield Pair(
        "readme-only",
        "short",
        listing("30 Canva templates", price=69_900),
        "templates.zip",
        s.zip_of({"README.txt": b"Thanks! Templates coming soon.\n"}),
        REFUND,
        {"template": 0},
        refund=69_900,
    )
    yield Pair(
        "wrong-family-links",
        "short",
        listing("20 Notion templates", price=49_900),
        "bundle.pdf",
        s.pdf(links=links("youtube", 20, "vids")),
        REFUND,
        {"template": 1},
        refund=49_900,
        why="Video links are not templates. The PDF itself counts as one, which is kinder to the creator.",
    )


def _small() -> Iterator[Pair]:
    gaps: list[tuple[str, int, int, int, str, Callable[[], tuple[str, bytes]]]] = [
        ("pages-118-of-120", 120, 118, 39_900, "page", lambda: ("n.pdf", s.pdf(pages=118))),
        (
            "templates-48-of-50",
            50,
            48,
            149_900,
            "template",
            lambda: ("t.zip", s.zip_of({"l.pdf": s.pdf(links=links("canva", 48, "s48"))})),
        ),
        (
            "icons-970-of-1000",
            1000,
            970,
            99_900,
            "icon",
            lambda: ("i.svg", s.svg("s", symbols=970)),
        ),
        (
            "rows-9500-of-10000",
            10_000,
            9_500,
            149_900,
            "row",
            lambda: ("r.csv", s.csv_rows(9_500, "s")),
        ),
        (
            "luts-37-of-40",
            40,
            37,
            89_900,
            "lut",
            lambda: ("l.zip", s.zip_of({f"{i}.cube": s.cube(f"t{i}") for i in range(37)})),
        ),
    ]
    for pid, promised, delivered, price, unit, build in gaps:
        filename, content = build()
        noun = {
            "page": "pages",
            "template": "Canva templates",
            "icon": "icons",
            "row": "rows",
            "lut": "LUTs",
        }[unit]
        yield Pair(
            pid,
            "small_shortfall",
            listing(f"{promised:,} {noun}", price=price),
            filename,
            content,
            REFUND,
            {unit: delivered},
            refund=partial(price, promised, delivered),
            why="Under 10% short: the missing share is refunded.",
        )
    yield Pair(
        "runtime-small-gap",
        "small_shortfall",
        listing("Guitar Course", "4 hours of video.", price=199_900),
        "g.zip",
        s.zip_of({f"{i}.mp4": s.mp4(1350, label=str(i)) for i in range(10)}),
        REFUND,
        {"runtime": 13_500},
        refund=partial(199_900, math.floor(14_400 * 0.97), 13_500),
        why="3 h 45 min against 4 h; the 3% tolerance is applied first.",
    )


def _review() -> Iterator[Pair]:
    yield Pair(
        "no-countable-promise",
        "review",
        listing("Second Brain Notion System", "A premium, aesthetic system for your whole life."),
        "brain.pdf",
        s.pdf(links=links("notion", 1, "brain")),
        REVIEW,
        why="Nothing countable: a person decides.",
    )
    yield Pair(
        "vague-bundle",
        "review",
        listing("Ultimate Creator Bundle", "Everything you need to grow. Lifetime updates."),
        "bundle.zip",
        s.zip_of({"a.pdf": s.pdf(pages=3)}),
        REVIEW,
    )
    yield Pair(
        "over-auto-limit",
        "review",
        listing("Agency Template Library", "500 Canva templates.", price=1_499_900),
        "lib.zip",
        s.zip_of({"l.pdf": s.pdf(links=links("canva", 300, "agency"))}),
        REVIEW,
        {"template": 300},
        why="Above ₹10,000 a person confirms the refund.",
    )
    yield Pair(
        "unreadable-part",
        "review",
        listing("50 Canva templates"),
        "t.zip",
        s.zip_of(
            {"l.pdf": s.pdf(links=links("canva", 30, "part")), "more.pdf": b"%PDF-1.7\nbroken"}
        ),
        REVIEW,
        {"template": 30},
        why="Part of the file could not be read; it might hold the rest.",
    )
    inner = s.zip_of({"l.pdf": s.pdf(links=links("canva", 10, "deep"))})
    for _ in range(4):
        inner = s.zip_of({"nested.zip": inner})
    yield Pair(
        "too-deep",
        "review",
        listing("40 Canva templates"),
        "t.zip",
        inner,
        REVIEW,
        why="Nested deeper than the inspector opens: not measured, so not refunded.",
    )


GROUPS: tuple[Callable[[], Iterator[Pair]], ...] = (_honest, _short, _small, _review)


def pairs() -> list[Pair]:
    found = [pair for group in GROUPS for pair in group()]
    ids = [pair.id for pair in found]
    assert len(ids) == len(set(ids)), "pair ids must be unique"
    return found
