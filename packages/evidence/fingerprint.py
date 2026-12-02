"""Give each buyer their own copy of a PDF."""

from datetime import datetime
from io import BytesIO

from pypdf import PdfReader, PdfWriter
from reportlab.lib.colors import HexColor
from reportlab.pdfgen.canvas import Canvas

from packages.ledger.canonical import sha256_hex


def fingerprint_id(order_id: str, product_id: str) -> str:
    return sha256_hex(f"countersign.fingerprint.v1\x00{order_id}\x00{product_id}".encode())[:24]


def fingerprint_pdf(
    source: bytes, *, order_id: str, fingerprint: str, delivered_at: datetime
) -> bytes:
    """Stamp every page and the document metadata with the order."""
    writer = PdfWriter(clone_from=PdfReader(BytesIO(source)))
    for page in writer.pages:
        width, height = float(page.mediabox.width), float(page.mediabox.height)
        stamp = _footer(width, height, f"Licensed copy  {order_id}  {fingerprint}")
        page.merge_page(PdfReader(BytesIO(stamp)).pages[0])
    writer.add_metadata(
        {
            "/CountersignOrder": order_id,
            "/CountersignFingerprint": fingerprint,
            "/CountersignDeliveredAt": delivered_at.isoformat(timespec="seconds"),
        }
    )
    output = BytesIO()
    writer.write(output)
    return output.getvalue()


def _footer(width: float, height: float, text: str) -> bytes:
    buffer = BytesIO()
    canvas = Canvas(buffer, pagesize=(width, height), invariant=1)
    canvas.setFont("Courier", 7)
    canvas.setFillColor(HexColor("#55594D"))
    canvas.drawCentredString(width / 2, 18, text)
    canvas.save()
    return buffer.getvalue()
