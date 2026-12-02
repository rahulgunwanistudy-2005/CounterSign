"""Claim verifier: keeps a sentence only when the ledger can back it.

The default is to drop. A sentence survives when all of these hold:
  1. it cites at least one entry, and every cited entry exists
  2. it matches a known claim, and cites an entry of the kind that claim needs
  3. every number, date, time, amount and hash in it appears in a cited entry
  4. it makes no claim that a ledger can never prove (negatives, motive, identity)
  5. it is short, so a second claim cannot hide behind a supported one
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
    UNPROVABLE = "unprovable_claim"
    UNRECOGNIZED = "unrecognized_claim"
    TOO_LONG = "too_long"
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

_UNPROVABLE = re.compile(
    r"\b(not|never|no|none|nobody|without|cannot|can't|\w+n't|neither|nor|"
    r"admit\w*|confess\w*|acknowledg\w*|lie[sd]?|lying|liar|fraudster|scam\w*|criminal|steal\w*|"
    r"stole|intend\w*|motive|knew|knowing\w*|deliberate\w*|regret\w*|satisf\w*|happy|enjoy\w*|"
    r"always|every time|identity|government|passport|fingerprint scan|face|ip address|gps|"
    r"location|shipp\w*|courier|tracking number|physical\w*|guarantee\w*|undoubtedly|clearly|"
    r"obviously|proves beyond|phone|called us|emailed us|told us|said|thank\w*|repeat customer|"
    r"previous orders?|3-?d ?secure|3ds|cvv|avs)\b",
    re.IGNORECASE,
)


@dataclass(frozen=True, slots=True)
class _ClaimRule:
    pattern: re.Pattern[str]
    supported_by: Callable[[Fact], bool]
    needs: str


def _rule(pattern: str, supported_by: Callable[[Fact], bool], needs: str) -> _ClaimRule:
    return _ClaimRule(re.compile(pattern, re.IGNORECASE), supported_by, needs)


def _is(kind: EntryKind) -> Callable[[Fact], bool]:
    return lambda fact: fact.kind is kind


def _consent_by(*methods: str) -> Callable[[Fact], bool]:
    return lambda fact: (
        fact.kind is EntryKind.CONSENT_RECORDED and fact.data.get("method") in methods
    )


_RULES: tuple[_ClaimRule, ...] = (
    _rule(r"\bpasskey|\bwebauthn", _consent_by("passkey"), "a passkey consent entry"),
    _rule(r"\bap2\b|\bmandate\b", _consent_by("ap2"), "an AP2 consent entry"),
    _rule(r"\bemail(ed)? link|\bconfirmation link", _consent_by("email"), "an email consent entry"),
    _rule(
        r"\b(consent\w*|authoriz\w*|approv\w*|confirmed|sign(ed|ature)|cryptographic\w*)\b",
        _is(EntryKind.CONSENT_RECORDED),
        "a consent entry",
    ),
    _rule(
        r"\b(paid|payment|charged?|captured)\b",
        _is(EntryKind.PAYMENT_CAPTURED),
        "a payment entry",
    ),
    _rule(
        r"\b(delivered|delivery|fingerprint(ed)?|unique (copy|file))\b",
        _is(EntryKind.FILE_DELIVERED),
        "a delivery entry",
    ),
    _rule(
        r"\b(download\w*|access(ed)?|opened|retrieved|viewed)\b",
        _is(EntryKind.FILE_ACCESSED),
        "an access entry",
    ),
    _rule(r"\brefund(ed|s)?\b(?! polic)", _is(EntryKind.REFUND_ISSUED), "a refund entry"),
    _rule(
        r"\b(order\w*|placed|purchas\w*|cart|bought|refund policy|policy|product|agent)\b",
        _is(EntryKind.ORDER_PLACED),
        "an order entry",
    ),
)
# Words like "order" or "purchase" appear in most sentences as plain nouns. They must be backed
# only when nothing more specific in the sentence is.
_GENERAL_RULE = _RULES[-1]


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
    if match := _UNPROVABLE.search(prose):
        return report(Verdict.UNPROVABLE, f"'{match.group(0)}' is not something a ledger can prove")

    if len(prose.split()) > MAX_WORDS:
        return report(Verdict.TOO_LONG, f"longer than {MAX_WORDS} words")

    cited = [by_seq[seq] for seq in citations]
    matched = [rule for rule in _RULES if rule.pattern.search(prose)]
    if not matched:
        return report(Verdict.UNRECOGNIZED, "matches no claim the ledger can back")
    specific = [rule for rule in matched if rule is not _GENERAL_RULE] or matched
    for rule in specific:
        if not any(rule.supported_by(fact) for fact in cited):
            return report(Verdict.WRONG_EVIDENCE, f"needs {rule.needs}")

    allowed = _allowed_values(cited)
    for token in _tokens(prose):
        if token not in allowed:
            return report(Verdict.VALUE_MISMATCH, f"'{token}' is not in the cited entries")
    return report(Verdict.KEPT, "every claim matches a cited entry")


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
_NUMBER = re.compile(r"\d[\d,]*(?:\.\d+)?")
_WORD_NUMBER = re.compile(rf"\b({'|'.join(_WORD_NUMBERS)})\b", re.IGNORECASE)


def _tokens(prose: str) -> list[str]:
    """Pull every checkable value out of a sentence, most specific shape first."""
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
    take(_WORD_NUMBER, rest, lambda match: f"num:{_WORD_NUMBERS[match.group(0).lower()]}")
    return tokens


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
    plain = text.replace(",", "").rstrip(".")
    if "." in plain:
        plain = plain.rstrip("0").rstrip(".")
    return plain.lstrip("0") or "0"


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
    for fact in {fact.seq: fact for fact in cited}.values():
        counts[fact.kind] = counts.get(fact.kind, 0) + 1
        allowed.update(_value_forms(fact.at))
        for key, value in _leaves(fact.data):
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
    return set(_tokens(text)) | ({f"id:{text}"} if _IDENTIFIER.fullmatch(text) else set())


def _parse_datetime(text: str) -> datetime | None:
    if len(text) < 19 or text[10] != "T":
        return None
    try:
        return datetime.fromisoformat(text)
    except ValueError:
        return None
