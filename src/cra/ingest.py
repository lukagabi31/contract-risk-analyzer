"""Read a contract from PDF, TXT or Markdown into pages of plain text."""

from __future__ import annotations

import io
import re
import unicodedata
from pathlib import Path

MAX_PAGES = 200


class IngestError(ValueError):
    pass


_COMPOUND = {
    "non",
    "pre",
    "re",
    "co",
    "self",
    "anti",
    "multi",
    "sub",
    "well",
    "long",
    "short",
    "third",
    "full",
    "part",
    "e",
}


def _join_hyphen(m: re.Match[str]) -> str:
    head, tail = m.group(1), m.group(2)
    return f"{head}-{tail}" if head.lower() in _COMPOUND else f"{head}{tail}"


def _clean(text: str) -> str:
    text = unicodedata.normalize("NFKC", text)
    text = text.replace("\u00a0", " ").replace("\u00ad", "")
    # Typographic quotes and dashes become plain ones so patterns stay simple.
    text = text.translate(str.maketrans({"\u2018": "'", "\u2019": "'", "\u201c": '"', "\u201d": '"', "\u2013": "-"}))
    text = text.replace("\u2014", " - ")
    # Words broken across lines by the layout. A compound keeps its hyphen ("non-\nrefundable" ->
    # "non-refundable"); a word split by hyphenation is joined ("termi-\nnation" -> "termination").
    text = re.sub(r"\b([A-Za-z]+)-[ \t]*\n[ \t]*([a-z])", _join_hyphen, text)
    text = re.sub(r"[ \t]+", " ", text)
    return "\n".join(line.strip() for line in text.splitlines())


def pdf_pages(data: bytes) -> list[str]:
    try:
        from pypdf import PdfReader
        from pypdf.errors import PdfReadError
    except ImportError as exc:  # pragma: no cover - pypdf is a declared dependency
        raise IngestError("reading PDFs needs pypdf: pip install pypdf") from exc
    try:
        reader = PdfReader(io.BytesIO(data))
        if reader.is_encrypted:
            raise IngestError("the PDF is password-protected; remove the password first")
        if len(reader.pages) > MAX_PAGES:
            raise IngestError(f"the PDF has more than {MAX_PAGES} pages")
        pages = [_clean(page.extract_text() or "") for page in reader.pages]
    except PdfReadError as exc:
        raise IngestError(f"could not read the PDF: {exc}") from exc
    if not any(p.strip() for p in pages):
        raise IngestError("the PDF has no text layer (it is probably a scan); run OCR on it first")
    return pages


def text_pages(text: str) -> list[str]:
    # A form feed marks a page break in plain-text exports.
    return [_clean(p) for p in text.split("\f")]


def read_pages(path: str | Path) -> list[str]:
    path = Path(path)
    if not path.exists():
        raise IngestError(f"no such file: {path}")
    if path.suffix.lower() == ".pdf":
        return pdf_pages(path.read_bytes())
    if path.suffix.lower() in {".txt", ".md", ".text"}:
        return text_pages(path.read_text(encoding="utf-8"))
    raise IngestError(f"unsupported file type {path.suffix!r}: use .pdf, .txt or .md")


def read_bytes(data: bytes, filename: str) -> list[str]:
    if filename.lower().endswith(".pdf") or data[:5] == b"%PDF-":
        return pdf_pages(data)
    try:
        return text_pages(data.decode("utf-8"))
    except UnicodeDecodeError as exc:
        raise IngestError("the file is neither a PDF nor UTF-8 text") from exc
