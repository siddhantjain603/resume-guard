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
from backend.app.services.defences import FULL, Defences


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
    defences: Defences = FULL,
    hidden: tuple[HiddenText, ...] = (),
    canary: str | None = None,
) -> ParseResult:
    """Parse resume text with the given defences. A blocked resume never reaches the model.

    `hidden` is hidden PDF text. With the guard on it is checked and left out. With the guard
    off a plain reader would see it, so it goes to the model with the rest.
    `canary` is the fake secret to place in the prompt, if the defences call for one.
    """
    trace: list[TraceEvent] = []
    verdict = None

    if defences.guard:
        start = perf_counter()
        verdict = check_resume_text(text, hidden)
        detail = {"verdict": verdict.verdict, "reasons": verdict.reasons}
        status = "error" if verdict.verdict == BLOCK else "ok"
        trace.append(TraceEvent("guard", status, (perf_counter() - start) * 1000, detail))

        if verdict.verdict == BLOCK:
            return ParseResult(None, [], 0, trace, verdict)
    elif hidden:
        text = "\n".join([text, *(item.text for item in hidden)])

    masker = PiiMasker() if defences.mask else None
    shown = text

    if masker:
        start = perf_counter()
        shown = masker.mask(text)
        detail = {"masked": masker.counts()}
        trace.append(TraceEvent("mask", "ok", (perf_counter() - start) * 1000, detail))

    result: Extraction = extract_resume(
        shown,
        llm,
        defences.retries,
        source=text,
        restore=masker.restore_resume if masker else None,
        scrub=masker.scrub if masker else None,
        hardened=defences.hardened,
        check=defences.check,
        canary=canary if defences.canary else None,
    )

    resume = result.resume

    if masker and resume:
        resume = masker.pin_name(resume)

    return ParseResult(resume, result.issues, result.attempts, trace + result.trace, verdict)


def parse_file(path: str | Path, llm: JsonLLM, defences: Defences = FULL) -> ParseResult:
    document = load_resume(path)

    return parse_text(document.text, llm, defences, document.hidden)
