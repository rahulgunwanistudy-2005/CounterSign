"""Renders evidence PDFs. Same facts in, same bytes out."""

from collections.abc import Sequence
from dataclasses import dataclass
from io import BytesIO
from typing import Any
from xml.sax.saxutils import escape

from reportlab.lib.colors import HexColor
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.pdfgen.canvas import Canvas
from reportlab.platypus import (
    Flowable,
    PageBreak,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)

from packages.domain.entries import EntryKind
from packages.domain.money import format_amount
from packages.evidence.compiler import CompiledEvidence
from packages.evidence.facts import of_kind
from packages.evidence.playbooks import PLAYBOOKS, Item
from packages.evidence.verifier import VerifierReport

_INK = HexColor("#24251F")
_MUTED = HexColor("#55594D")
_RULE = HexColor("#CECBBD")
_TITLE = ParagraphStyle("title", fontName="Times-Roman", fontSize=26, leading=30, textColor=_INK)
_HEADING = ParagraphStyle(
    "heading", fontName="Times-Roman", fontSize=16, leading=20, textColor=_INK, spaceBefore=14,
    spaceAfter=6,
)  # fmt: skip
_BODY = ParagraphStyle("body", fontName="Helvetica", fontSize=9.5, leading=14, textColor=_INK)
_MONO = ParagraphStyle(
    "mono", fontName="Courier", fontSize=7.5, leading=10, textColor=_INK, wordWrap="CJK"
)
_LABEL = ParagraphStyle("label", fontName="Helvetica", fontSize=8, leading=11, textColor=_MUTED)
_WIDTH = A4[0] - 40 * mm


@dataclass(frozen=True, slots=True)
class PacketInput:
    dispute_id: str
    order_id: str
    evidence: CompiledEvidence
    report: VerifierReport | None
    chain: str
    key_id: str


def render_documents(packet: PacketInput) -> dict[Item, bytes]:
    """One PDF per file field the compiler asked for."""
    builders = {
        Item.RECEIPT: lambda: [*_receipt(packet)],
        Item.CONSENT_PROOF: lambda: [*_consent(packet)],
        Item.DELIVERY_PROOF: lambda: [*_delivery(packet)],
        Item.PACKET: lambda: _full_packet(packet),
    }
    return {
        item: _build(f"{item.name.title().replace('_', ' ')} {packet.order_id}", builders[item]())
        for item in packet.evidence.files
    }


def _full_packet(packet: PacketInput) -> list[Flowable]:
    story = [
        *_cover(packet),
        *_narrative(packet),
        PageBreak(),
        *_timeline(packet),
        *_receipt(packet),
    ]
    if Item.CONSENT_PROOF in packet.evidence.files:
        story += _consent(packet)
    if of_kind(packet.evidence.facts, EntryKind.FILE_DELIVERED):
        story += _delivery(packet)
    return [*story, *_policy(packet), *_how_to_verify(packet)]


def _cover(packet: PacketInput) -> list[Flowable]:
    playbook = PLAYBOOKS[packet.evidence.reason]
    return [
        Paragraph("Dispute evidence packet", _TITLE),
        Spacer(1, 8 * mm),
        _pairs(
            [
                ("Dispute", packet.dispute_id),
                ("Order", packet.order_id),
                ("Reason given", packet.evidence.reason.value),
                ("Claim answered", playbook.claim_to_answer),
                ("Ledger", packet.chain),
                ("Signing key", packet.key_id),
                ("Facts cited", str(len(packet.evidence.facts))),
            ]
        ),
        Spacer(1, 4 * mm),
        Paragraph(
            "Each fact below is an entry in a signed, hash-chained ledger written when the event "
            "happened. The number in brackets is the entry's position in that ledger.",
            _BODY,
        ),
    ]


def _narrative(packet: PacketInput) -> list[Flowable]:
    story: list[Flowable] = [Paragraph("Response", _HEADING)]
    if packet.report is None or not packet.report.kept:
        story.append(Paragraph("The facts below are submitted without a written summary.", _BODY))
        return story
    story.append(Paragraph(escape(packet.report.narrative), _BODY))
    if packet.report.dropped:
        story += [
            Spacer(1, 3 * mm),
            Paragraph(
                f"{packet.report.dropped} drafted sentence(s) were removed because the ledger "
                "could not back them.",
                _LABEL,
            ),
        ]
    return story


def _timeline(packet: PacketInput) -> list[Flowable]:
    return [
        Paragraph("Timeline", _HEADING),
        _table(
            ["Entry", "Time (UTC)", "Event", "Entry hash"],
            [
                [fact.citation, fact.at[:19], fact.kind.value, fact.entry_hash]
                for fact in packet.evidence.facts
            ],
            [16 * mm, 34 * mm, 38 * mm, _WIDTH - 88 * mm],
        ),
    ]


def _receipt(packet: PacketInput) -> list[Flowable]:
    order = of_kind(packet.evidence.facts, EntryKind.ORDER_PLACED)[0]
    currency = order.data["currency"]
    rows = [
        [str(line["quantity"]), line["title"], format_amount(line["unit_amount"], currency)]
        for line in order.data["lines"]
    ]
    pairs = [
        ("Order placed", f"{order.at[:19]} UTC {order.citation}"),
        ("Total", format_amount(order.data["total"], currency)),
        ("Cart hash", order.data["cart_hash"]),
    ]
    for payment in of_kind(packet.evidence.facts, EntryKind.PAYMENT_CAPTURED):
        pairs.append(
            (
                "Payment",
                f"{format_amount(payment.data['amount'], currency)} "
                f"{payment.data['charge']} {payment.citation}",
            )
        )
    return [
        Paragraph("Receipt", _HEADING),
        _table(["Qty", "Item", "Price"], rows, [14 * mm, _WIDTH - 54 * mm, 40 * mm]),
        Spacer(1, 3 * mm),
        _pairs(pairs),
    ]


def _consent(packet: PacketInput) -> list[Flowable]:
    story: list[Flowable] = [Paragraph("Buyer consent", _HEADING)]
    for fact in of_kind(packet.evidence.facts, EntryKind.CONSENT_RECORDED):
        story.append(
            _pairs(
                [
                    ("Recorded", f"{fact.at[:19]} UTC {fact.citation}"),
                    ("Strength", fact.data["level"]),
                    ("Method", fact.data["method"]),
                    ("Cart hash signed", fact.data["cart_hash"]),
                    ("Proof hash", fact.data["proof_hash"]),
                ]
            )
        )
    return story


def _delivery(packet: PacketInput) -> list[Flowable]:
    story: list[Flowable] = [Paragraph("Delivery and access", _HEADING)]
    for fact in of_kind(packet.evidence.facts, EntryKind.FILE_DELIVERED):
        story.append(
            _pairs(
                [
                    ("Delivered", f"{fact.at[:19]} UTC {fact.citation}"),
                    ("Buyer's unique file", fact.data["fingerprint"]),
                    ("SHA-256 of the bytes", fact.data["sha256"]),
                    ("Size", f"{fact.data['size']} bytes"),
                ]
            )
        )
    accesses = of_kind(packet.evidence.facts, EntryKind.FILE_ACCESSED)
    if accesses:
        story += [
            Spacer(1, 3 * mm),
            _table(
                ["Entry", "Opened (UTC)", "Network", "Client hash"],
                [
                    [fact.citation, fact.at[:19], fact.data["network"], fact.data["client"]]
                    for fact in accesses
                ],
                [16 * mm, 34 * mm, 34 * mm, _WIDTH - 84 * mm],
            ),
        ]
    return story


def _policy(packet: PacketInput) -> list[Flowable]:
    order = of_kind(packet.evidence.facts, EntryKind.ORDER_PLACED)[0]
    return [
        Paragraph("Refund policy shown before payment", _HEADING),
        Paragraph(f"{escape(order.data['refund_policy'])} {order.citation}", _BODY),
    ]


def _how_to_verify(packet: PacketInput) -> list[Flowable]:
    return [
        Paragraph("How to check this packet", _HEADING),
        Paragraph(
            "Each entry hash is SHA-256 of the previous entry hash followed by SHA-256 of the "
            "entry's canonical JSON. Each entry hash is signed with the Ed25519 key named on the "
            "cover. The buyer's receipt contains the same entries and can be checked offline.",
            _BODY,
        ),
    ]


def _pairs(rows: Sequence[tuple[str, str]]) -> Table:
    table = Table(
        [[Paragraph(label, _LABEL), Paragraph(escape(value), _MONO)] for label, value in rows],
        colWidths=[38 * mm, _WIDTH - 38 * mm],
    )
    table.setStyle(_grid())
    return table


def _table(head: list[str], rows: list[list[str]], widths: list[float]) -> Table:
    body: list[list[Any]] = [[Paragraph(cell, _LABEL) for cell in head]]
    body += [[Paragraph(escape(cell), _MONO) for cell in row] for row in rows]
    table = Table(body, colWidths=widths, repeatRows=1)
    table.setStyle(_grid())
    return table


def _grid() -> TableStyle:
    return TableStyle(
        [
            ("LINEBELOW", (0, 0), (-1, -1), 0.4, _RULE),
            ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ("LEFTPADDING", (0, 0), (-1, -1), 0),
            ("TOPPADDING", (0, 0), (-1, -1), 3),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
        ]
    )


def _build(title: str, story: list[Flowable]) -> bytes:
    buffer = BytesIO()
    document = SimpleDocTemplate(
        buffer,
        pagesize=A4,
        title=title,
        author="Countersign",
        leftMargin=20 * mm,
        rightMargin=20 * mm,
        topMargin=20 * mm,
        bottomMargin=20 * mm,
        invariant=1,
    )

    def footer(canvas: Canvas, _: object) -> None:
        canvas.setFont("Helvetica", 7.5)
        canvas.setFillColor(_MUTED)
        canvas.drawString(20 * mm, 12 * mm, title)
        canvas.drawRightString(A4[0] - 20 * mm, 12 * mm, f"Page {canvas.getPageNumber()}")

    document.build(story, onFirstPage=footer, onLaterPages=footer)
    return buffer.getvalue()
