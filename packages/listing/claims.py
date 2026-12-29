"""Read countable promises out of a listing with fixed rules.

The reader only accepts a number followed by a known noun, with nothing but filler words in
between. Prices, ratios, ranges, years, resolutions and "up to" phrases are never promises.
Every claim keeps the exact characters it came from, so the page can underline them and a
person can check the reading.
"""

import math
import re
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from enum import StrEnum

from packages.listing.units import FILLERS, NOUNS, RUNTIME_NOUNS, Unit, describe


class Comparator(StrEnum):
    AT_LEAST = "at_least"
    ABOUT = "about"


class Origin(StrEnum):
    # The fixed rules read the number and the noun.
    RULE = "rule"
    # A model pointed at the quote, and the fixed rules read it the same way.
    MODEL_LOCATED = "model_located"
    # A model pointed at the quote and named the unit. The rules found the number only.
    MODEL_MAPPED = "model_mapped"


# A claim that a model mapped can send a case to the creator, never refund money.
CAN_REFUND = frozenset({Origin.RULE, Origin.MODEL_LOCATED})
ABOUT_TOLERANCE = 0.10


@dataclass(frozen=True, slots=True)
class Quote:
    field: str
    start: int
    end: int
    text: str


@dataclass(frozen=True, slots=True)
class Claim:
    unit: Unit
    amount: int
    comparator: Comparator
    origin: Origin
    quotes: tuple[Quote, ...]

    @property
    def minimum(self) -> int:
        """The smallest delivered amount that keeps the promise."""
        if self.comparator is Comparator.ABOUT:
            return math.floor(self.amount * (1 - ABOUT_TOLERANCE))
        return self.amount

    @property
    def label(self) -> str:
        prefix = "about " if self.comparator is Comparator.ABOUT else ""
        return prefix + describe(self.unit, self.amount)

    @property
    def can_refund(self) -> bool:
        return self.origin in CAN_REFUND

    def to_json(self) -> dict[str, object]:
        return {
            "unit": self.unit.value,
            "amount": self.amount,
            "minimum": self.minimum,
            "comparator": self.comparator.value,
            "origin": self.origin.value,
            "label": self.label,
            "quotes": [
                {"field": q.field, "start": q.start, "end": q.end, "text": q.text}
                for q in self.quotes
            ],
        }

    @classmethod
    def from_json(cls, data: Mapping[str, object]) -> "Claim":
        quotes = data["quotes"]
        assert isinstance(quotes, list)
        return cls(
            unit=Unit(str(data["unit"])),
            amount=int(str(data["amount"])),
            comparator=Comparator(str(data["comparator"])),
            origin=Origin(str(data["origin"])),
            quotes=tuple(
                Quote(str(q["field"]), int(q["start"]), int(q["end"]), str(q["text"]))
                for q in quotes
            ),
        )


@dataclass(frozen=True, slots=True)
class _Token:
    text: str
    start: int
    end: int

    @property
    def lower(self) -> str:
        return self.text.lower()


_TOKEN = re.compile(r"\d[\d,]*(?:\.\d+)?[kK]?\+?|[^\W\d_][\w'’\-]*|[^\s\w]")
_NUMBER = re.compile(r"^(\d{1,3}(?:,\d{2,3})+|\d+)(\.\d+)?([kK])?(\+)?$")
_CURRENCY = frozenset({"₹", "$", "€", "£", "rs", "inr", "usd", "rupees"})
_RATIO = frozenset({"x", "×", "*"})
# These join numbers only when they touch them: "16:9", "1/2", "3-5". "Bundle: 12" is a count.
_TOUCHING_RATIO = frozenset({":", "/", "-", "–"})
# Words that may sit between a number and its noun without a meaning of their own.
_MAX_ADJECTIVES = 2
_ADJECTIVE = re.compile(r"[a-z][a-z'-]+")
_NOT_ADJECTIVES = frozenset(
    {
        "to",
        "or",
        "than",
        "from",
        "by",
        "at",
        "on",
        "is",
        "are",
        "was",
        "were",
        "be",
        "per",
        "each",
        "every",
        "not",
        "no",
        "without",
        "only",
        "more",
        "less",
        "fewer",
        "times",
        "days",
        "weeks",
        "months",
        "years",
        "hours",
        "minutes",
        "people",
        "customers",
    }
)
_UP_TO = (("up", "to"), ("upto",), ("max",), ("maximum",))
_AT_LEAST = (("at", "least"), ("more", "than"), ("over",), ("minimum",), ("min",), ("atleast",))
_ABOUT = (
    ("about",),
    ("around",),
    ("approx",),
    ("approximately",),
    ("nearly",),
    ("almost",),
    ("~",),
)
_PLUS_AFTER = (("+",), ("plus",), ("or", "more"))

# Words before a number that make it something other than what the pack contains.
_DISTRIBUTIVE = frozenset({"each", "every", "per"})
_NOT_INCLUDED_BEFORE = frozenset(
    {"uses", "using", "used", "requires", "require", "needs", "need", "compatible", "supports"}
)
_RUNTIME_CONTEXT_AFTER = frozenset(
    {
        *("of", "video", "videos", "content", "footage", "lessons", "lesson", "audio", "music"),
        *("tutorials", "tutorial", "training", "recording", "recordings", "course", "classes"),
        *("lectures", "teaching", "instruction", "sound", "samples", "runtime", "playtime"),
    }
)
_RUNTIME_CONTEXT_BEFORE = frozenset({"runtime", "duration", "length", "total", "playtime"})
_STOPS = frozenset({".", "!", "?", ";", "•", "|", "·"})

_SMALL = {
    word: value
    for value, word in enumerate(
        (
            *("zero", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine"),
            *("ten", "eleven", "twelve", "thirteen", "fourteen", "fifteen", "sixteen"),
            *("seventeen", "eighteen", "nineteen"),
        )
    )
}
_TENS = {
    word: (index + 2) * 10
    for index, word in enumerate(
        ("twenty", "thirty", "forty", "fifty", "sixty", "seventy", "eighty", "ninety")
    )
}
_MAX_FILLERS = 4
_MAX_AMOUNT = 10_000_000


def tokenize(text: str) -> list[_Token]:
    return [_Token(m.group(), m.start(), m.end()) for m in _TOKEN.finditer(text)]


@dataclass(frozen=True, slots=True)
class _Number:
    value: float
    first: int  # token index where the number starts
    last: int  # token index where it ends
    plus: bool


def read_number(tokens: list[_Token], i: int) -> _Number | None:
    token = tokens[i]
    match = _NUMBER.match(token.text)
    if match:
        whole, fraction, kilo, plus = match.groups()
        if "," in whole and not re.fullmatch(r"\d{1,3}(,\d{3})+|\d{1,2}(,\d{2})*,\d{3}", whole):
            return None
        value = float(whole.replace(",", "") + (fraction or ""))
        if kilo:
            # "4K" is a resolution, "10K+" is ten thousand.
            if value < 10 and not plus and not fraction:
                return None
            value *= 1000
        return _Number(value, i, i, bool(plus))
    word = token.lower
    if word in ("a", "an") and i + 1 < len(tokens) and tokens[i + 1].lower in ("dozen", "hundred"):
        return _Number(12 if tokens[i + 1].lower == "dozen" else 100, i, i + 1, False)
    if word == "dozen":
        return _Number(12, i, i, False)
    if "-" in word:
        tens, _, units = word.partition("-")
        if tens in _TENS and units in _SMALL and 0 < _SMALL[units] < 10:
            return _Number(_TENS[tens] + _SMALL[units], i, i, False)
        return None
    if word in _TENS:
        nxt = tokens[i + 1].lower if i + 1 < len(tokens) else ""
        if nxt in _SMALL and 0 < _SMALL[nxt] < 10:
            return _Number(_TENS[word] + _SMALL[nxt], i, i + 1, False)
        return _Number(_TENS[word], i, i, False)
    if word in _SMALL and word != "zero":
        nxt = tokens[i + 1].lower if i + 1 < len(tokens) else ""
        if nxt == "hundred":
            return _Number(_SMALL[word] * 100, i, i + 1, False)
        return _Number(_SMALL[word], i, i, False)
    return None


def _ends_with(tokens: list[_Token], i: int, phrases: Iterable[tuple[str, ...]]) -> bool:
    """True when the tokens just before index i spell one of the phrases."""
    for phrase in phrases:
        n = len(phrase)
        if i - n >= 0 and tuple(t.lower for t in tokens[i - n : i]) == phrase:
            return True
    return False


def _starts_with(tokens: list[_Token], i: int, phrases: Iterable[tuple[str, ...]]) -> bool:
    for phrase in phrases:
        n = len(phrase)
        if tuple(t.lower for t in tokens[i : i + n]) == phrase:
            return True
    return False


def _noun_at(tokens: list[_Token], i: int) -> tuple[Unit, int] | None:
    """A known noun starting at token i, and how many tokens it spans."""
    if i + 1 < len(tokens):
        pair = f"{tokens[i].lower} {tokens[i + 1].lower}"
        if pair in NOUNS:
            return NOUNS[pair], 2
    word = tokens[i].lower.rstrip("'’")
    if word in NOUNS:
        return NOUNS[word], 1
    return None


def _runtime_at(tokens: list[_Token], i: int) -> int | None:
    if i < len(tokens):
        return RUNTIME_NOUNS.get(tokens[i].lower.rstrip("."))
    return None


def _is_year(number: _Number, token: _Token) -> bool:
    return token.text.isdigit() and len(token.text) == 4 and 1990 <= number.value <= 2099


def read_field(field: str, text: str) -> list[Claim]:
    """Every countable promise in one field, in reading order."""
    tokens = tokenize(text)
    claims: list[Claim] = []
    i = 0
    while i < len(tokens):
        number = read_number(tokens, i)
        if number is None:
            i += 1
            continue
        found = _claim_from(field, text, tokens, number)
        if found is None:
            i = number.last + 1
            continue
        claim, last = found
        claims.append(claim)
        i = last + 1
    return claims


def _claim_from(
    field: str, text: str, tokens: list[_Token], number: _Number
) -> tuple[Claim, int] | None:
    first = tokens[number.first]
    before = tokens[number.first - 1].lower if number.first > 0 else ""
    after = tokens[number.last + 1].lower if number.last + 1 < len(tokens) else ""
    if before in _CURRENCY or before in _RATIO or after in _RATIO or after == "%":
        return None
    if _touching_ratio(tokens, number):
        return None
    if _is_year(number, first) or _ends_with(tokens, number.first, _UP_TO):
        return None
    if number.value <= 0 or number.value > _MAX_AMOUNT:
        return None
    before_words = _window_before(text, tokens, number.first)
    if before_words & _DISTRIBUTIVE or before_words & _NOT_INCLUDED_BEFORE:
        return None

    comparator = Comparator.AT_LEAST
    if _ends_with(tokens, number.first, _ABOUT):
        comparator = Comparator.ABOUT
    start_token = number.first
    for phrase in (*_AT_LEAST, *_ABOUT):
        if _ends_with(tokens, number.first, (phrase,)):
            start_token = number.first - len(phrase)
            break

    j = number.last + 1
    if j < len(tokens) and _starts_with(tokens, j, (("+",), ("plus",))):
        j += 1
    elif (
        j + 1 < len(tokens)
        and tokens[j].text in ("-", "–")
        and tokens[j].start == tokens[j - 1].end
        and tokens[j + 1].start == tokens[j].end
    ):
        # "120-page workbook", "30-slide deck"
        j += 1

    seconds = _runtime_at(tokens, j)
    if seconds is not None:
        total = number.value * seconds
        last = j
        # "2 hours 30 minutes", "2h 30m"
        follow = read_number(tokens, j + 1) if j + 1 < len(tokens) else None
        extra = _runtime_at(tokens, follow.last + 1) if follow is not None else None
        if follow is not None and extra is not None and extra < seconds:
            total += follow.value * extra
            last = follow.last + 1
        if not (
            before_words & _RUNTIME_CONTEXT_BEFORE
            or _window_after(text, tokens, last, 2) & _RUNTIME_CONTEXT_AFTER
        ):
            return None
        amount = round(total)
        return _make(field, text, tokens, Unit.RUNTIME, amount, comparator, start_token, last)

    fillers = 0
    adjectives = 0
    while j < len(tokens):
        noun = _noun_at(tokens, j)
        if noun is not None:
            unit, span = noun
            amount = round(number.value)
            last = j + span - 1
            if last + 1 < len(tokens) and _starts_with(tokens, last + 1, (("or", "more"),)):
                last += 2
            after_words = _window_after(text, tokens, last, 3)
            if after_words & _DISTRIBUTIVE or {"not", "included"} <= after_words:
                return None
            return _make(field, text, tokens, unit, amount, comparator, start_token, last)
        word = tokens[j].lower
        if word in FILLERS and fillers < _MAX_FILLERS:
            fillers += 1
        elif (
            adjectives < _MAX_ADJECTIVES
            and _ADJECTIVE.fullmatch(word)
            and word not in _NOT_ADJECTIVES
            and read_number(tokens, j) is None
        ):
            # "52 weekly pages", "1,200 line icons", "a dozen display fonts"
            adjectives += 1
        else:
            return None
        j += 1
    return None


def _touching_ratio(tokens: list[_Token], number: _Number) -> bool:
    """True for the numbers in "16:9", "1/2" or "3-5", where the sign touches a number."""
    first, last = number.first, number.last
    if first >= 2:
        sign, other = tokens[first - 1], tokens[first - 2]
        if (
            sign.text in _TOUCHING_RATIO
            and sign.end == tokens[first].start
            and other.end == sign.start
            and _NUMBER.match(other.text)
        ):
            return True
    if last + 2 < len(tokens):
        sign, other = tokens[last + 1], tokens[last + 2]
        if (
            sign.text in _TOUCHING_RATIO
            and sign.start == tokens[last].end
            and other.start == sign.end
            and _NUMBER.match(other.text)
        ):
            return True
    return False


def _window_before(text: str, tokens: list[_Token], first: int, size: int = 4) -> set[str]:
    """Lower-case words just before a token, within the same sentence and line."""
    words: set[str] = set()
    i = first - 1
    while i >= 0 and first - i <= size:
        if tokens[i].text in _STOPS or "\n" in text[tokens[i].end : tokens[i + 1].start]:
            break
        words.add(tokens[i].lower)
        i -= 1
    return words


def _window_after(text: str, tokens: list[_Token], last: int, size: int) -> set[str]:
    words: set[str] = set()
    i = last + 1
    while i < len(tokens) and i - last <= size:
        if tokens[i].text in _STOPS or "\n" in text[tokens[i - 1].end : tokens[i].start]:
            break
        words.add(tokens[i].lower.strip("()"))
        i += 1
    return words


def _make(
    field: str,
    text: str,
    tokens: list[_Token],
    unit: Unit,
    amount: int,
    comparator: Comparator,
    first: int,
    last: int,
) -> tuple[Claim, int] | None:
    if amount <= 0:
        return None
    start, end = tokens[first].start, tokens[last].end
    quote = Quote(field, start, end, text[start:end])
    return Claim(unit, amount, comparator, Origin.RULE, (quote,)), last


def read_listing(fields: Mapping[str, str]) -> list[Claim]:
    """All claims, one per unit and origin: the largest promise wins, with every quote kept."""
    return merge(claim for field, text in fields.items() for claim in read_field(field, text))


def merge(claims: Iterable[Claim]) -> list[Claim]:
    best: dict[tuple[Unit, bool], Claim] = {}
    quotes: dict[tuple[Unit, bool], list[Quote]] = {}
    for claim in claims:
        key = (claim.unit, claim.can_refund)
        quotes.setdefault(key, []).extend(claim.quotes)
        current = best.get(key)
        if current is None or claim.minimum > current.minimum:
            best[key] = claim
    merged: list[Claim] = []
    for key, claim in best.items():
        main = claim.quotes[0]
        rest = [q for q in quotes[key] if q != main]
        unique = list(dict.fromkeys([main, *rest]))
        merged.append(
            Claim(claim.unit, claim.amount, claim.comparator, claim.origin, tuple(unique))
        )
    # A refundable claim outranks a model-mapped one for the same unit, so drop the weaker
    # model-mapped claim when the rules already promise at least as much.
    result = []
    for claim in merged:
        if not claim.can_refund:
            ruled = best.get((claim.unit, True))
            if ruled is not None and ruled.minimum >= claim.minimum:
                continue
        result.append(claim)
    order = list(Unit)
    return sorted(result, key=lambda c: (order.index(c.unit), not c.can_refund))
