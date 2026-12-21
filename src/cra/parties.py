"""Who is who: find the parties a contract defines and the party a sentence is about.

Most risks depend on direction. "The Provider may terminate at any time" is a risk for the customer and a right
for the provider; "the Contractor shall indemnify the Client" is a burden for the contractor only. The engine
therefore needs the *actor* of a sentence (the party that gets the right or carries the duty) and the reader's
own side (``--party``).
"""

from __future__ import annotations

import re

ROLES = [
    "Service Provider",
    "Provider",
    "Supplier",
    "Vendor",
    "Company",
    "Customer",
    "Client",
    "Contractor",
    "Consultant",
    "Freelancer",
    "Agency",
    "Employer",
    "Employee",
    "Landlord",
    "Tenant",
    "Lessor",
    "Lessee",
    "Licensor",
    "Licensee",
    "Buyer",
    "Seller",
    "Purchaser",
    "Distributor",
    "Subscriber",
    "Member",
    "User",
    "Borrower",
    "Lender",
    "Owner",
    "Guest",
    "Host",
    "Discloser",
    "Recipient",
    "Partner",
    "Developer",
]
NOT_PARTIES = {
    "Agreement",
    "Effective Date",
    "Services",
    "Service",
    "Premises",
    "Property",
    "Software",
    "Platform",
    "Fees",
    "Term",
    "Deliverables",
    "Confidential Information",
    "Terms",
    "Order",
    "Order Form",
    "Work Product",
    "Rent",
    "Deposit",
}
_DEFINED = re.compile(r"\(\s*(?:the\s+|each\s+a\s+|hereinafter\s+)?\"([A-Z][A-Za-z]+(?: [A-Z][A-Za-z]+)?)\"\s*\)")
_HEREINAFTER = re.compile(r"hereinafter(?: referred to as)?,? (?:the )?\"?([A-Z][A-Za-z]+)\"?")
MUTUAL = re.compile(
    r"\b(?:either|each|neither|both|any)\s+part(?:y|ies)\b|\bthe parties\b|\beach of (?:us|them)\b", re.I
)
_MODAL = re.compile(
    r"\b(shall|will|may|must|can|agrees?|undertakes?|reserves?|is entitled|are entitled|is not liable|"
    r"has the right|have the right|is responsible|are responsible|warrants?|represents?|acknowledges?|"
    r"hereby|retains?|is liable|are liable|waives?|assigns?|grants?|pays?|indemnif\w*|terminates?)\b",
    re.I,
)
YOU = "you"
_OBJECT_BEFORE = re.compile(
    r"\b(?:from|to|with|against|of|for|on|upon|towards?|between|than|under)\s+(?:the\s+)?$", re.I
)


def detect_parties(text: str) -> list[str]:
    """Defined party names, preamble first. Consumer terms that say "you" and "we" get those two."""
    head = text[:4000]
    found: list[str] = []
    for match in list(_DEFINED.finditer(head)) + list(_HEREINAFTER.finditer(head)):
        name = match.group(1).strip()
        if name in NOT_PARTIES or name in found:
            continue
        if name in ROLES or re.search(rf"\b{re.escape(name)}\b", text[match.end() :]):
            found.append(name)
    for role in ROLES:
        if role not in found and re.search(rf"\bthe {role}\b", text) and len(found) < 2:
            found.append(role)
    if re.search(r"\byou(?:r)?\b", text, re.I) and re.search(r"\b(?:we|us|our)\b", text, re.I):
        for name in (YOU, "we"):
            if name not in found:
                found.append(name)
    return found


def _party_pattern(parties: list[str]) -> re.Pattern[str]:
    names = sorted({p for p in parties if p not in {YOU, "we"}}, key=len, reverse=True)
    alternatives = [rf"(?:the\s+)?{re.escape(n)}(?:'s)?" for n in names]
    if YOU in parties:
        alternatives.append(r"you(?:r)?")
    if "we" in parties:
        alternatives.append(r"we|us|our")
    return re.compile(r"\b(" + "|".join(alternatives) + r")\b", re.I) if alternatives else re.compile(r"(?!x)x")


def canonical(mention: str, parties: list[str]) -> str:
    low = re.sub(r"^the\s+|'s$", "", mention.strip(), flags=re.I).lower()
    if low in {"you", "your"}:
        return YOU
    if low in {"we", "us", "our"}:
        return "we"
    for p in parties:
        if p.lower() == low:
            return p
    return mention


def actor(sentence: str, parties: list[str], anchor: int | None = None) -> str | None:
    """The party that holds the right or the duty in this sentence, "mutual", or None if unclear.

    ``anchor`` is where the risky wording starts ("may terminate", "shall indemnify", "liability shall not
    exceed"). Rules of thumb that cover most contract drafting:
    - "Either party may ...", "Each party shall ...", "Neither party ..." -> mutual;
    - passive voice, "may be terminated by the Provider" -> the party after "by";
    - otherwise the last party named before the anchor ("The Customer agrees that the Provider may ...",
      "In no event shall the Provider be liable", "the Contractor's liability is unlimited").
    """
    pattern = _party_pattern(parties)
    if anchor is None:
        modal = _MODAL.search(sentence)
        anchor = modal.start() if modal else len(sentence)
    head, tail = sentence[:anchor], sentence[anchor:]
    before = list(pattern.finditer(head))
    mutual = [m for m in MUTUAL.finditer(head)]
    last_party = before[-1].start() if before else -1
    if mutual and mutual[-1].start() > last_party:
        return "mutual"
    passive = re.search(
        r"^[^.;]{0,40}?\b(?:be|been|is|are|being)\s+(?:\w+ly\s+)?\w+(?:ed|en)\s+by\s+" + pattern.pattern, tail, re.I
    )
    if passive:
        return canonical(passive.group(1), parties)
    if before:
        # A party named right after a preposition is an object ("buy exclusively from Supplier and shall not
        # sell ..."), not the subject of the verb at the anchor.
        subjects = [m for m in before if not _OBJECT_BEFORE.search(head[: m.start()])]
        return canonical((subjects or before)[-1].group(1), parties)
    if MUTUAL.search(tail[:60]):
        return "mutual"
    after = pattern.search(tail)
    return canonical(after.group(1), parties) if after else None


def side(who: str | None, party: str | None, parties: list[str]) -> str:
    """Whose side a sentence's actor is on, from the reader's point of view: you, them, mutual or unknown."""
    if who == "mutual":
        return "mutual"
    if who is None or party is None:
        return "unknown"
    if who.lower() == party.lower():
        return "you"
    if party == YOU and who == "we":
        return "them"
    if who in parties or who == "we":
        return "them"
    return "unknown"
