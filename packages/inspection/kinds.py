"""What a file is, from its bytes first and its name second.

A file only counts as the kind its name claims when its first bytes agree, for every kind that
has a signature. A text file renamed to `template-13.psd` is not a template.
"""

import re
from enum import StrEnum
from pathlib import PurePosixPath


class Kind(StrEnum):
    ZIP = "zip"
    RAR = "rar"
    SEVEN_ZIP = "7z"
    PDF = "pdf"
    PPTX = "pptx"
    DOCX = "docx"
    XLSX = "xlsx"
    KEYNOTE = "key"
    EPUB = "epub"
    PSD = "psd"
    AI = "ai"
    EPS = "eps"
    INDD = "indd"
    FIG = "fig"
    SKETCH = "sketch"
    XD = "xd"
    AFFINITY = "affinity"
    PROCREATE = "procreate"
    SVG = "svg"
    PNG = "png"
    JPEG = "jpeg"
    GIF = "gif"
    WEBP = "webp"
    TIFF = "tiff"
    HEIC = "heic"
    ICO = "ico"
    VIDEO = "video"
    AUDIO = "audio"
    FONT = "font"
    CUBE = "cube"
    LUT_3DL = "3dl"
    XMP = "xmp"
    LRTEMPLATE = "lrtemplate"
    DNG = "dng"
    FFX = "ffx"
    CSV = "csv"
    TEXT = "text"
    LINKS = "links"
    OTHER = "other"


# Extension to the kind it claims to be.
EXTENSIONS: dict[str, Kind] = {
    "zip": Kind.ZIP,
    "rar": Kind.RAR,
    "7z": Kind.SEVEN_ZIP,
    "pdf": Kind.PDF,
    "pptx": Kind.PPTX,
    "potx": Kind.PPTX,
    "docx": Kind.DOCX,
    "dotx": Kind.DOCX,
    "xlsx": Kind.XLSX,
    "xltx": Kind.XLSX,
    "key": Kind.KEYNOTE,
    "epub": Kind.EPUB,
    "psd": Kind.PSD,
    "psb": Kind.PSD,
    "ai": Kind.AI,
    "eps": Kind.EPS,
    "indd": Kind.INDD,
    "idml": Kind.INDD,
    "fig": Kind.FIG,
    "sketch": Kind.SKETCH,
    "xd": Kind.XD,
    "afdesign": Kind.AFFINITY,
    "afphoto": Kind.AFFINITY,
    "afpub": Kind.AFFINITY,
    "procreate": Kind.PROCREATE,
    "brushset": Kind.PROCREATE,
    "brush": Kind.PROCREATE,
    "svg": Kind.SVG,
    "png": Kind.PNG,
    "jpg": Kind.JPEG,
    "jpeg": Kind.JPEG,
    "gif": Kind.GIF,
    "webp": Kind.WEBP,
    "tif": Kind.TIFF,
    "tiff": Kind.TIFF,
    "heic": Kind.HEIC,
    "ico": Kind.ICO,
    "mp4": Kind.VIDEO,
    "m4v": Kind.VIDEO,
    "mov": Kind.VIDEO,
    "mp3": Kind.AUDIO,
    "wav": Kind.AUDIO,
    "aif": Kind.AUDIO,
    "aiff": Kind.AUDIO,
    "flac": Kind.AUDIO,
    "ogg": Kind.AUDIO,
    "m4a": Kind.AUDIO,
    "ttf": Kind.FONT,
    "otf": Kind.FONT,
    "woff": Kind.FONT,
    "woff2": Kind.FONT,
    "cube": Kind.CUBE,
    "3dl": Kind.LUT_3DL,
    "xmp": Kind.XMP,
    "lrtemplate": Kind.LRTEMPLATE,
    "dng": Kind.DNG,
    "ffx": Kind.FFX,
    "csv": Kind.CSV,
    "tsv": Kind.CSV,
    "txt": Kind.TEXT,
    "md": Kind.TEXT,
    "rtf": Kind.TEXT,
    "html": Kind.TEXT,
    "htm": Kind.TEXT,
    "url": Kind.LINKS,
    "webloc": Kind.LINKS,
}

_ZIP_FAMILY = frozenset(
    {
        Kind.ZIP,
        Kind.PPTX,
        Kind.DOCX,
        Kind.XLSX,
        Kind.KEYNOTE,
        Kind.EPUB,
        Kind.SKETCH,
        Kind.XD,
        Kind.PROCREATE,
    }
)
_TEXT_FAMILY = frozenset(
    {Kind.SVG, Kind.CUBE, Kind.LUT_3DL, Kind.XMP, Kind.LRTEMPLATE, Kind.CSV, Kind.TEXT, Kind.LINKS}
)
_IMAGES_ON_PDF = frozenset({Kind.AI})

_JUNK_NAMES = frozenset({".ds_store", "thumbs.db", "desktop.ini", ".gitkeep", "icon\r"})
_DOCUMENTATION = re.compile(
    r"^(read[ _-]?me|licen[cs]e|terms|instructions?|how[ _-]?to([ _-]?use)?|credits?|"
    r"thank[ _-]?you|about|start[ _-]?here)\b",
    re.IGNORECASE,
)


def extension(path: str) -> str:
    suffix = PurePosixPath(path).suffix.lower()
    return suffix[1:] if suffix else ""


def is_junk(path: str) -> bool:
    parts = PurePosixPath(path).parts
    name = parts[-1] if parts else path
    return (
        any(part in ("__MACOSX", ".git") for part in parts)
        or name.startswith("._")
        or name.lower() in _JUNK_NAMES
    )


def is_documentation(path: str) -> bool:
    return bool(_DOCUMENTATION.match(PurePosixPath(path).stem))


def sniff(head: bytes) -> Kind | None:
    """The kind the bytes prove, or None when the bytes carry no known signature."""
    if head.startswith((b"PK\x03\x04", b"PK\x05\x06")):
        return Kind.ZIP
    if head.startswith(b"Rar!\x1a\x07"):
        return Kind.RAR
    if head.startswith(b"7z\xbc\xaf\x27\x1c"):
        return Kind.SEVEN_ZIP
    if head.startswith(b"%PDF"):
        return Kind.PDF
    if head.startswith(b"8BPS"):
        return Kind.PSD
    if head.startswith((b"%!PS-Adobe", b"\xc5\xd0\xd3\xc6")):
        return Kind.EPS
    if head.startswith(b"\x06\x06\xed\xf5\xd8\x1d\x46\xe5\xbd\x31\xef\xe7\xfe\x74\xb7\x1d"):
        return Kind.INDD
    if head.startswith(b"fig-kiwi"):
        return Kind.FIG
    if head.startswith(b"\x00\xffKA"):
        return Kind.AFFINITY
    if head.startswith(b"\x89PNG\r\n\x1a\n"):
        return Kind.PNG
    if head.startswith(b"\xff\xd8\xff"):
        return Kind.JPEG
    if head.startswith((b"GIF87a", b"GIF89a")):
        return Kind.GIF
    if head[:4] == b"RIFF" and head[8:12] == b"WEBP":
        return Kind.WEBP
    if head[:4] == b"RIFF" and head[8:12] == b"WAVE":
        return Kind.AUDIO
    if head[:4] == b"RIFX":
        return Kind.FFX
    if head.startswith((b"II*\x00", b"MM\x00*")):
        return Kind.TIFF
    if head[:4] == b"\x00\x00\x01\x00":
        return Kind.ICO
    if head[4:8] == b"ftyp":
        brand = head[8:12]
        if brand in (b"heic", b"heix", b"mif1", b"msf1"):
            return Kind.HEIC
        if brand in (b"M4A ", b"M4B "):
            return Kind.AUDIO
        return Kind.VIDEO
    if head.startswith((b"ID3", b"fLaC", b"OggS", b"FORM")) or head[:2] in (
        b"\xff\xfb",
        b"\xff\xf3",
        b"\xff\xf2",
    ):
        return Kind.AUDIO
    if head.startswith((b"\x00\x01\x00\x00", b"OTTO", b"true", b"wOFF", b"wOF2")):
        return Kind.FONT
    return None


def classify(path: str, head: bytes) -> tuple[Kind, bool]:
    """The kind of a file and whether its bytes back up its name.

    Returns (kind, trusted). When the name and the bytes disagree, the file is reported as the
    kind its bytes prove (or OTHER), and trusted is False, so it is not counted.
    """
    claimed = EXTENSIONS.get(extension(path), Kind.OTHER)
    proven = sniff(head)
    if claimed is Kind.OTHER:
        return (proven or Kind.OTHER), proven is not None
    if proven is None:
        # Kinds without a signature are text, or formats we accept by name.
        if claimed in _TEXT_FAMILY:
            return claimed, _looks_like_text(head)
        return claimed, claimed in (Kind.KEYNOTE, Kind.PROCREATE, Kind.LRTEMPLATE)
    if proven is claimed:
        return claimed, True
    if proven is Kind.ZIP and claimed in _ZIP_FAMILY:
        return claimed, True
    if proven is Kind.PDF and claimed in _IMAGES_ON_PDF:
        return claimed, True
    if proven is Kind.EPS and claimed is Kind.AI:
        return claimed, True
    if proven is Kind.TIFF and claimed is Kind.DNG:
        return claimed, True
    if proven is Kind.VIDEO and claimed is Kind.AUDIO:
        # An MP4 container holding only sound, saved as .m4a.
        return claimed, True
    if claimed in _TEXT_FAMILY and _looks_like_text(head):
        # Text that happens to start with a signature, such as "true,false" in a CSV.
        return claimed, True
    return proven, False


def _looks_like_text(head: bytes) -> bool:
    if not head:
        return False
    sample = head[:4096]
    if b"\x00" in sample:
        return False
    try:
        sample.decode("utf-8")
    except UnicodeDecodeError as exc:
        # A multibyte character cut at the end of the sample is still text.
        return exc.start >= len(sample) - 3
    return True
