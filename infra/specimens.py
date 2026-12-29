"""Real files for the demo shop, the tests and the evaluation set.

Each builder returns bytes in the true format, so the inspector reads them exactly as it reads
a creator's upload. Output is deterministic: the same arguments give the same bytes.
"""

import hashlib
import io
import struct
import wave
import zipfile
from collections.abc import Iterable, Mapping

from reportlab.lib.pagesizes import A4
from reportlab.pdfgen import canvas

_FIXED_TIME = (2026, 12, 1, 10, 0, 0)


def _noise(label: str, size: int) -> bytes:
    """Stable filler bytes, different for each label."""
    out = bytearray()
    counter = 0
    while len(out) < size:
        out += hashlib.sha256(f"{label}:{counter}".encode()).digest()
        counter += 1
    return bytes(out[:size])


def template_link(family: str, index: int, seed: str = "") -> str:
    tag = hashlib.sha256(f"{seed}{family}{index}".encode()).hexdigest()[:10].upper()
    if family == "canva":
        return f"https://www.canva.com/design/DAG{tag}/{tag.lower()}/view?utm_content=DAG{tag}&mode=preview"
    if family == "notion":
        return f"https://creator.notion.site/Template-{index}-{tag.lower()}0000000000000000000000"
    if family == "figma":
        return f"https://www.figma.com/community/file/{int(tag, 16)}/template-{index}"
    if family == "youtube":
        return f"https://www.youtube.com/watch?v={tag[:11]}"
    raise ValueError(family)


def pdf(
    *,
    pages: int = 1,
    links: Iterable[str] = (),
    title: str = "Document",
    text_links: bool = False,
) -> bytes:
    """A PDF with a cover page, one page per link (clickable, or printed as text), then filler."""
    buffer = io.BytesIO()
    doc = canvas.Canvas(buffer, pagesize=A4, invariant=1)
    doc.setTitle(title)
    doc.setFont("Helvetica-Bold", 20)
    doc.drawString(72, 760, title)
    doc.showPage()
    used = 1
    for index, url in enumerate(links, 1):
        doc.setFont("Helvetica", 14)
        doc.drawString(72, 740, f"Template {index}")
        if text_links:
            doc.setFont("Helvetica", 7)
            doc.drawString(72, 700, url)
        else:
            doc.drawString(72, 700, "Open this template")
            doc.linkURL(url, (72, 690, 400, 715), relative=0)
        doc.showPage()
        used += 1
    while used < pages:
        doc.setFont("Helvetica", 11)
        doc.drawString(72, 760, f"Page {used + 1}")
        doc.showPage()
        used += 1
    doc.save()
    return buffer.getvalue()


def psd(label: str, size: int = 2048) -> bytes:
    return b"8BPS\x00\x01" + _noise(label, size)


def png(label: str, size: int = 512) -> bytes:
    return b"\x89PNG\r\n\x1a\n" + _noise(label, size)


def jpeg(label: str, size: int = 512) -> bytes:
    return b"\xff\xd8\xff\xe0" + _noise(label, size)


def svg(label: str, symbols: int = 0) -> bytes:
    body = "".join(f'<symbol id="i{n}"><path d="M0 0h{n}"/></symbol>' for n in range(symbols))
    return f'<svg xmlns="http://www.w3.org/2000/svg"><!-- {label} -->{body}</svg>'.encode()


def font(label: str) -> bytes:
    return b"OTTO" + _noise(label, 1024)


def cube(label: str) -> bytes:
    rows = "\n".join(f"{i / 3:.4f} {i / 3:.4f} {i / 3:.4f}" for i in range(8))
    return f'TITLE "{label}"\nLUT_3D_SIZE 2\n{rows}\n'.encode()


def xmp(label: str) -> bytes:
    return (
        '<x:xmpmeta xmlns:x="adobe:ns:meta/"><rdf:RDF><rdf:Description '
        f'crs:PresetName="{label}" crs:Exposure2012="+0.35"/></rdf:RDF></x:xmpmeta>'
    ).encode()


def mp4(seconds: float, width: int = 1920, height: int = 1080, label: str = "") -> bytes:
    def box(kind: bytes, body: bytes) -> bytes:
        return struct.pack(">I4s", 8 + len(body), kind) + body

    mvhd = box(
        b"mvhd", bytes(4) + struct.pack(">IIII", 0, 0, 1000, round(seconds * 1000)) + bytes(80)
    )
    tkhd = box(b"tkhd", bytes(76) + struct.pack(">II", width << 16, height << 16))
    hdlr = box(b"hdlr", bytes(8) + b"vide" + bytes(12))
    trak = box(b"trak", tkhd + box(b"mdia", hdlr))
    mdat = box(b"mdat", _noise(f"mp4{label}{seconds}", 1024))
    return box(b"ftyp", b"isom\x00\x00\x02\x00isomiso2mp41") + box(b"moov", mvhd + trak) + mdat


def wav(seconds: float, label: str = "") -> bytes:
    buffer = io.BytesIO()
    rate = 2000
    with wave.open(buffer, "wb") as out:
        out.setnchannels(1)
        out.setsampwidth(1)
        out.setframerate(rate)
        frames = int(rate * seconds)
        out.writeframes(_noise(f"wav{label}", frames))
    return buffer.getvalue()


def csv_rows(rows: int, label: str = "") -> bytes:
    lines = ["name,email,city"]
    lines += [f"Lead {i} {label},lead{i}@example.com,Pune" for i in range(rows)]
    return ("\n".join(lines) + "\n").encode()


def _office(parts: Mapping[str, bytes]) -> bytes:
    return zip_of({"[Content_Types].xml": b"<Types/>", **parts})


def pptx(slides: int, label: str = "") -> bytes:
    parts = {
        f"ppt/slides/slide{i + 1}.xml": f"<p:sld>{label}{i}</p:sld>".encode() for i in range(slides)
    }
    return _office({"ppt/presentation.xml": b"<p:presentation/>", **parts})


def docx(pages: int, label: str = "") -> bytes:
    app = f"<Properties><Pages>{pages}</Pages></Properties>".encode()
    return _office(
        {"word/document.xml": f"<w:document>{label}</w:document>".encode(), "docProps/app.xml": app}
    )


def zip_of(files: Mapping[str, bytes]) -> bytes:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
        for name, content in files.items():
            info = zipfile.ZipInfo(name, date_time=_FIXED_TIME)
            info.compress_type = zipfile.ZIP_DEFLATED
            archive.writestr(info, content)
    return buffer.getvalue()
