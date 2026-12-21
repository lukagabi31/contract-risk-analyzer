"""The offline rule engine: clauses in, findings out, from the reader's side of the contract."""

from __future__ import annotations

import re
from dataclasses import dataclass

from . import parties as P
from .rules import BY_KEY, PAYER_ROLES, RULES, Rule
from .segment import split_sentences
from .types import SEVERITY_RANK, Clause, Document, Finding, Gap, Result

WEIGHTS = {"high": 0.30, "medium": 0.15, "low": 0.05}
GAP_WEIGHTS = {"high": 0.15, "medium": 0.08, "low": 0.03}


@dataclass
class Options:
    """Switches used by the ablation study in ``cra eval --ablation``."""

    direction: bool = True  # use the actor/party logic; off = flag every match whoever it is about
    excludes: bool = True  # use the exclusion patterns (mutual agreement, carve-outs, ...)


def _payer(parties: list[str]) -> str | None:
    for p in parties:
        if p in PAYER_ROLES:
            return p
    return None


def _actor_for(rule: Rule, trigger_mode: str, sentence: str, anchor: int, parties: list[str]) -> str | None:
    if trigger_mode == "none":
        return None
    if trigger_mode == "payer":
        return _payer(parties)
    who = P.actor(sentence, parties, anchor)
    if trigger_mode == "recipient":
        # "... belong to the Company": the party named after the anchor receives; the giver is the other one.
        after = P._party_pattern(parties).search(sentence, anchor)
        if not after:
            return None
        recipient = P.canonical(after.group(1), parties)
        others = [p for p in parties if p.lower() != recipient.lower()]
        return others[0] if len(others) == 1 else None
    if who is None and rule.default_actor == "payer":
        return _payer(parties)
    return who


def _decide(rule: Rule, side: str, flip: bool) -> str:
    """'risk', 'favourable' or 'skip' for a matched sentence."""
    risk_if = rule.risk_if
    if flip:
        risk_if = {"them": "you", "you": "them"}.get(risk_if, risk_if)
    if risk_if == "any":
        return "risk"
    if side == "mutual":
        return "risk" if rule.mutual_counts else "skip"
    if side == "unknown":
        return "risk"
    if side == ("them" if risk_if == "them" else "you"):
        return "risk"
    return "favourable"


def analyze_sentence(
    sentence: str,
    parties: list[str],
    party: str | None,
    clause_text: str = "",
    options: Options | None = None,
) -> list[tuple[Rule, str, Finding]]:
    """All rule hits in one sentence: (rule, 'risk' | 'favourable', finding)."""
    options = options or Options()
    out = []
    for rule in RULES:
        if options.excludes and rule.excludes and rule.excludes.search(sentence):
            continue
        if rule.requires and not rule.requires.search(sentence):
            continue
        for trigger in rule.triggers:
            m = trigger.pattern.search(sentence)
            if not m:
                continue
            anchor = m.start("a") if "a" in trigger.pattern.groupindex and m.group("a") else m.start()
            severity, params = rule.assess(sentence, clause_text or sentence) if rule.assess else ("medium", {})
            if severity is None:
                break
            who = _actor_for(rule, trigger.actor_mode, sentence, anchor, parties)
            side = P.side(who, party, parties) if options.direction else "unknown"
            verdict = _decide(rule, side, trigger.actor_mode == "flip")
            if verdict == "skip":
                break
            out.append(
                (
                    rule,
                    verdict,
                    Finding(
                        risk=rule.key,
                        severity=severity,
                        clause_id="",
                        clause_label="",
                        evidence=sentence[:400],
                        actor=None if who in {None, "mutual"} else who,
                        params=params,
                    ),
                )
            )
            break
    return out


def _clean_for_rules(text: str) -> str:
    # Defined-term quotes and list markers get in the way of the patterns.
    text = re.sub(r"^\s*\(?[a-z0-9ivx]{1,4}\)\s*", "", text, flags=re.M)
    return text


def analyze_clause(
    clause: Clause, parties: list[str], party: str | None, options: Options | None = None
) -> tuple[list[Finding], list[Finding]]:
    risks: dict[str, Finding] = {}
    good: dict[str, Finding] = {}
    for sentence in split_sentences(_clean_for_rules(clause.text)):
        for rule, verdict, finding in analyze_sentence(sentence, parties, party, clause.text, options):
            finding.clause_id, finding.clause_label, finding.page = clause.id, clause.label, clause.page
            bucket = risks if verdict == "risk" else good
            prev = bucket.get(rule.key)
            if prev is None or SEVERITY_RANK[finding.severity] > SEVERITY_RANK[prev.severity]:
                bucket[rule.key] = finding
    return list(risks.values()), [f for k, f in good.items() if k not in risks]


_TERMINATE = re.compile(
    r"\b(?:may|can|is entitled to|has the right to)\s+(?:\w+\s+){0,3}?(?:terminate|cancel|end|close)\b", re.I
)


def find_gaps(doc: Document, party: str | None) -> list[Gap]:
    text = doc.text
    gaps: list[Gap] = []
    if party:
        own_exit = False
        for clause in doc.clauses:
            for s in split_sentences(clause.text):
                m = _TERMINATE.search(s)
                if m and P.side(P.actor(s, doc.parties, m.start()), party, doc.parties) in {"you", "mutual"}:
                    own_exit = True
        if not own_exit:
            gaps.append(Gap("no_exit_for_you", "medium"))
        limited = False
        for clause in doc.clauses:
            for s in split_sentences(clause.text):
                m = re.search(
                    r"\bliab\w*\b[^.;]{0,120}\b(?:shall not exceed|limited to|not to exceed|in no event)"
                    r"|\bin no event\b",
                    s,
                    re.I,
                )
                if m and P.side(P.actor(s, doc.parties, m.start()), party, doc.parties) in {"you", "mutual"}:
                    limited = True
        if not limited:
            gaps.append(Gap("no_cap_for_you", "low"))
    if not re.search(r"governed by|governing law|laws of", text, re.I):
        gaps.append(Gap("no_governing_law", "low"))
    if not re.search(r"\bnotice\b", text, re.I):
        gaps.append(Gap("no_notice_clause", "low"))
    return gaps


def score(findings: list[Finding], gaps: list[Gap]) -> tuple[int, str]:
    """Risk index 0-100: 1 - product of (1 - weight) over the worst finding of each risk type, plus gaps."""
    worst: dict[str, str] = {}
    for f in findings:
        if f.risk not in worst or SEVERITY_RANK[f.severity] > SEVERITY_RANK[worst[f.risk]]:
            worst[f.risk] = f.severity
    keep = 1.0
    for sev in worst.values():
        keep *= 1 - WEIGHTS[sev]
    for g in gaps:
        keep *= 1 - GAP_WEIGHTS[g.severity]
    index = round(100 * (1 - keep))
    grade = "low" if index < 20 else "moderate" if index < 45 else "high" if index < 70 else "very high"
    return index, grade


def resolve_party(doc: Document, party: str | None) -> str | None:
    if party is None:
        return P.YOU if P.YOU in doc.parties else None
    for p in doc.parties:
        if p.lower() == party.lower():
            return p
    if party.lower() in {"you", "me", "i"}:
        return P.YOU
    if party not in doc.parties:
        doc.parties.append(party)
    return party


def analyze(doc: Document, party: str | None = None, options: Options | None = None) -> Result:
    if not doc.parties:
        doc.parties = P.detect_parties(doc.text)
    party = resolve_party(doc, party)
    findings: list[Finding] = []
    favourable: list[Finding] = []
    for clause in doc.clauses:
        risks, good = analyze_clause(clause, doc.parties, party, options)
        findings += risks
        favourable += good
    findings.sort(key=lambda f: (-SEVERITY_RANK[f.severity], [r.key for r in RULES].index(f.risk)))
    gaps = find_gaps(doc, party)
    index, grade = score(findings, gaps)
    return Result(doc, party, findings, favourable, gaps, index, grade)


def analyze_llm(doc: Document, llm, party: str | None = None) -> Result:
    """Same pipeline with an :class:`cra.llm.LLMEngine` deciding the findings for each clause."""
    if not doc.parties:
        doc.parties = P.detect_parties(doc.text)
    party = resolve_party(doc, party)
    findings: list[Finding] = []
    for clause in doc.clauses:
        findings += llm.analyze_clause(clause, doc.parties, party)
    findings.sort(key=lambda f: (-SEVERITY_RANK[f.severity], [r.key for r in RULES].index(f.risk)))
    gaps = find_gaps(doc, party)
    index, grade = score(findings, gaps)
    return Result(doc, party, findings, [], gaps, index, grade, engine=llm.name)


def labels_for_text(text: str, parties: list[str], party: str | None, options: Options | None = None) -> set[str]:
    """Risk keys found in a standalone clause (used by the evaluation)."""
    clause = Clause("c1", "", "", text)
    risks, _ = analyze_clause(clause, parties, party, options)
    return {f.risk for f in risks}


__all__ = ["analyze", "analyze_llm", "analyze_clause", "labels_for_text", "Options", "BY_KEY", "score", "find_gaps"]
