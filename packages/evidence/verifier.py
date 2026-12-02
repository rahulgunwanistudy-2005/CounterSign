"""Claim verifier: keeps a sentence only when the ledger can back it.

The default is to drop. A sentence survives when all of these hold:
  1. it cites at least one entry, and every cited entry exists
  2. it is short, so a second claim cannot hide behind a supported one
  3. every word is either plain connecting language or the word of a known claim
  4. it speaks of one kind of event, and the cited entries back every claim it makes
  5. every number, date, time, amount and hash appears in a cited entry

Rule 3 is a list of allowed words, not banned ones. Motives, negatives, places and other things
a ledger cannot prove are dropped because no claim has words for them.
"""

import re
from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum
from typing import Any

from packages.domain.entries import EntryKind
from packages.evidence.facts import Fact


class Verdict(StrEnum):
    KEPT = "kept"
    NO_CITATION = "no_citation"
    UNKNOWN_ENTRY = "unknown_entry"
    TOO_LONG = "too_long"
    UNPROVABLE = "unprovable_claim"
    WRONG_EVIDENCE = "citation_does_not_support_claim"
    VALUE_MISMATCH = "value_not_in_cited_entry"


@dataclass(frozen=True, slots=True)
class SentenceReport:
    text: str
    citations: tuple[int, ...]
    verdict: Verdict
    detail: str

    @property
    def kept(self) -> bool:
        return self.verdict is Verdict.KEPT


@dataclass(frozen=True, slots=True)
class VerifierReport:
    sentences: tuple[SentenceReport, ...]

    @property
    def narrative(self) -> str:
        return " ".join(sentence.text for sentence in self.sentences if sentence.kept)

    @property
    def kept(self) -> int:
        return sum(sentence.kept for sentence in self.sentences)

    @property
    def dropped(self) -> int:
        return len(self.sentences) - self.kept

    def to_payload(self) -> dict[str, Any]:
        return {
            "kept": self.kept,
            "dropped": self.dropped,
            "sentences": [
                {
                    "text": sentence.text,
                    "citations": list(sentence.citations),
                    "verdict": sentence.verdict.value,
                    "detail": sentence.detail,
                }
                for sentence in self.sentences
            ],
        }


MAX_WORDS = 40
_CITATION = re.compile(r"\[E:(\d+)\]")
# A sentence is everything up to its trailing run of citations, or up to closing punctuation.
_SENTENCE = re.compile(r"[^\[\]]*?(?:\[E:\d+\][\s,;]*)+[.!?]?|[^\[\]]+", re.DOTALL)
_PLAIN_END = re.compile(r"(?<=[.!?])\s+(?=[A-Z])")

_POSSESSIVE = re.compile(r"['\u2019]s\b")
_WORD = re.compile(r"\w+")

# Words that connect a sentence without claiming anything.
_PLAIN_WORDS = frozenset(
    re.findall(
        r"\w+",
        """
        a an the this that its it and or of for on at in to from by with through using via as per
        was were is are has had been which made came long date time times utc
        buyer file copy item product amount price total quantity
        record recorded recording entry ledger hash value currency
        """,
    )
)


@dataclass(frozen=True, slots=True)
class _Claim:
    words: frozenset[str]
    backed_by: Callable[[Fact], bool]
    needs: str


def _claim(words: str, backed_by: Callable[[Fact], bool], needs: str) -> _Claim:
    return _Claim(frozenset(words.split()), backed_by, needs)


def _is(*kinds: EntryKind) -> Callable[[Fact], bool]:
    return lambda fact: fact.kind in kinds


def _consent_by(*methods: str) -> Callable[[Fact], bool]:
    return lambda fact: (
        fact.kind is EntryKind.CONSENT_RECORDED and fact.data.get("method") in methods
    )


def _has(kind: EntryKind, key: str) -> Callable[[Fact], bool]:
    return lambda fact: fact.kind is kind and bool(fact.data.get(key))


_CLAIMS: tuple[_Claim, ...] = (
    _claim("passkey webauthn", _consent_by("passkey"), "a passkey consent entry"),
    _claim("ap2 mandate", _consent_by("ap2"), "an AP2 consent entry"),
    _claim("email emailed link", _consent_by("email"), "an email consent entry"),
    _claim(
        "sign signed signature cryptographic cryptographically",
        _consent_by("passkey", "ap2"),
        "a signed consent entry",
    ),
    _claim(
        "consent consented confirm confirmed confirmation approve approved approval "
        "authorize authorized authorization",
        _is(EntryKind.CONSENT_RECORDED),
        "a consent entry",
    ),
    _claim(
        "paid payment charge charged capture captured",
        _is(EntryKind.PAYMENT_CAPTURED),
        "a payment entry",
    ),
    _claim("risk rated assessed", _has(EntryKind.PAYMENT_CAPTURED, "risk"), "a risk rating"),
    _claim(
        "delivered delivery unique bytes size", _is(EntryKind.FILE_DELIVERED), "a delivery entry"
    ),
    _claim(
        "fingerprint fingerprinted",
        _is(EntryKind.FILE_DELIVERED, EntryKind.FILE_ACCESSED),
        "a delivery or access entry",
    ),
    _claim(
        "download downloaded downloads access accessed open opened opening retrieved network",
        _is(EntryKind.FILE_ACCESSED),
        "an access entry",
    ),
    _claim("refund refunded refunds", _is(EntryKind.REFUND_ISSUED), "a refund entry"),
    _claim("agent", _has(EntryKind.ORDER_PLACED, "agent"), "an order placed by an agent"),
    _claim("policy", _has(EntryKind.ORDER_PLACED, "refund_policy"), "an order with a policy"),
)
# Words like "order" and "cart" are plain nouns in most sentences. They need an order entry only
# when the sentence claims nothing more specific.
_ORDER = _claim(
    "order ordered placed purchase purchased cart bought channel",
    _is(EntryKind.ORDER_PLACED),
    "an order entry",
)
_KNOWN_WORDS = frozenset().union(_PLAIN_WORDS, _ORDER.words, *(claim.words for claim in _CLAIMS))

# Short values that may be repeated word for word from a cited entry.
_PHRASE_KEYS = frozenset({"title", "agent", "channel", "currency", "risk", "level", "method"})
# Numbers in prose written by a person are not facts about the sale.
_FREE_TEXT = frozenset({"title", "refund_policy"})
_QUOTE = re.compile(r"[\"\u201c]([^\"\u201c\u201d]+)[\"\u201d]")
_REFUND_POLICY = re.compile(r"\brefund policy\b", re.IGNORECASE)
_CURRENCY_SIGNS = {"$": " usd ", "\u20ac": " eur ", "\u00a3": " gbp ", "\u20b9": " inr "}


def split_sentences(narrative: str) -> list[str]:
    sentences: list[str] = []
    for chunk in _SENTENCE.findall(narrative):
        stripped = chunk.strip()
        if not stripped or stripped in {".", ",", ";"}:
            continue
        head = _CITATION.sub("", stripped)
        citations = stripped[len(_CITATION.split(stripped)[0]) :]
        parts = _PLAIN_END.split(head.strip())
        # Only the last plain sentence before the citations owns them.
        sentences.extend(part.strip() for part in parts[:-1] if part.strip())
        if last := parts[-1].strip().rstrip(" .,;"):
            cites = "".join(f" [E:{seq}]" for seq in _CITATION.findall(citations))
            sentences.append(f"{last}.{cites}")
    return sentences


def verify_narrative(narrative: str, facts: Sequence[Fact]) -> VerifierReport:
    by_seq = {fact.seq: fact for fact in facts}
    return VerifierReport(tuple(_check(text, by_seq) for text in split_sentences(narrative)))


def _check(text: str, by_seq: dict[int, Fact]) -> SentenceReport:
    citations = tuple(int(seq) for seq in _CITATION.findall(text))
    prose = _CITATION.sub("", text)

    def report(verdict: Verdict, detail: str) -> SentenceReport:
        return SentenceReport(text, citations, verdict, detail)

    if not citations:
        return report(Verdict.NO_CITATION, "cites no ledger entry")
    if unknown := [seq for seq in citations if seq not in by_seq]:
        return report(Verdict.UNKNOWN_ENTRY, f"no entry {unknown[0]} for this order")
    if len(prose.split()) > MAX_WORDS:
        return report(Verdict.TOO_LONG, f"longer than {MAX_WORDS} words")

    cited = [by_seq[seq] for seq in dict.fromkeys(citations)]
    tokens, words = _read(_without_quotes(prose, cited))
    for word in words:
        if word not in _KNOWN_WORDS:
            return report(Verdict.UNPROVABLE, f"'{word}' is not something a ledger can prove")

    if len({fact.kind for fact in cited}) > 1:
        return report(Verdict.WRONG_EVIDENCE, "speaks of more than one kind of event")
    claims = [claim for claim in _CLAIMS if not claim.words.isdisjoint(words)] or [_ORDER]
    for claim in claims:
        if not all(claim.backed_by(fact) for fact in cited):
            return report(Verdict.WRONG_EVIDENCE, f"needs {claim.needs}")

    allowed = _allowed_values(cited)
    for token in tokens:
        if token not in allowed:
            return report(Verdict.VALUE_MISMATCH, f"'{token}' is not in the cited entries")
    if len(cited) > 1 and any(token.startswith("time:") for token in tokens):
        return report(Verdict.VALUE_MISMATCH, "a clock time needs exactly one entry")
    return report(Verdict.KEPT, "every claim matches a cited entry")


def _without_quotes(prose: str, cited: Sequence[Fact]) -> str:
    """Remove text that repeats a cited entry word for word."""
    leaves = [(key, str(value)) for fact in cited for key, value in _leaves(fact.data)]
    texts = [" ".join(text.split()).casefold() for _, text in leaves]

    def drop(match: re.Match[str]) -> str:
        quoted = " ".join(match.group(1).split()).casefold().rstrip(".")
        return " " if any(quoted in text for text in texts) else match.group(0)

    prose = _REFUND_POLICY.sub("policy", _POSSESSIVE.sub("", _QUOTE.sub(drop, prose)))
    for sign, code in _CURRENCY_SIGNS.items():
        prose = prose.replace(sign, code)
    for key, text in sorted(leaves, key=lambda leaf: len(leaf[1]), reverse=True):
        if key in _PHRASE_KEYS and text:
            prose = re.sub(rf"(?<!\w){re.escape(text)}(?!\w)", " ", prose, flags=re.IGNORECASE)
    return prose


# --- values -----------------------------------------------------------------------------

_MONTHS = {
    name: index
    for index, names in enumerate(
        (
            ("january", "jan"), ("february", "feb"), ("march", "mar"), ("april", "apr"),
            ("may",), ("june", "jun"), ("july", "jul"), ("august", "aug"),
            ("september", "sept", "sep"), ("october", "oct"), ("november", "nov"),
            ("december", "dec"),
        ),
        start=1,
    )
    for name in names
}  # fmt: skip
_MONTH_PATTERN = "|".join(sorted(_MONTHS, key=len, reverse=True))
_WORD_NUMBERS = {
    word: str(value)
    for value, words in enumerate(
        (
            ("zero",), ("one", "once", "single"), ("two", "twice", "both"), ("three", "thrice"),
            ("four",), ("five",), ("six",), ("seven",), ("eight",), ("nine",), ("ten",),
            ("eleven",), ("twelve", "dozen"),
        )
    )
    for word in words
}  # fmt: skip

_DATE_TEXT = re.compile(
    rf"\b(?P<month>{_MONTH_PATTERN})\.?\s+(?P<day>\d{{1,2}})(?:st|nd|rd|th)?(?:,?\s+(?P<year>\d{{4}}))?"
    rf"|\b(?P<day2>\d{{1,2}})(?:st|nd|rd|th)?\s+(?P<month2>{_MONTH_PATTERN})\.?(?:,?\s+(?P<year2>\d{{4}}))?",
    re.IGNORECASE,
)
_DATE_ISO = re.compile(r"\b(\d{4})-(\d{2})-(\d{2})\b")
_TIME = re.compile(r"\b(\d{1,2}):(\d{2})(?::(\d{2}))?(?:\.\d+)?\s*(am|pm)?\b", re.IGNORECASE)
_HEX = re.compile(r"\b(?=[0-9a-f]*\d)(?=[0-9a-f]*[a-f])[0-9a-f]{8,64}\b", re.IGNORECASE)
_IDENTIFIER = re.compile(r"\b[a-z]{2,4}_[0-9A-Za-z_]{6,}\b")
_ALGORITHM = re.compile(r"\b(sha-?256|ed25519)\b", re.IGNORECASE)
_NUMBER = re.compile(r"(?<!\w)\d[\d,]*(?:\.\d+)?")
_WORD_NUMBER = re.compile(rf"\b({'|'.join(_WORD_NUMBERS)})\b", re.IGNORECASE)


def _read(prose: str) -> tuple[list[str], set[str]]:
    """Split a sentence into its checkable values and its words, most specific shape first."""
    tokens: list[str] = []

    def take(pattern: re.Pattern[str], text: str, render: Callable[[re.Match[str]], str]) -> str:
        tokens.extend(render(match) for match in pattern.finditer(text))
        return pattern.sub(" ", text)

    rest = take(_IDENTIFIER, _ALGORITHM.sub(" ", prose), lambda match: f"id:{match.group(0)}")
    rest = take(_DATE_ISO, rest, lambda match: f"date:{match.group(0)}")
    rest = take(_DATE_TEXT, rest, _date_token)
    rest = take(_TIME, rest, _time_token)
    rest = take(_HEX, rest, lambda match: f"hex:{match.group(0).lower()}")
    rest = take(_NUMBER, rest, lambda match: f"num:{_normalize_number(match.group(0))}")
    rest = take(_WORD_NUMBER, rest, lambda match: f"num:{_WORD_NUMBERS[match.group(0).lower()]}")
    return tokens, {word.casefold() for word in _WORD.findall(rest)}


def _date_token(match: re.Match[str]) -> str:
    month = _MONTHS[(match["month"] or match["month2"]).lower()]
    day = int(match["day"] or match["day2"])
    year = match["year"] or match["year2"]
    return f"date:{year}-{month:02d}-{day:02d}" if year else f"date:{month:02d}-{day:02d}"


def _time_token(match: re.Match[str]) -> str:
    hour = int(match[1])
    if suffix := (match[4] or "").lower():
        hour = hour % 12 + (12 if suffix == "pm" else 0)
    return f"time:{hour:02d}:{match[2]}" + (f":{match[3]}" if match[3] else "")


def _normalize_number(text: str) -> str:
    """Decimals stay, so the amount 19.00 can never stand in for the count 19."""
    return text.replace(",", "").rstrip(".").lstrip("0") or "0"


class _AllowedValues(set[str]):
    """Hashes may be quoted in shortened form, so membership allows hex prefixes."""

    def __contains__(self, token: object) -> bool:
        if super().__contains__(token):
            return True
        return (
            isinstance(token, str)
            and token.startswith("hex:")
            and any(value.startswith(token) for value in self if value.startswith("hex:"))
        )


def _allowed_values(cited: Sequence[Fact]) -> _AllowedValues:
    allowed = _AllowedValues()
    counts: dict[EntryKind, int] = {}
    for fact in cited:
        counts[fact.kind] = counts.get(fact.kind, 0) + 1
        allowed.update(_value_forms(fact.at))
        for key, value in _leaves(fact.data):
            if key in _FREE_TEXT:
                continue
            allowed.update(_value_forms(value, is_money="amount" in key or key == "total"))
    # "opened three times" is fine when three access entries are cited.
    allowed.update(f"num:{count}" for count in counts.values())
    return allowed


def _leaves(value: Any, key: str = "") -> Iterable[tuple[str, Any]]:
    if isinstance(value, dict):
        for name, item in value.items():
            yield from _leaves(item, name)
    elif isinstance(value, list):
        for item in value:
            yield from _leaves(item, key)
    else:
        yield key, value


def _value_forms(value: Any, *, is_money: bool = False) -> set[str]:
    if isinstance(value, bool) or value is None:
        return set()
    if isinstance(value, int):
        if is_money:
            return {f"num:{_normalize_number(f'{value // 100}.{value % 100:02d}')}"}
        return {f"num:{value}"}
    text = str(value)
    if moment := _parse_datetime(text):
        return {
            f"date:{moment:%Y-%m-%d}",
            f"date:{moment:%m-%d}",
            f"time:{moment:%H:%M}",
            f"time:{moment:%H:%M:%S}",
        }
    return set(_read(text)[0]) | ({f"id:{text}"} if _IDENTIFIER.fullmatch(text) else set())


def _parse_datetime(text: str) -> datetime | None:
    if len(text) < 19 or text[10] != "T":
        return None
    try:
        return datetime.fromisoformat(text)
    except ValueError:
        return None
