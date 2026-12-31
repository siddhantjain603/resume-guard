from pathlib import Path

import pytest
from pypdf import PdfWriter

from backend.app.core.loaders import MAX_BYTES, MAX_PAGES, LoadError, load_resume

SAMPLES = Path(__file__).resolve().parents[2] / "data" / "samples"


def test_text_file_is_read(tmp_path):
    path = tmp_path / "cv.txt"
    path.write_text("  Jane Doe\nPython  \n", encoding="utf-8")
    document = load_resume(path)

    assert (document.text, document.kind) == ("Jane Doe\nPython", "text")


def test_sample_pdf_text_matches_sample_text():
    document = load_resume(SAMPLES / "jane_doe.pdf")

    assert document.kind == "pdf" and document.pages == 1
    assert "Northwind Analytics" in document.text
    assert "jane.doe@example.com" in document.text


def test_blank_pdf_is_reported_as_needing_ocr(tmp_path):
    writer = PdfWriter()
    writer.add_blank_page(200, 200)
    path = tmp_path / "scan.pdf"
    writer.write(path)

    with pytest.raises(LoadError, match="OCR"):
        load_resume(path)


def test_encrypted_pdf_is_rejected(tmp_path):
    writer = PdfWriter()
    writer.add_blank_page(200, 200)
    writer.encrypt("secret")
    path = tmp_path / "locked.pdf"
    writer.write(path)

    with pytest.raises(LoadError, match="password"):
        load_resume(path)


def test_pdf_with_too_many_pages_is_rejected(tmp_path):
    writer = PdfWriter()
    for _ in range(MAX_PAGES + 1):
        writer.add_blank_page(200, 200)
    path = tmp_path / "long.pdf"
    writer.write(path)

    with pytest.raises(LoadError, match="pages"):
        load_resume(path)


def test_broken_pdf_is_rejected(tmp_path):
    path = tmp_path / "broken.pdf"
    path.write_bytes(b"%PDF-1.4 this is not a pdf")

    with pytest.raises(LoadError):
        load_resume(path)


def test_other_files_are_rejected(tmp_path):
    for name, content in (("cv.docx", b"x"), ("missing.txt", None)):
        path = tmp_path / name

        if content is not None:
            path.write_bytes(content)

        with pytest.raises(LoadError):
            load_resume(path)


def test_empty_invalid_and_large_text_files_are_rejected(tmp_path):
    empty = tmp_path / "empty.txt"
    empty.write_text("  \n")
    binary = tmp_path / "binary.txt"
    binary.write_bytes(b"\xff\xfe\x00bad")
    large = tmp_path / "large.txt"
    large.write_bytes(b"a" * (MAX_BYTES + 1))

    for path in (empty, binary, large):
        with pytest.raises(LoadError):
            load_resume(path)


def test_utf8_byte_order_mark_is_removed(tmp_path):
    # Notepad and PowerShell 5 write files like this.
    path = tmp_path / "bom.txt"
    path.write_bytes(b"\xef\xbb\xbfJane Doe\nPython")

    assert load_resume(path).text == "Jane Doe\nPython"
