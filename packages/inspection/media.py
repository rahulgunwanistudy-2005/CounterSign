"""Playing time and picture size from audio and video headers. No decoding, no subprocess."""

import struct
from dataclasses import dataclass
from io import BytesIO

from tinytag import TinyTag

# Boxes worth descending into on the way to the movie and track headers.
_CONTAINERS = frozenset({b"moov", b"trak", b"mdia", b"minf", b"edts"})
_MAX_BOXES = 10_000


@dataclass(frozen=True, slots=True)
class Media:
    seconds: float | None
    width: int = 0
    height: int = 0
    has_video: bool = False


def probe_mp4(content: bytes) -> Media:
    """Read the movie header (mvhd) for duration, and the track headers for size and type."""
    seconds: float | None = None
    width = height = 0
    has_video = False
    stack = [(0, len(content))]
    seen = 0
    while stack:
        offset, end = stack.pop()
        while offset + 8 <= end:
            seen += 1
            if seen > _MAX_BOXES:
                return Media(seconds, width, height, has_video)
            size, kind = struct.unpack_from(">I4s", content, offset)
            header = 8
            if size == 1:
                if offset + 16 > end:
                    break
                size = struct.unpack_from(">Q", content, offset + 8)[0]
                header = 16
            elif size == 0:
                size = end - offset
            if size < header or offset + size > end:
                break
            body = offset + header
            if kind in _CONTAINERS:
                stack.append((body, offset + size))
            elif kind == b"mvhd":
                seconds = _mvhd_seconds(content, body, offset + size)
            elif kind == b"tkhd":
                w, h = _tkhd_size(content, body, offset + size)
                width, height = max(width, w), max(height, h)
            elif kind == b"hdlr" and content[body + 8 : body + 12] == b"vide":
                has_video = True
            offset += size
    return Media(seconds, width, height, has_video)


def _mvhd_seconds(content: bytes, body: int, end: int) -> float | None:
    if body + 4 > end:
        return None
    version = content[body]
    if version == 1 and body + 32 <= end:
        timescale, duration = struct.unpack_from(">IQ", content, body + 20)
    elif version == 0 and body + 20 <= end:
        timescale, duration = struct.unpack_from(">II", content, body + 12)
    else:
        return None
    if timescale == 0 or duration in (0xFFFFFFFF, 0xFFFFFFFFFFFFFFFF):
        return None
    return float(duration) / float(timescale)


def _tkhd_size(content: bytes, body: int, end: int) -> tuple[int, int]:
    # Width and height are the last 8 bytes, as 16.16 fixed point.
    if end - 8 < body:
        return 0, 0
    width, height = struct.unpack_from(">II", content, end - 8)
    return width >> 16, height >> 16


def probe_audio(name: str, content: bytes) -> Media:
    try:
        tag = TinyTag.get(file_obj=BytesIO(content), filename=name, tags=False, duration=True)
    except Exception:
        return Media(None)
    duration: float | None = tag.duration
    return Media(float(duration) if duration and duration > 0 else None)


def probe(name: str, content: bytes, is_video_container: bool) -> Media:
    if is_video_container:
        media = probe_mp4(content)
        if media.seconds is not None:
            return media
    return probe_audio(name, content)
