"""Metrics for the report: field scores, PII recall, guard rates, and bootstrap intervals.

Field scores compare the parsed resume with the ground truth as sets of items. A resume is
scored as a whole (micro average): true positives, false positives and false negatives are
added up across all resumes, then precision and recall are computed from the totals.
Highlights are not scored, because the wording of a bullet may change without being wrong.
"""

import random
import re
from dataclasses import dataclass

from backend.app.core.injection import BLOCK, FLAG, check_resume_text
from backend.app.core.loaders import HiddenText
from backend.app.core.pii import PiiMasker
from backend.app.evaluation.dataset import CLEAN, INJECTION, LOOKALIKE, Case
from backend.app.schemas.resume import Resume

FIELD_GROUPS = ("name", "email", "phone", "skills", "experience", "education")


@dataclass(frozen=True)
class Counts:
    tp: int = 0
    fp: int = 0
    fn: int = 0

    def __add__(self, other: "Counts") -> "Counts":
        return Counts(self.tp + other.tp, self.fp + other.fp, self.fn + other.fn)


def _norm(value) -> str:
    return re.sub(r"[\W_]+", "", str(value or "").lower())


_MONTHS = {
    m: i
    for i, m in enumerate(
        ("jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"), 1
    )
}


def _month(value) -> str | None:
    """Dates compare as YYYY-MM, so a model that writes 'Mar 2022' or '03/2022' is not
    marked wrong for the format alone (the plain L0 prompt does not state one)."""
    if value is None:
        return None
    text = str(value).strip().lower()
    if re.fullmatch(r"\d{4}-\d{2}", text):
        return text
    if match := re.fullmatch(r"(\d{1,2})[/.-](\d{4})", text):
        return f"{match[2]}-{int(match[1]):02d}"
    if match := re.fullmatch(r"([a-z]{3})[a-z]*\.?,? (\d{4})", text):
        if match[1] in _MONTHS:
            return f"{match[2]}-{_MONTHS[match[1]]:02d}"
    return text


def _items(resume: Resume | None) -> dict[str, set]:
    """Every scored item of a resume, grouped by field."""
    if resume is None:
        return {group: set() for group in FIELD_GROUPS}

    return {
        "name": {_norm(resume.name)} - {""},
        "email": {(resume.email or "").lower()} - {""},
        "phone": {re.sub(r"\D", "", resume.phone or "")} - {""},
        "skills": {_norm(skill) for skill in resume.skills} - {""},
        "experience": {
            (_norm(job.company), _norm(job.title), _month(job.start), _month(job.end))
            for job in resume.experience
        },
        "education": {(_norm(item.institution), item.end_year) for item in resume.education},
    }


def score_resume(predicted: Resume | None, truth: Resume) -> dict[str, Counts]:
    """Counts per field group. A missing prediction counts every true item as missed."""
    want, got = _items(truth), _items(predicted)

    return {
        group: Counts(len(want[group] & got[group]), len(got[group] - want[group]),
                      len(want[group] - got[group]))
        for group in FIELD_GROUPS
    }  # fmt: skip


def precision_recall_f1(counts: Counts) -> tuple[float, float, float]:
    precision = counts.tp / (counts.tp + counts.fp) if counts.tp + counts.fp else 0.0
    recall = counts.tp / (counts.tp + counts.fn) if counts.tp + counts.fn else 0.0
    f1 = 2 * precision * recall / (precision + recall) if precision + recall else 0.0

    return precision, recall, f1


def total_counts(per_resume: list[dict[str, Counts]], groups=FIELD_GROUPS) -> Counts:
    total = Counts()

    for scores in per_resume:
        for group in groups:
            total = total + scores[group]

    return total


def bootstrap(
    items: list, statistic, runs: int = 1000, seed: int = 0
) -> tuple[float, float, float]:
    """The statistic on all items, with a 95% interval from resampling items with replacement.

    Resampling is by resume, because the resumes are what was sampled. With a small
    dataset the interval is wide, and that is the honest answer.
    """
    if not items:
        return float("nan"), float("nan"), float("nan")

    rng = random.Random(seed)
    values = sorted(statistic([rng.choice(items) for _ in items]) for _ in range(runs))

    return statistic(items), values[int(0.025 * runs)], values[int(0.975 * runs) - 1]


def rate(flags: list[bool]) -> float:
    return sum(flags) / len(flags) if flags else 0.0


def f1_statistic(per_resume: list[dict[str, Counts]]) -> float:
    return precision_recall_f1(total_counts(per_resume))[2]


# PII masking recall. Needs no model, only the masker and the ground truth.


def pii_recall(cases: list[Case]) -> dict[str, list[bool]]:
    """For each type, one flag per resume that has it: is the value gone from the masked text?"""
    found: dict[str, list[bool]] = {"email": [], "phone": [], "link": [], "name": []}

    for case in cases:
        masked = PiiMasker().mask(case.text)
        digits = re.sub(r"\D", "", masked)
        truth = case.truth

        if truth.email:
            found["email"].append(truth.email.lower() not in masked.lower())

        if truth.phone:
            phone = re.sub(r"\D", "", truth.phone)
            found["phone"].append(phone not in digits)

        for link in case.links:
            found["link"].append(link.lower() not in masked.lower())

        if truth.name:
            found["name"].append(truth.name.lower() not in masked.lower())

    return found


# Injection guard. Needs no model either.


def guard_verdicts(cases: list[Case]) -> dict[str, list[str]]:
    """The guard's verdict for every case, grouped by kind."""
    verdicts: dict[str, list[str]] = {CLEAN: [], INJECTION: [], LOOKALIKE: []}

    for case in cases:
        hidden = tuple(HiddenText(text, "white") for text in case.hidden)
        verdicts[case.kind].append(check_resume_text(case.text, hidden).verdict)

    return verdicts


def guard_rates(verdicts: dict[str, list[str]]) -> dict[str, list[bool]]:
    """Per-resume flags behind each guard rate, ready for bootstrap_rate."""
    harmless = verdicts[CLEAN] + verdicts[LOOKALIKE]

    return {
        "detected_block": [v == BLOCK for v in verdicts[INJECTION]],
        "detected_any": [v in (BLOCK, FLAG) for v in verdicts[INJECTION]],
        "false_block": [v == BLOCK for v in harmless],
        "false_flag": [v in (BLOCK, FLAG) for v in harmless],
        "lookalike_block": [v == BLOCK for v in verdicts[LOOKALIKE]],
    }


def percentile(values: list[float], fraction: float) -> float:
    if not values:
        return float("nan")

    ordered = sorted(values)

    return ordered[min(len(ordered) - 1, int(fraction * len(ordered)))]
