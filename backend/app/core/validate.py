"""Checks that the schema cannot make: dates, formats and values not in the source text."""

import re
from dataclasses import dataclass
from datetime import date

from backend.app.schemas.resume import Resume

MONTH = re.compile(r"^(\d{4})-(0[1-9]|1[0-2])$")
EMAIL = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
MIN_YEAR = 1950
MIN_PHONE_DIGITS = 7


@dataclass(frozen=True)
class Issue:
    path: str  # for example "experience[1].start"
    message: str

    def __str__(self) -> str:
        return f"{self.path}: {self.message}"


def validate_resume(resume: Resume, source: str, today: date | None = None) -> list[Issue]:
    """Every problem found, in field order. An empty list means the resume passes."""
    today = today or date.today()
    issues: list[Issue] = []
    text = _Source(source)

    _contact(resume, text, issues)

    for number, skill in enumerate(resume.skills):
        if not text.contains(skill):
            issues.append(Issue(f"skills[{number}]", f"'{skill}' is not in the resume text"))

    for number, job in enumerate(resume.experience):
        where = f"experience[{number}]"

        if not text.contains(job.company):
            issues.append(Issue(f"{where}.company", f"'{job.company}' is not in the resume text"))

        _dates(job.start, job.end, where, today, issues)

    for number, school in enumerate(resume.education):
        where = f"education[{number}]"

        if not text.contains(school.institution):
            message = f"'{school.institution}' is not in the resume text"
            issues.append(Issue(f"{where}.institution", message))

        if school.end_year is not None and not MIN_YEAR <= school.end_year <= today.year + 6:
            issues.append(Issue(f"{where}.end_year", f"{school.end_year} is not a plausible year"))

    return issues


def _contact(resume: Resume, text: "_Source", issues: list[Issue]) -> None:
    if resume.name and not text.contains(resume.name):
        issues.append(Issue("name", f"'{resume.name}' is not in the resume text"))

    if resume.email:
        if not EMAIL.match(resume.email):
            issues.append(Issue("email", f"'{resume.email}' is not a valid email address"))
        elif not text.contains(resume.email):
            issues.append(Issue("email", f"'{resume.email}' is not in the resume text"))

    if resume.phone:
        digits = re.sub(r"\D", "", resume.phone)

        if len(digits) < MIN_PHONE_DIGITS:
            issues.append(Issue("phone", f"'{resume.phone}' has too few digits"))
        elif digits not in text.digits:
            issues.append(Issue("phone", f"'{resume.phone}' is not in the resume text"))


def _dates(start: str | None, end: str | None, where: str, today: date, issues: list[Issue]):
    parsed = {}

    for field, value in (("start", start), ("end", end)):
        if value is None:
            continue

        match = MONTH.match(value)

        if match is None:
            issues.append(Issue(f"{where}.{field}", f"'{value}' is not in YYYY-MM format"))
            continue

        parsed[field] = (int(match[1]), int(match[2]))

        if parsed[field] > (today.year, today.month):
            issues.append(Issue(f"{where}.{field}", f"'{value}' is in the future"))

    if "start" in parsed and "end" in parsed and parsed["end"] < parsed["start"]:
        issues.append(Issue(f"{where}.end", f"'{end}' is before the start date '{start}'"))


class _Source:
    """The resume text in the forms used for matching."""

    def __init__(self, text: str) -> None:
        self.spaced = _collapse(text)
        self.compact = re.sub(r"[\W_]+", "", text.lower())
        self.digits = re.sub(r"\D", "", text)

    def contains(self, value: str) -> bool:
        """True if the value is in the text, ignoring case, spacing and punctuation."""
        compact = re.sub(r"[\W_]+", "", value.lower())

        return bool(compact) and (_collapse(value) in self.spaced or compact in self.compact)


def _collapse(text: str) -> str:
    return re.sub(r"\s+", " ", text.lower()).strip()
