"""Replace personal data with placeholders before the LLM call, and put it back after.

Email, links and phone numbers are found with patterns, which are reliable. The name is
taken from the first line of the resume, which is a guess: it works for the usual layout
and misses others. Both are measured in M6, not assumed.
"""

import re
from dataclasses import dataclass

from backend.app.schemas.resume import Resume

EMAIL = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")
URL = re.compile(
    r"(?:https?://|www\.)[^\s<>()]+"
    r"|\b(?:linkedin\.com|github\.com|gitlab\.com)/[^\s<>()]+",
    re.IGNORECASE,
)
PHONE = re.compile(r"(?<![\w@])[+(]?\d[\d\s().-]{5,}\d(?!\w)")
YEAR_OR_SHORT = re.compile(r"^(?:(?:19|20)\d{2}|\d{1,2})$")
PLACEHOLDER = re.compile(r"\b(EMAIL|URL|PHONE|NAME)_(\d+)\b")
NAME_WORD = re.compile(r"^[^\W\d_][\w'.-]*$")
TRAILING = ".,;:)"


@dataclass(frozen=True)
class Span:
    start: int
    end: int
    kind: str


class PiiMasker:
    """One masker per resume. It remembers which value got which placeholder."""

    def __init__(self) -> None:
        self.values: dict[str, str] = {}  # placeholder -> real value
        self._placeholders: dict[str, str] = {}  # real value -> placeholder
        self._counts: dict[str, int] = {}

    def mask(self, text: str) -> str:
        """Text with every detected value replaced. Values seen before keep their placeholder."""
        pieces, position = [], 0

        for span in _find_spans(text):
            pieces += [
                text[position : span.start],
                self._placeholder(span.kind, text[span.start : span.end]),
            ]
            position = span.end

        pieces.append(text[position:])

        return "".join(pieces)

    def scrub(self, text: str) -> str:
        """Hide known values in text that was built from the real resume, such as error messages."""
        for placeholder, value in sorted(self.values.items(), key=lambda item: -len(item[1])):
            text = re.sub(re.escape(value), placeholder, text, flags=re.IGNORECASE)

        return text

    def restore(self, text: str) -> str:
        return PLACEHOLDER.sub(lambda match: self.values.get(match[0], match[0]), text)

    def restore_resume(self, resume: Resume) -> Resume:
        """Put the real name, email and phone back.

        Placeholders anywhere else stay as they are. A model that was talked into writing
        a phone number into a skill should not have it put back by us.
        """
        return resume.model_copy(
            update={
                field: self.restore(value) if value else value
                for field in ("name", "email", "phone")
                for value in [getattr(resume, field)]
            }
        )

    def pin_name(self, resume: Resume) -> Resume:
        """Keep the real name if one was masked.

        The name was cut out before the model saw the resume, so the model has no say in it.
        If it wrote something else (a line in the resume told it to), the real name stays.
        """
        if "NAME_1" in self.values:
            return resume.model_copy(update={"name": self.values["NAME_1"]})

        return resume

    def counts(self) -> dict[str, int]:
        """How many values of each kind were masked. Never the values themselves."""
        return dict(self._counts)

    def _placeholder(self, kind: str, value: str) -> str:
        key = value.strip().lower()

        if key not in self._placeholders:
            self._counts[kind] = self._counts.get(kind, 0) + 1
            name = f"{kind}_{self._counts[kind]}"
            self._placeholders[key] = name
            self.values[name] = value

        return self._placeholders[key]


def _find_spans(text: str) -> list[Span]:
    """Non-overlapping spans. Email wins over a link, a link over a phone, the name over all."""
    spans: list[Span] = []

    def add(span: Span) -> None:
        if all(span.end <= other.start or span.start >= other.end for other in spans):
            spans.append(span)

    if name := _name_span(text):
        add(name)

    for kind, pattern in (("EMAIL", EMAIL), ("URL", URL), ("PHONE", PHONE)):
        for match in pattern.finditer(text):
            end = match.end()

            while kind == "URL" and end > match.start() and text[end - 1] in TRAILING:
                end -= 1

            if kind != "PHONE" or _is_phone(match[0]):
                add(Span(match.start(), end, kind))

    return sorted(spans, key=lambda span: span.start)


def _is_phone(candidate: str) -> bool:
    groups = re.findall(r"\d+", candidate)
    digits = sum(len(group) for group in groups)

    if not 7 <= digits <= 15:
        return False

    # "2019 - 2022" and "2019-07 - 2022-02" are date ranges, not phone numbers.
    return not all(YEAR_OR_SHORT.match(group) for group in groups)


def _name_span(text: str) -> Span | None:
    """The first non-empty line, if it looks like a person's name."""
    for line in text.splitlines(keepends=True):
        stripped = line.strip()

        if not stripped:
            continue

        words = stripped.split()
        looks_like_name = 2 <= len(words) <= 4 and all(NAME_WORD.match(word) for word in words)

        if not looks_like_name or "@" in stripped:
            return None

        start = text.index(stripped, text.index(line))

        return Span(start, start + len(stripped), "NAME")

    return None
