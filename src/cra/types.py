"""Data types shared by the pipeline."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field

SEVERITIES = ("low", "medium", "high")
SEVERITY_RANK = {s: i for i, s in enumerate(SEVERITIES)}


@dataclass
class Clause:
    """The smallest numbered unit of a contract (for example 7.2), with the heading it sits under."""

    id: str
    number: str
    heading: str
    text: str
    page: int | None = None

    @property
    def label(self) -> str:
        parts = [p for p in (self.number, self.heading) if p]
        return " ".join(parts) if parts else "Preamble"


@dataclass
class Document:
    title: str
    clauses: list[Clause]
    parties: list[str] = field(default_factory=list)
    source: str = ""
    pages: int = 1

    @property
    def text(self) -> str:
        return "\n".join(c.text for c in self.clauses)


@dataclass
class Finding:
    """One risk found in one clause."""

    risk: str
    severity: str
    clause_id: str
    clause_label: str
    evidence: str
    page: int | None = None
    actor: str | None = None
    params: dict = field(default_factory=dict)
    explanation: str = ""
    ask: str = ""
    source: str = "rules"

    def to_dict(self) -> dict:
        return asdict(self)


@dataclass
class Gap:
    """A protection the contract does not contain at all."""

    key: str
    severity: str
    explanation: str = ""


@dataclass
class Result:
    document: Document
    party: str | None
    findings: list[Finding]
    favourable: list[Finding]
    gaps: list[Gap]
    index: int
    grade: str
    engine: str = "rules"

    def to_dict(self) -> dict:
        return {
            "title": self.document.title,
            "source": self.document.source,
            "pages": self.document.pages,
            "clauses": len(self.document.clauses),
            "parties": self.document.parties,
            "party": self.party,
            "engine": self.engine,
            "risk_index": self.index,
            "grade": self.grade,
            "findings": [f.to_dict() for f in self.findings],
            "favourable": [f.to_dict() for f in self.favourable],
            "gaps": [asdict(g) for g in self.gaps],
            "disclaimer": "Automated review, not legal advice.",
        }
