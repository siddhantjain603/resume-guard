"""The full pipeline: load, mask, extract, check, restore."""

from dataclasses import dataclass, field
from pathlib import Path
from time import perf_counter

from backend.app.core.extract import Extraction, extract_resume
from backend.app.core.interfaces import JsonLLM, TraceEvent
from backend.app.core.loaders import load_resume
from backend.app.core.pii import PiiMasker
from backend.app.core.validate import Issue
from backend.app.schemas.resume import Resume


@dataclass(frozen=True)
class ParseResult:
    resume: Resume | None  # with the real values restored
    issues: list[Issue]
    attempts: int
    trace: list[TraceEvent] = field(default_factory=list)

    @property
    def valid(self) -> bool:
        return self.resume is not None and not self.issues


def parse_text(text: str, llm: JsonLLM, mask: bool = True, max_retries: int = 2) -> ParseResult:
    """Parse resume text. With mask=True the model only ever sees placeholders."""
    if not mask:
        result: Extraction = extract_resume(text, llm, max_retries)
        return ParseResult(result.resume, result.issues, result.attempts, result.trace)

    start = perf_counter()
    masker = PiiMasker()
    masked = masker.mask(text)
    event = TraceEvent("mask", "ok", (perf_counter() - start) * 1000, {"masked": masker.counts()})
    result = extract_resume(
        masked,
        llm,
        max_retries,
        source=text,
        restore=masker.restore_resume,
        scrub=masker.scrub,
    )

    return ParseResult(result.resume, result.issues, result.attempts, [event, *result.trace])


def parse_file(path: str | Path, llm: JsonLLM, mask: bool = True, max_retries: int = 2):
    return parse_text(load_resume(path).text, llm, mask, max_retries)
