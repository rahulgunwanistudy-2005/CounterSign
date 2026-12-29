"""The demo stores. Invented creators, real files, and listings written the way creators write.

Some packs keep every promise and some do not, so the demo shows both verdicts:

  pixelpatch   50 Canva templates promised, 12 delivered        refund
               30 story templates promised, 30 delivered        stays final
  frameforge   40 LUTs promised, 40 delivered (plus Mac junk)    stays final
               25 presets promised, 18 plus 7 copies delivered  refund (copies count once)
  meeralearns  12 lessons and 3 hours promised, both delivered  stays final
               a "premium aesthetic" Notion system              goes to the creator
               a 120-page notes PDF with 118 pages              small partial refund
  raghavbeats  20 lo-fi beats promised, 20 delivered            stays final
"""

from dataclasses import dataclass

from infra import specimens as s
from packages.application.catalog import ALL_SALES_FINAL, NewProduct
from packages.listing.snapshot import Listing


@dataclass(frozen=True, slots=True)
class DemoCreator:
    handle: str
    name: str
    bio: str
    city: str
    route: bool
    products: tuple[NewProduct, ...]


def _listing(
    title: str, description: str, highlights: list[str], price: int, category: str
) -> Listing:
    return Listing(title, description, tuple(highlights), price, "INR", category, ALL_SALES_FINAL)


def _canva(count: int, seed: str) -> list[str]:
    return [s.template_link("canva", i, seed) for i in range(count)]


def pixelpatch() -> DemoCreator:
    short_pack = s.zip_of(
        {
            "Coach Templates/Access your Canva templates.pdf": s.pdf(
                title="Your Canva templates", links=_canva(12, "coach")
            ),
            "Coach Templates/Read me first.txt": (
                b"Thank you for your purchase! Open the PDF to get your templates.\n"
            ),
            "Coach Templates/preview.jpg": s.jpeg("coach-preview", 4096),
            "__MACOSX/Coach Templates/._preview.jpg": b"\x00\x05\x16\x07",
        }
    )
    honest = s.zip_of(
        {
            "Brand Story Kit/Template links.pdf": s.pdf(
                title="Brand story kit", links=_canva(30, "story")
            ),
            "Brand Story Kit/fonts-used.txt": (
                b"Fonts: Poppins and DM Serif (free in Canva, not included).\n"
            ),
        }
    )
    return DemoCreator(
        "pixelpatch",
        "Pixel Patch Studio",
        "Canva templates for coaches, cafes and small brands. Made in Pune.",
        "Pune",
        True,
        (
            NewProduct(
                "coach-canva-templates",
                _listing(
                    "50 Canva Instagram Templates for Coaches",
                    "Grow your coaching page with 50 editable Canva templates: 25 feed posts and "
                    "25 stories in one calm, premium style. Change the colours and fonts in one "
                    "click. Works with a free Canva account.",
                    ["50 Canva templates", "Feed posts and stories", "Free Canva account works"],
                    149_900,
                    "Instagram templates",
                ),
                "coach-canva-templates.zip",
                short_pack,
                cover="amber",
            ),
            NewProduct(
                "brand-story-kit",
                _listing(
                    "Brand Story Kit: 30 Canva Story Templates",
                    "30 Canva story templates for launches, menus and offers. Each template uses "
                    "2 free fonts. Fully editable.",
                    ["30 story templates", "Editable in Canva", "Made for 9:16 stories"],
                    69_900,
                    "Instagram templates",
                ),
                "brand-story-kit.zip",
                honest,
                cover="teal",
            ),
        ),
    )


def frameforge() -> DemoCreator:
    luts = {f"Monsoon Film LUTs/MF-{i + 1:02d}.cube": s.cube(f"monsoon-{i}") for i in range(40)}
    luts["__MACOSX/Monsoon Film LUTs/._MF-01.cube"] = b"\x00\x05\x16\x07"
    luts["Monsoon Film LUTs/.DS_Store"] = b"\x00\x00\x00\x01Bud1"
    luts["Monsoon Film LUTs/How to use.pdf"] = s.pdf(pages=2, title="How to use your LUTs")
    presets = {f"Mobile Presets/Preset {i + 1:02d}.xmp": s.xmp(f"mobile-{i}") for i in range(18)}
    for i in range(7):
        presets[f"Mobile Presets/Preset {i + 19:02d}.xmp"] = s.xmp(f"mobile-{i}")
    return DemoCreator(
        "frameforge",
        "Frame Forge",
        "Colour grades and presets for wedding and travel filmmakers in Mumbai.",
        "Mumbai",
        True,
        (
            NewProduct(
                "monsoon-film-luts",
                _listing(
                    "Monsoon Film LUT Pack",
                    "40 cinematic LUTs graded on real monsoon footage. Works in Premiere, Final "
                    "Cut and DaVinci Resolve.",
                    ["40 .cube LUTs", "Premiere, Final Cut, Resolve", "Install guide included"],
                    89_900,
                    "LUTs",
                ),
                "monsoon-film-luts.zip",
                s.zip_of(luts),
                cover="slate",
            ),
            NewProduct(
                "mobile-lightroom-presets",
                _listing(
                    "25 Mobile Lightroom Presets",
                    "25 Lightroom presets for warm, film-like phone photos. Free Lightroom app "
                    "works.",
                    ["25 presets", "Lightroom mobile and desktop", "One-tap install"],
                    49_900,
                    "Presets",
                ),
                "mobile-lightroom-presets.zip",
                s.zip_of(presets),
                cover="rose",
            ),
        ),
    )


def meeralearns() -> DemoCreator:
    lessons = {
        f"Excel for Freelancers/Lesson {i + 1:02d}.mp4": s.mp4(950 + i * 7, label=str(i))
        for i in range(12)
    }
    return DemoCreator(
        "meeralearns",
        "Meera Learns",
        "Short, practical courses for freelancers in Bengaluru and everywhere else.",
        "Bengaluru",
        False,
        (
            NewProduct(
                "excel-for-freelancers",
                _listing(
                    "Excel for Freelancers: Video Course",
                    "12 video lessons and over 3 hours of video on invoices, GST sheets and "
                    "client trackers. Watch at your own pace.",
                    ["12 video lessons", "Over 3 hours of video", "Practice sheets"],
                    249_900,
                    "Courses",
                ),
                "excel-for-freelancers.zip",
                s.zip_of(lessons),
                cover="indigo",
            ),
            NewProduct(
                "second-brain-notion",
                _listing(
                    "Second Brain: Notion System",
                    "A premium, aesthetic Notion system to run your whole life. Calm, simple and "
                    "beautiful.",
                    ["Premium aesthetic", "Duplicate in one click"],
                    99_900,
                    "Notion templates",
                ),
                "second-brain.pdf",
                s.pdf(
                    title="Your Notion system",
                    links=[s.template_link("notion", 1, "brain")],
                ),
                cover="olive",
            ),
            NewProduct(
                "upsc-economy-notes",
                _listing(
                    "UPSC Economy Notes (120 pages)",
                    "Handwritten-style economy notes for UPSC prelims: 120 pages, with charts "
                    "and past questions.",
                    ["120 pages", "Charts and past questions", "Printable PDF"],
                    39_900,
                    "Ebooks",
                ),
                "upsc-economy-notes.pdf",
                s.pdf(pages=118, title="UPSC Economy Notes"),
                cover="paper",
            ),
        ),
    )


def raghavbeats() -> DemoCreator:
    beats = {f"Lofi Nights/Beat {i + 1:02d}.wav": s.wav(30 + i, label=str(i)) for i in range(20)}
    return DemoCreator(
        "raghavbeats",
        "Raghav Beats",
        "Lo-fi and chill beats for creators. Royalty-free for your videos.",
        "Delhi",
        True,
        (
            NewProduct(
                "lofi-nights",
                _listing(
                    "Lofi Nights: 20 Royalty-Free Beats",
                    "20 lo-fi beats for vlogs and reels. Royalty-free for YouTube and Instagram.",
                    ["20 beats", "WAV files", "Royalty-free"],
                    119_900,
                    "Beats",
                ),
                "lofi-nights.zip",
                s.zip_of(beats),
                cover="night",
            ),
        ),
    )


def creators() -> list[DemoCreator]:
    return [pixelpatch(), frameforge(), meeralearns(), raghavbeats()]
