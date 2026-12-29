import pytest

from packages.domain.grounding import Proposal, Rejection, ground
from packages.domain.provenance import Untrusted
from packages.listing.claims import Comparator, Origin, read_field, read_listing
from packages.listing.snapshot import Listing
from packages.listing.units import Unit, describe

pytestmark = pytest.mark.unit


def one(text: str) -> tuple[Unit, int, Comparator] | None:
    claims = read_field("description", text)
    assert len(claims) <= 1, claims
    return (claims[0].unit, claims[0].amount, claims[0].comparator) if claims else None


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("50 Premium Canva Templates", (Unit.TEMPLATE, 50, Comparator.AT_LEAST)),
        ("Get 50+ editable templates", (Unit.TEMPLATE, 50, Comparator.AT_LEAST)),
        ("over 120 pages", (Unit.PAGE, 120, Comparator.AT_LEAST)),
        ("around 30 LUTs", (Unit.LUT, 30, Comparator.ABOUT)),
        ("Fifty cinematic LUTs", (Unit.LUT, 50, Comparator.AT_LEAST)),
        ("twenty-five Lightroom presets", (Unit.PRESET, 25, Comparator.AT_LEAST)),
        ("a dozen mockups", (Unit.MOCKUP, 12, Comparator.AT_LEAST)),
        ("1,00,000 verified leads", (Unit.ROW, 100_000, Comparator.AT_LEAST)),
        ("52 weekly pages", (Unit.PAGE, 52, Comparator.AT_LEAST)),
        ("a dozen display fonts", (Unit.FONT, 12, Comparator.AT_LEAST)),
        ("Planner Bundle: 12 templates", (Unit.TEMPLATE, 12, Comparator.AT_LEAST)),
        ("120-page workbook", (Unit.PAGE, 120, Comparator.AT_LEAST)),
        ("16:9 slides", None),
        ("3-5 templates a week", None),
        ("100 happy customers love these templates", None),
        ("Trusted by 2,000 designers. Fonts included.", None),
        ("1,00,000 leads", (Unit.ROW, 100_000, Comparator.AT_LEAST)),
        ("10K+ contacts", (Unit.ROW, 10_000, Comparator.AT_LEAST)),
        ("12 video lessons", (Unit.VIDEO, 12, Comparator.AT_LEAST)),
        ("8 sound effects", (Unit.TRACK, 8, Comparator.AT_LEAST)),
        ("10 hours of video", (Unit.RUNTIME, 36_000, Comparator.AT_LEAST)),
        ("2h 30m of footage", (Unit.RUNTIME, 9_000, Comparator.AT_LEAST)),
        ("1.5 hrs of lessons", (Unit.RUNTIME, 5_400, Comparator.AT_LEAST)),
    ],
)
def test_reads_promises(text: str, expected: tuple[Unit, int, Comparator] | None) -> None:
    assert one(text) == expected


@pytest.mark.parametrize(
    "text",
    [
        "Only ₹1,499 for the templates",
        "Rs 499 templates",
        "Story size 9:16 templates",
        "Updated for 2026 templates",
        "4K presets",
        "1080p clips",
        "Up to 20 icons",
        "upto 20 icons",
        "Each template uses 2 fonts",
        "Uses 3 free Google fonts",
        "3 fonts (not included)",
        "2 fonts per template",
        "50% off all templates",
        "Reply within 24 hours",
        "Trusted by 5,000 creators",
        "10-15 templates",
        "Rated 4.9 by 500 buyers",
    ],
)
def test_ignores_what_is_not_a_promise(text: str) -> None:
    assert one(text) is None


def test_one_claim_per_unit_and_the_largest_promise_wins() -> None:
    claims = read_listing(
        {
            "title": "50 Canva Templates",
            "description": "Includes 25 story templates and 25 feed templates. 3 bonus fonts.",
        }
    )
    assert [(c.unit, c.amount) for c in claims] == [(Unit.TEMPLATE, 50), (Unit.FONT, 3)]
    template = claims[0]
    assert template.quotes[0].field == "title"
    assert [q.text for q in template.quotes] == [
        "50 Canva Templates",
        "25 story templates",
        "25 feed templates",
    ]


def test_quotes_point_at_the_exact_characters() -> None:
    text = "A pack of 50 premium Canva templates for creators."
    [claim] = read_field("description", text)
    quote = claim.quotes[0]
    assert text[quote.start : quote.end] == "50 premium Canva templates"


def test_about_allows_ten_percent() -> None:
    [claim] = read_field("d", "about 50 icons")
    assert claim.minimum == 45


def test_listing_hash_is_stable_and_changes_with_any_edit() -> None:
    listing = Listing("T", "50 templates", ("x",), 149_900, "INR", "templates", "All sales final")
    same = Listing("T", "50 templates", ("x",), 149_900, "INR", "templates", "All sales final")
    edited = Listing("T", "40 templates", ("x",), 149_900, "INR", "templates", "All sales final")
    assert listing.digest == same.digest != edited.digest
    assert Listing.from_json(listing.to_json()) == listing


def test_describe() -> None:
    assert describe(Unit.TEMPLATE, 1) == "1 template"
    assert describe(Unit.RUNTIME, 9000) == "2 h 30 min of runtime"


FIELDS = {
    "description": "This bundle has fifty premium layouts, 40 wedding invitations and 30 brand kits.",
    "highlight.0": "Each template uses 2 fonts",
}


def proposal(quote: str, amount: int, unit: Unit) -> Untrusted[Proposal]:
    return Untrusted(Proposal(quote, amount, unit))


def test_a_model_quote_the_rules_can_read_is_as_strong_as_a_rule() -> None:
    result = ground(proposal("FIFTY  premium layouts", 50, Unit.TEMPLATE), FIELDS)
    assert result.claim is not None
    assert result.claim.origin is Origin.MODEL_LOCATED
    assert result.claim.can_refund


def test_words_the_rules_do_not_know_need_a_person() -> None:
    result = ground(proposal("40 wedding invitations", 40, Unit.TEMPLATE), FIELDS)
    assert result.claim is not None
    assert result.claim.origin is Origin.MODEL_MAPPED


def test_a_quote_cut_out_of_its_context_cannot_refund() -> None:
    result = ground(proposal("2 fonts", 2, Unit.FONT), FIELDS)
    assert result.claim is not None
    assert not result.claim.can_refund


def test_a_unit_only_the_model_named_can_never_refund() -> None:
    result = ground(proposal("30 brand kits", 30, Unit.TEMPLATE), FIELDS)
    assert result.claim is not None
    assert result.claim.origin is Origin.MODEL_MAPPED
    assert not result.claim.can_refund


@pytest.mark.parametrize(
    ("quote", "amount", "reason"),
    [
        ("80 stunning layouts", 80, Rejection.NOT_IN_LISTING),
        ("30 brand kits", 60, Rejection.RULES_READ_OTHER_NUMBER),
        ("brand kits", 30, Rejection.NUMBER_NOT_IN_QUOTE),
        ("x" * 300, 1, Rejection.TOO_LONG),
    ],
)
def test_bad_pointers_are_rejected(quote: str, amount: int, reason: Rejection) -> None:
    result = ground(proposal(quote, amount, Unit.TEMPLATE), FIELDS)
    assert result.claim is None
    assert result.rejection is reason
