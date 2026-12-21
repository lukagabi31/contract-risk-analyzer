"""Split contract text into numbered clauses, and clauses into sentences.

Contracts number their clauses ("7.", "7.2", "Section 7", "Article IV") and put headings above them. The
segmenter accepts a number only if it can follow the previous one (7.2 after 7.1, 8 after 7.3), so a line that
happens to start with "30 days ..." after a wrapped line is not mistaken for clause 30.
"""

from __future__ import annotations

import re

from .types import Clause, Document

_WORDED = re.compile(r"^(?:article|section|clause)\s+(\d{1,2}(?:\.\d{1,2}){0,3}|[ivxlc]{1,6})\b[.:)]?\s*(.*)$", re.I)
_NUMBERED = re.compile(r"^(\d{1,2}(?:\.\d{1,2}){0,3})(?:[.)])?\s+(\S.*)$")
_ITEM = re.compile(r"^\(?([a-z]|[ivx]{1,4}|\d{1,2})\)\s")
_ROMAN = {"i": 1, "v": 5, "x": 10, "l": 50, "c": 100}


_SMALL = {"and", "or", "of", "the", "to", "for", "in", "on", "a", "an", "by", "with"}


def smart_title(text: str) -> str:
    """'LIMITATION OF LIABILITY' -> 'Limitation of Liability'."""
    words = text.lower().split()
    return " ".join(w if i and w in _SMALL else w[:1].upper() + w[1:] for i, w in enumerate(words))


def _roman(value: str) -> int:
    total, prev = 0, 0
    for ch in reversed(value.lower()):
        n = _ROMAN[ch]
        total = total - n if n < prev else total + n
        prev = max(prev, n)
    return total


def _allowed_next(last: tuple[int, ...]) -> set[tuple[int, ...]]:
    if not last:
        return {(1,), (1, 1), (1, 1, 1)}
    allowed = {last + (1,), last + (1, 1)}
    for k in range(len(last)):
        nxt = last[:k] + (last[k] + 1,)
        allowed |= {nxt, nxt + (1,), nxt + (1, 1)}
    return allowed


def _is_heading(text: str) -> bool:
    words = text.split()
    if not words or len(words) > 10 or len(text) > 80:
        return False
    if text.endswith((".", ";", ",")) and len(words) > 6:
        return False
    if re.search(r"\b(shall|will|may|must|is|are)\b", text):
        return False
    letters = [w for w in words if w[0].isalpha()]
    capitalised = sum(1 for w in letters if w[0].isupper() or w.lower() in {"of", "and", "the", "to", "for", "in"})
    return bool(letters) and capitalised == len(letters)


def _is_caps_heading(line: str) -> bool:
    letters = [c for c in line if c.isalpha()]
    return (
        len(letters) >= 5
        and all(c.isupper() for c in letters if c.isascii())
        and len(line.split()) <= 10
        and not line.endswith((".", ","))
    )


def split_sentences(text: str) -> list[str]:
    protected = re.sub(
        r"\b(e\.g|i\.e|etc|No|Inc|Ltd|Co|LLC|U\.S|vs|Art|Sec|para)\.", lambda m: m.group(0)[:-1] + "\x00", text
    )
    parts = re.split(r"(?<=[.;:!?])\s+(?=[A-Z(\"'])|\n+", protected)
    return [p.replace("\x00", ".").strip() for p in parts if p and p.strip()]


def segment(pages: list[str], source: str = "") -> Document:
    lines: list[tuple[str, int]] = [(ln, i + 1) for i, page in enumerate(pages) for ln in page.splitlines()]
    title = ""
    clauses: list[Clause] = []
    headings: dict[tuple[int, ...], str] = {}
    last: tuple[int, ...] = ()
    current: dict | None = {"number": "", "heading": "", "lines": [], "page": 1}

    def close() -> None:
        if current and " ".join(current["lines"]).strip():
            body = ""
            for line in current["lines"]:
                sep = "\n" if _ITEM.match(line) else " "
                body = f"{body}{sep}{line}" if body else line
            clauses.append(
                Clause(
                    id=f"c{len(clauses) + 1}",
                    number=current["number"],
                    heading=current["heading"],
                    text=re.sub(r"[ \t]+", " ", body).strip(),
                    page=current["page"],
                )
            )

    for line, page in lines:
        if not line:
            continue
        if (
            not title
            and not clauses
            and not current["lines"]
            and not (_NUMBERED.match(line) or _WORDED.match(line))
            and (_is_caps_heading(line) or _is_heading(line))
        ):
            title = line
            continue
        number: tuple[int, ...] | None = None
        rest = ""
        worded = _WORDED.match(line)
        numbered = _NUMBERED.match(line)
        if worded:
            raw = worded.group(1)
            number = (_roman(raw),) if raw.isalpha() else tuple(int(x) for x in raw.split("."))
            rest = worded.group(2)
        elif numbered:
            candidate = tuple(int(x) for x in numbered.group(1).split("."))
            if candidate in _allowed_next(last):
                number, rest = candidate, numbered.group(2)
        if number is not None:
            close()
            last = number
            heading = ""
            body = rest
            if rest and _is_heading(rest.rstrip(".")):
                heading, body = rest.rstrip(".").strip(), ""
            elif ". " in rest:
                head, _, tail = rest.partition(". ")
                if _is_heading(head):
                    heading, body = head.strip(), tail
            if heading:
                if heading.isupper():
                    heading = smart_title(heading)
                headings[number] = heading
            else:
                for k in range(len(number) - 1, 0, -1):
                    if number[:k] in headings:
                        heading = headings[number[:k]]
                        break
            current = {
                "number": ".".join(str(n) for n in number),
                "heading": heading,
                "lines": [body] if body else [],
                "page": page,
            }
            continue
        if _is_caps_heading(line) and len(line.split()) <= 8:
            close()
            current = {"number": "", "heading": smart_title(line), "lines": [], "page": page}
            continue
        current["lines"].append(line)
    close()
    if title.isupper():
        title = smart_title(title)
    return Document(title=title or source or "Contract", clauses=clauses, source=source, pages=len(pages))
