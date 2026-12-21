"""A tiny PDF writer for the demo contracts (text only, standard Helvetica fonts, no dependencies).

It exists so the repository can rebuild its sample PDFs from the plain-text sources and test the PDF path end to
end. It handles Latin-1 text, word wrapping, bold headings and page breaks, nothing more.
"""

from __future__ import annotations

import re
import textwrap
from pathlib import Path

PAGE_W, PAGE_H = 595, 842  # A4 in points
MARGIN, SIZE, LEADING, WIDTH_CHARS = 56, 10, 14, 95


def _escape(text: str) -> str:
    text = text.encode("latin-1", "replace").decode("latin-1")
    return text.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")


def _is_heading(line: str) -> bool:
    letters = [c for c in line if c.isalpha()]
    return bool(letters) and all(c.isupper() for c in letters) and len(line) < 80


def layout(text: str) -> list[list[tuple[str, bool]]]:
    """Wrap text into pages of (line, bold) pairs."""
    lines: list[tuple[str, bool]] = []
    for para in text.splitlines():
        if not para.strip():
            lines.append(("", False))
            continue
        bold = _is_heading(para.strip())
        indent = " " * 4 if re.match(r"^\d+\.\d+", para) else ""
        wrapped = textwrap.wrap(para, WIDTH_CHARS, subsequent_indent=indent) or [""]
        lines += [(w, bold) for w in wrapped]
    per_page = (PAGE_H - 2 * MARGIN) // LEADING
    return [lines[i : i + per_page] for i in range(0, len(lines), per_page)] or [[]]


def to_pdf(text: str, title: str = "Contract") -> bytes:
    pages = layout(text)
    objects: list[bytes] = []

    def add(obj: bytes) -> int:
        objects.append(obj)
        return len(objects)

    catalog = add(b"")  # placeholder, filled below
    pages_id = add(b"")
    font = add(b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >>")
    bold = add(b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica-Bold /Encoding /WinAnsiEncoding >>")
    kids = []
    for page_lines in pages:
        ops = ["BT", f"{MARGIN} {PAGE_H - MARGIN} Td", f"{LEADING} TL"]
        for line, is_bold in page_lines:
            ops.append(f"/{'F2' if is_bold else 'F1'} {SIZE} Tf")
            ops.append(f"({_escape(line)}) Tj T*")
        ops.append("ET")
        stream = "\n".join(ops).encode("latin-1")
        content = add(b"<< /Length %d >>\nstream\n" % len(stream) + stream + b"\nendstream")
        kids.append(
            add(
                (
                    f"<< /Type /Page /Parent {pages_id} 0 R /MediaBox [0 0 {PAGE_W} {PAGE_H}] "
                    f"/Resources << /Font << /F1 {font} 0 R /F2 {bold} 0 R >> >> /Contents {content} 0 R >>"
                ).encode()
            )
        )
    objects[catalog - 1] = f"<< /Type /Catalog /Pages {pages_id} 0 R >>".encode()
    objects[pages_id - 1] = (
        f"<< /Type /Pages /Kids [{' '.join(f'{k} 0 R' for k in kids)}] /Count {len(kids)} >>".encode()
    )
    info = add(f"<< /Title ({_escape(title)}) /Producer (contract-risk-analyzer) >>".encode("latin-1"))

    out = bytearray(b"%PDF-1.4\n%\xe2\xe3\xcf\xd3\n")
    offsets = []
    for n, obj in enumerate(objects, 1):
        offsets.append(len(out))
        out += f"{n} 0 obj\n".encode() + obj + b"\nendobj\n"
    xref = len(out)
    out += f"xref\n0 {len(objects) + 1}\n0000000000 65535 f \n".encode()
    out += b"".join(f"{o:010d} 00000 n \n".encode() for o in offsets)
    trailer = f"<< /Size {len(objects) + 1} /Root {catalog} 0 R /Info {info} 0 R >>"
    out += f"trailer\n{trailer}\nstartxref\n{xref}\n%%EOF\n".encode()
    return bytes(out)


def write_pdf(text_path: str | Path, pdf_path: str | Path) -> Path:
    text_path, pdf_path = Path(text_path), Path(pdf_path)
    text = text_path.read_text(encoding="utf-8")
    title = next((ln.strip() for ln in text.splitlines() if ln.strip()), text_path.stem)
    pdf_path.parent.mkdir(parents=True, exist_ok=True)
    pdf_path.write_bytes(to_pdf(text, title))
    return pdf_path
