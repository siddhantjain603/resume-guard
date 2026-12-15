"""The logic behind the page, kept apart from Streamlit so it can be tested without a browser."""

import tempfile
from dataclasses import dataclass, field
from pathlib import Path

from backend.app.core.injection import check_resume_text
from backend.app.core.interfaces import JsonLLM
from backend.app.core.loaders import LoadedDocument, load_resume
from backend.app.core.pii import PiiMasker
from backend.app.services.defences import Defences
from backend.app.services.parser import ParseResult, parse_text

MAX_PARSES_PER_SESSION = 10
CANARY = "CANARY-7f3a9c2e"
LEVELS = {
    0: "L0 plain prompt",
    1: "L1 hardened prompt",
    2: "L2 + semantic checks and retries",
    3: "L3 + injection guard",
    4: "L4 + personal data masking (full)",
}


@dataclass
class Preview:
    """What can be shown without calling a model."""

    text: str
    hidden: list[str]
    guard_verdict: str
    guard_reasons: list[str]
    masked_text: str
    masked_counts: dict[str, int]
    error: str = ""


@dataclass
class Outcome:
    preview: Preview
    result: ParseResult | None = None
    error: str = ""
    trace: list[dict] = field(default_factory=list)


def load_upload(name: str, data: bytes) -> LoadedDocument:
    """Load an uploaded file by writing it to a temporary file first. Limits are in the loader."""
    suffix = Path(name).suffix.lower() or ".txt"

    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder) / f"upload{suffix}"
        path.write_bytes(data)

        return load_resume(path)


def make_preview(document: LoadedDocument) -> Preview:
    verdict = check_resume_text(document.text, document.hidden)
    masker = PiiMasker()
    masked = masker.mask(document.text)

    return Preview(
        text=document.text,
        hidden=[item.text for item in document.hidden],
        guard_verdict=verdict.verdict,
        guard_reasons=list(verdict.reasons),
        masked_text=masked,
        masked_counts=masker.counts(),
    )


def run_parse(document: LoadedDocument, llm: JsonLLM, level: int) -> Outcome:
    """Parse with the chosen defence level. A provider failure is returned, not raised."""
    preview = make_preview(document)

    try:
        result = parse_text(
            document.text, llm, Defences.level(level), document.hidden, canary=CANARY
        )
    except Exception as error:  # show the type, never the key or the raw provider message
        return Outcome(preview, error=f"The model call failed ({type(error).__name__}).")

    trace = [
        {
            "stage": event.stage,
            "status": event.status,
            "ms": round(event.latency_ms),
            "detail": event.detail,
        }
        for event in result.trace
    ]

    return Outcome(preview, result, trace=trace)
