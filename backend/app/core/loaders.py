"""Read a resume file into plain text."""

from dataclasses import dataclass
from pathlib import Path

from pypdf import PdfReader
from pypdf.errors import PyPdfError

MAX_BYTES = 5 * 1024 * 1024
MAX_PAGES = 10
TEXT_SUFFIXES = {".txt", ".md"}


class LoadError(ValueError):
    """The file cannot be used. The message says why."""


@dataclass(frozen=True)
class LoadedDocument:
    text: str
    kind: str  # "pdf" or "text"
    pages: int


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

        text = "\n".join(page.extract_text() or "" for page in reader.pages)
    except PyPdfError as error:
        raise LoadError("PDF could not be read") from error

    return LoadedDocument(_require_text(text), "pdf", len(reader.pages))


def _require_text(text: str) -> str:
    text = text.strip()

    if not text:
        raise LoadError("No text found. A scanned resume needs OCR, which is not supported.")

    return text
