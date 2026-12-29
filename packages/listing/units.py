"""What a listing can promise in a way that can be counted.

The noun table is closed on purpose. A noun that is not here is never read by the rules, so a
claim like "50 vibes" is shown to the buyer as not checkable instead of being guessed at.
"""

import re
from enum import StrEnum


class Unit(StrEnum):
    TEMPLATE = "template"
    PRESET = "preset"
    LUT = "lut"
    FONT = "font"
    ICON = "icon"
    IMAGE = "image"
    MOCKUP = "mockup"
    PAGE = "page"
    SLIDE = "slide"
    TRACK = "track"
    VIDEO = "video"
    ROW = "row"
    FILE = "file"
    # Total playing time of the audio and video, counted in seconds.
    RUNTIME = "runtime"


# Singular and plural forms are both listed, so no stemming guesses are needed.
NOUNS: dict[str, Unit] = {
    **dict.fromkeys(
        ["template", "templates", "design", "designs", "layout", "layouts"], Unit.TEMPLATE
    ),
    **dict.fromkeys(["preset", "presets", "filter", "filters"], Unit.PRESET),
    **dict.fromkeys(
        ["lut", "luts", "colour grade", "color grade", "colour grades", "color grades"], Unit.LUT
    ),
    **dict.fromkeys(["font", "fonts", "typeface", "typefaces"], Unit.FONT),
    **dict.fromkeys(["icon", "icons"], Unit.ICON),
    **dict.fromkeys(
        [
            "photo",
            "photos",
            "image",
            "images",
            "picture",
            "pictures",
            "wallpaper",
            "wallpapers",
            "illustration",
            "illustrations",
            "graphic",
            "graphics",
            "texture",
            "textures",
            "background",
            "backgrounds",
            "sticker",
            "stickers",
        ],
        Unit.IMAGE,
    ),
    **dict.fromkeys(["mockup", "mockups", "mock-up", "mock-ups"], Unit.MOCKUP),
    **dict.fromkeys(["page", "pages"], Unit.PAGE),
    **dict.fromkeys(["slide", "slides"], Unit.SLIDE),
    **dict.fromkeys(
        [
            "beat",
            "beats",
            "track",
            "tracks",
            "song",
            "songs",
            "sample",
            "samples",
            "loop",
            "loops",
            "sound effect",
            "sound effects",
            "sfx",
            "stem",
            "stems",
        ],
        Unit.TRACK,
    ),
    **dict.fromkeys(
        [
            "video",
            "videos",
            "lesson",
            "lessons",
            "lecture",
            "lectures",
            "clip",
            "clips",
            "episode",
            "episodes",
            "tutorial",
            "tutorials",
        ],
        Unit.VIDEO,
    ),
    **dict.fromkeys(
        ["row", "rows", "lead", "leads", "contact", "contacts", "record", "records"], Unit.ROW
    ),
    **dict.fromkeys(["file", "files"], Unit.FILE),
}

# Runtime nouns and how many seconds one of each is.
RUNTIME_NOUNS: dict[str, int] = {
    **dict.fromkeys(["hour", "hours", "hr", "hrs", "h"], 3600),
    **dict.fromkeys(["minute", "minutes", "min", "mins", "m"], 60),
}

# Words that may sit between the number and the noun: "50 premium editable Canva templates".
# Anything else breaks the phrase, so "50 people love these templates" is not a claim.
FILLERS = frozenset(
    re.split(
        r"\s+",
        """
    premium editable customizable customisable ready-to-use ready made ready-made unique
    exclusive professional pro high-quality high quality hq hd 4k 1080p aesthetic minimal
    minimalist modern cinematic royalty-free royalty free original fully bonus extra handmade
    hand-drawn hand drawn printable digital instagram insta canva notion figma photoshop
    lightroom procreate powerpoint google keynote excel word pdf psd vector svg png mobile
    desktop story stories post posts reel reels feed carousel youtube tiktok linkedin pinterest
    wedding business resume cv social media brand branding marketing planner lr acr adobe
    davinci resolve premiere final cut fcp video audio color colour film moody vintage retro
    trap lofi lo-fi drill hip-hop hiphop edm ambient step-by-step in-depth different new latest
    and the of in for with
    """.strip(),
    )
)

# How each unit reads in a sentence.
LABELS: dict[Unit, tuple[str, str]] = {
    Unit.TEMPLATE: ("template", "templates"),
    Unit.PRESET: ("preset", "presets"),
    Unit.LUT: ("LUT", "LUTs"),
    Unit.FONT: ("font", "fonts"),
    Unit.ICON: ("icon", "icons"),
    Unit.IMAGE: ("image", "images"),
    Unit.MOCKUP: ("mockup", "mockups"),
    Unit.PAGE: ("page", "pages"),
    Unit.SLIDE: ("slide", "slides"),
    Unit.TRACK: ("track", "tracks"),
    Unit.VIDEO: ("video", "videos"),
    Unit.ROW: ("row", "rows"),
    Unit.FILE: ("file", "files"),
    Unit.RUNTIME: ("second of runtime", "seconds of runtime"),
}


def describe(unit: Unit, amount: int) -> str:
    """'50 templates', '1 font', '2 h 30 min of runtime'."""
    if unit is Unit.RUNTIME:
        return f"{format_runtime(amount)} of runtime"
    singular, plural = LABELS[unit]
    return f"{amount:,} {singular if amount == 1 else plural}"


def format_runtime(seconds: int) -> str:
    hours, rest = divmod(max(seconds, 0), 3600)
    minutes, secs = divmod(rest, 60)
    if hours and minutes:
        return f"{hours} h {minutes} min"
    if hours:
        return f"{hours} h"
    if minutes:
        return f"{minutes} min" if not secs else f"{minutes} min {secs} s"
    return f"{secs} s"
