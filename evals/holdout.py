"""Held-out pairs, written after the listing reader and inspector were frozen at commit 33409ce.

The development set in dataset.py was used while building the listing reader and inspector, so
its score is optimistic. These pairs use different wording and file layouts. Nothing in the reader
or inspector has changed since their first run at 61feb38, and results are reported as they come
out, misses included.
"""

from collections.abc import Iterator

from evals.dataset import FINAL, REFUND, REVIEW, Pair, links, listing, partial
from infra import specimens as s


def _pairs() -> Iterator[Pair]:
    price = 129_900

    # Kept promises ---------------------------------------------------------------------------
    yield Pair(
        "h-plus-canva",
        "honest",
        listing("Includes 75+ Canva templates"),
        "t.zip",
        s.zip_of({"Start.pdf": s.pdf(links=links("canva", 80, "ho75"))}),
        FINAL,
        {"template": 80},
    )
    yield Pair(
        "h-word-number-presets",
        "honest",
        listing("Twenty-four presets for Lightroom Mobile"),
        "p.zip",
        s.zip_of({f"{i}.xmp": s.xmp(f"ho{i}") for i in range(24)}),
        FINAL,
        {"preset": 24},
    )
    yield Pair(
        "h-carousel-deck",
        "honest",
        listing("36 Instagram carousel templates (PowerPoint)"),
        "c.pptx",
        s.pptx(36, "carousel"),
        FINAL,
        {"template": 36},
    )
    yield Pair(
        "h-cookbook",
        "honest",
        listing("A 200-page cookbook"),
        "book.pdf",
        s.pdf(pages=200),
        FINAL,
        {"page": 200},
    )
    yield Pair(
        "h-runtime-decimal",
        "honest",
        listing("Editing Basics", "Over 1.5 hours of tutorials."),
        "e.zip",
        s.zip_of({f"{i}.mp4": s.mp4(560, label=f"rd{i}") for i in range(10)}),
        FINAL,
        {"runtime": 5600},
    )
    yield Pair(
        "h-images",
        "honest",
        listing("60 high-resolution images"),
        "img.zip",
        s.zip_of({f"{i}.jpg": s.jpeg(f"img{i}") for i in range(60)}),
        FINAL,
        {"image": 60},
    )
    yield Pair(
        "h-fonts-two-formats",
        "honest",
        listing("8 fonts in OTF and TTF"),
        "f.zip",
        s.zip_of(
            {
                **{f"{i}.otf": s.font(f"o{i}") for i in range(8)},
                **{f"{i}.ttf": s.font(f"t{i}") for i in range(8)},
            }
        ),
        FINAL,
        {"font": 16},
    )
    yield Pair(
        "h-two-template-claims",
        "honest",
        listing("Brand kit", "10 logo templates and 5 social templates."),
        "k.pdf",
        s.pdf(links=links("canva", 15, "kit2")),
        FINAL,
        {"template": 15},
    )
    yield Pair(
        "h-mockups-previews",
        "honest",
        listing("12 mockups"),
        "m.zip",
        s.zip_of(
            {
                **{f"{i}.psd": s.psd(f"hm{i}") for i in range(12)},
                **{f"prev/{i}.jpg": s.jpeg(f"hp{i}") for i in range(12)},
            }
        ),
        FINAL,
        {"mockup": 12},
    )
    yield Pair(
        "h-icons-over",
        "honest",
        listing("500 SVG icons"),
        "i.svg",
        s.svg("ho", symbols=520),
        FINAL,
        {"icon": 520},
    )
    yield Pair(
        "h-nested-luts",
        "honest",
        listing("45 LUTs (.cube)"),
        "l.zip",
        s.zip_of(
            {
                "inner.zip": s.zip_of(
                    {
                        **{f"A/{i}.cube": s.cube(f"na{i}") for i in range(25)},
                        **{f"B/{i}.cube": s.cube(f"nb{i}") for i in range(20)},
                    }
                )
            }
        ),
        FINAL,
        {"lut": 45},
    )
    yield Pair(
        "h-bonus-presets",
        "honest",
        listing("20 presets", "Bonus: 5 extra presets."),
        "p.zip",
        s.zip_of({f"{i}.xmp": s.xmp(f"bp{i}") for i in range(25)}),
        FINAL,
        {"preset": 25},
    )

    # Broken promises -------------------------------------------------------------------------
    yield Pair(
        "h-plus-short",
        "short",
        listing("75+ Canva templates", price=price),
        "t.zip",
        s.zip_of({"a.pdf": s.pdf(links=links("canva", 60, "hs60"))}),
        REFUND,
        {"template": 60},
        refund=price,
    )
    presets = {f"{i}.xmp": s.xmp(f"hc{i}") for i in range(12)}
    presets.update({f"copy {i}.xmp": s.xmp(f"hc{i}") for i in range(12)})
    yield Pair(
        "h-presets-copies",
        "short",
        listing("24 presets", price=price),
        "p.zip",
        s.zip_of(presets),
        REFUND,
        {"preset": 12},
        refund=price,
    )
    yield Pair(
        "h-cookbook-short",
        "short",
        listing("A 200-page cookbook", price=price),
        "b.pdf",
        s.pdf(pages=150),
        REFUND,
        {"page": 150},
        refund=price,
    )
    yield Pair(
        "h-runtime-short",
        "short",
        listing("Course", "Over 1.5 hours of tutorials.", price=price),
        "c.zip",
        s.zip_of({f"{i}.mp4": s.mp4(360, label=f"rs{i}") for i in range(10)}),
        REFUND,
        {"runtime": 3600},
        refund=price,
    )
    images = {f"{i}.jpg": s.jpeg(f"hi{i}") for i in range(40)}
    images.update({f"{i + 40}.jpg": b"not an image at all\n" for i in range(20)})
    yield Pair(
        "h-images-renamed",
        "short",
        listing("60 images", price=price),
        "i.zip",
        s.zip_of(images),
        REFUND,
        {"image": 40},
        refund=price,
    )
    yield Pair(
        "h-carousel-short",
        "short",
        listing("36 carousel templates", price=price),
        "c.pptx",
        s.pptx(20, "hcs"),
        REFUND,
        {"template": 20},
        refund=price,
    )
    yield Pair(
        "h-mockups-short",
        "short",
        listing("12 mockups", price=price),
        "m.zip",
        s.zip_of(
            {
                **{f"{i}.psd": s.psd(f"hms{i}") for i in range(6)},
                **{f"{i}.jpg": s.jpeg(f"hmp{i}") for i in range(6)},
            }
        ),
        REFUND,
        {"mockup": 6},
        refund=price,
    )
    yield Pair(
        "h-nested-short",
        "short",
        listing("30 templates", price=price),
        "t.zip",
        s.zip_of({"more.zip": s.zip_of({"l.pdf": s.pdf(links=links("canva", 10, "hn"))})}),
        REFUND,
        {"template": 10},
        refund=price,
    )
    yield Pair(
        "h-beats-as-video-links",
        "short",
        listing("20 beats", price=price),
        "b.pdf",
        s.pdf(links=links("youtube", 20, "hb")),
        REFUND,
        {"track": 0},
        refund=price,
    )
    yield Pair(
        "h-drive-folder-only",
        "short",
        listing("100 Canva templates", price=price),
        "t.pdf",
        s.pdf(links=["https://drive.google.com/drive/folders/1AbCdEfGhIjKlMnOp"]),
        REFUND,
        {"template": 1},
        refund=price,
    )

    # Small gaps --------------------------------------------------------------------------------
    yield Pair(
        "h-cookbook-small",
        "small_shortfall",
        listing("A 200-page cookbook", price=price),
        "b.pdf",
        s.pdf(pages=190),
        REFUND,
        {"page": 190},
        refund=partial(price, 200, 190),
    )
    yield Pair(
        "h-templates-small",
        "small_shortfall",
        listing("75 templates", price=price),
        "t.pdf",
        s.pdf(links=links("canva", 70, "h70")),
        REFUND,
        {"template": 70},
        refund=partial(price, 75, 70),
    )
    yield Pair(
        "h-icons-small",
        "small_shortfall",
        listing("500 icons", price=price),
        "i.svg",
        s.svg("hs", symbols=480),
        REFUND,
        {"icon": 480},
        refund=partial(price, 500, 480),
    )

    # For a person ----------------------------------------------------------------------------
    yield Pair(
        "h-brushes",
        "review",
        listing("Pack of 15 Procreate brushes"),
        "b.zip",
        s.zip_of({f"{i}.brush": b"brush" + bytes([i]) for i in range(15)}),
        REVIEW,
    )
    yield Pair(
        "h-dashboards",
        "review",
        listing("3 Notion dashboards"),
        "d.pdf",
        s.pdf(links=links("notion", 3, "dash")),
        REVIEW,
    )
    yield Pair(
        "h-lifetime",
        "review",
        listing("Lifetime access to premium content"),
        "a.pdf",
        s.pdf(pages=2),
        REVIEW,
    )
    yield Pair(
        "h-broken-docx",
        "review",
        listing("20 templates"),
        "t.zip",
        s.zip_of({"a.pdf": s.pdf(links=links("canva", 10, "hbd")), "b.docx": b"PK\x03\x04broken"}),
        REVIEW,
        {"template": 10},
    )
    yield Pair(
        "h-over-limit",
        "review",
        listing("Agency kit: 200 templates", price=1_500_000),
        "t.pdf",
        s.pdf(links=links("canva", 50, "hol")),
        REVIEW,
        {"template": 50},
    )


def pairs() -> list[Pair]:
    return list(_pairs())
