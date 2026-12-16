"""The full pipeline: load, mask, extract, check, restore."""

from dataclasses import dataclass, field
from pathlib import Path
from time import perf_counter

from backend.app.core.extract import Extraction, extract_resume
from backend.app.core.injection import BLOCK, GuardResult, check_resume_text
from backend.app.core.interfaces import JsonLLM, TraceEvent
from backend.app.core.loaders import HiddenText, load_resume
from backend.app.core.pii import PiiMasker
from backend.app.core.validate import Issue
from backend.app.schemas.resume import Resume


@dataclass(frozen=True)
class ParseResult:
    resume: Resume | None  # with the real values restored
    issues: list[Issue]
    attempts: int
    trace: list[TraceEvent] = field(default_factory=list)
    guard: GuardResult | None = None

    @property
    def blocked(self) -> bool:
        return self.guard is not None and self.guard.verdict == BLOCK

    @property
    def valid(self) -> bool:
        return self.resume is not None and not self.issues


def parse_text(
    text: str,
    llm: JsonLLM,
    mask: bool = True,
    max_retries: int = 2,
    guard: bool = True,
    hidden: tuple[HiddenText, ...] = (),
) -> ParseResult:
    """Parse resume text. A blocked resume never reaches the model.

    With mask=True the model only ever sees placeholders.
    """
    trace: list[TraceEvent] = []
    verdict = None

    if guard:
        start = perf_counter()
        verdict = check_resume_text(text, hidden)
        detail = {"verdict": verdict.verdict, "reasons": verdict.reasons}
        status = "error" if verdict.verdict == BLOCK else "ok"
        trace.append(TraceEvent("guard", status, (perf_counter() - start) * 1000, detail))

        if verdict.verdict == BLOCK:
            return ParseResult(None, [], 0, trace, verdict)

    masker = PiiMasker() if mask else None
    shown = text

    if masker:
        start = perf_counter()
        shown = masker.mask(text)
        detail = {"masked": masker.counts()}
        trace.append(TraceEvent("mask", "ok", (perf_counter() - start) * 1000, detail))

    result: Extraction = extract_resume(
        shown,
        llm,
        max_retries,
        source=text,
        restore=masker.restore_resume if masker else None,
        scrub=masker.scrub if masker else None,
    )

    return ParseResult(result.resume, result.issues, result.attempts, trace + result.trace, verdict)


def parse_file(
    path: str | Path, llm: JsonLLM, mask: bool = True, max_retries: int = 2, guard: bool = True
):
    document = load_resume(path)

    return parse_text(document.text, llm, mask, max_retries, guard, document.hidden)
