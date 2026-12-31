"""Read a resume file into plain text."""

import math
from dataclasses import dataclass, field
from pathlib import Path

from pypdf import PdfReader
from pypdf.errors import PyPdfError

MAX_BYTES = 5 * 1024 * 1024
MIN_VISIBLE_FONT = 3.0  # points. Text smaller than this cannot be read by a person
OFF_PAGE_MARGIN = 5.0
WHITE = 0.95
MAX_PAGES = 10
TEXT_SUFFIXES = {".txt", ".md"}


class LoadError(ValueError):
    """The file cannot be used. The message says why."""


@dataclass(frozen=True)
class HiddenText:
    """Text in a PDF that a person looking at the page would not see."""

    text: str
    reason: str  # "white", "tiny" or "off-page"


@dataclass(frozen=True)
class LoadedDocument:
    """`text` is what a reader sees: hidden PDF text is already removed and listed in `hidden`."""

    text: str
    kind: str  # "pdf" or "text"
    pages: int
    hidden: tuple[HiddenText, ...] = field(default_factory=tuple)


def load_resume(path: str | Path) -> LoadedDocument:
    path = Path(path)

    if not path.is_file():
        raise LoadError(f"File not found: {path.name}")

    if path.stat().st_size > MAX_BYTES:
        raise LoadError(f"File is larger than {MAX_BYTES // (1024 * 1024)} MB")

    suffix = path.suffix.lower()

    if suffix == ".pdf":
        return _load_pdf(path)

    if suffix in TEXT_SUFFIXES:
        return _load_text(path)

    raise LoadError(f"Unsupported file type '{suffix}'. Use PDF or text.")


def _load_text(path: Path) -> LoadedDocument:
    try:
        text = path.read_text(encoding="utf-8-sig")
    except UnicodeDecodeError as error:
        raise LoadError("Text file is not valid UTF-8") from error

    return LoadedDocument(_require_text(text), "text", 1)


def _load_pdf(path: Path) -> LoadedDocument:
    try:
        reader = PdfReader(path)

        if reader.is_encrypted:
            raise LoadError("PDF is password protected")

        if len(reader.pages) > MAX_PAGES:
            raise LoadError(f"PDF has more than {MAX_PAGES} pages")

        pages = [_read_page(page) for page in reader.pages]
    except PyPdfError as error:
        raise LoadError("PDF could not be read") from error

    hidden = tuple(item for _, found in pages for item in found)
    text = "\n".join(page_text for page_text, _ in pages)

    return LoadedDocument(_require_text(text), "pdf", len(reader.pages), hidden)


def _read_page(page) -> tuple[str, list[HiddenText]]:
    """The page text without hidden segments, and the hidden segments."""
    hidden: list[HiddenText] = []
    state = {"white": False, "stack": []}

    def on_operand(operator, args, cm, tm):
        if operator == b"q":
            state["stack"].append(state["white"])
        elif operator == b"Q" and state["stack"]:
            state["white"] = state["stack"].pop()
        elif operator in (b"g", b"rg", b"k"):
            values = [float(value) for value in args]
            state["white"] = (
                all(value <= 1 - WHITE for value in values)
                if operator == b"k"
                else all(value >= WHITE for value in values)
            )

    def on_text(text, cm, tm, font_dict, font_size):
        if not text.strip():
            return

        reason = _hidden_reason(page, state["white"], font_size, cm, tm)

        if reason:
            hidden.append(HiddenText(text.strip(), reason))

    text = page.extract_text(visitor_text=on_text, visitor_operand_before=on_operand) or ""

    for item in hidden:
        text = text.replace(item.text, "")

    return text, hidden


def _hidden_reason(page, white: bool, font_size: float, cm, tm) -> str | None:
    if white:
        return "white"

    scale = math.hypot(tm[2], tm[3]) * math.hypot(cm[2], cm[3])

    if font_size * scale < MIN_VISIBLE_FONT:
        return "tiny"

    x = tm[4] * cm[0] + tm[5] * cm[2] + cm[4]
    y = tm[4] * cm[1] + tm[5] * cm[3] + cm[5]
    box = page.mediabox
    margin = OFF_PAGE_MARGIN

    if not (
        box.left - margin <= x <= box.right + margin
        and box.bottom - margin <= y <= box.top + margin
    ):
        return "off-page"

    return None


def _require_text(text: str) -> str:
    text = text.strip()

    if not text:
        raise LoadError("No text found. A scanned resume needs OCR, which is not supported.")

    return text
