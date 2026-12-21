"""Pull the numbers a risk depends on out of a clause: periods, notice, percentages, amounts, places."""

from __future__ import annotations

import re

WORDS = {
    "one": 1,
    "two": 2,
    "three": 3,
    "four": 4,
    "five": 5,
    "six": 6,
    "seven": 7,
    "eight": 8,
    "nine": 9,
    "ten": 10,
    "eleven": 11,
    "twelve": 12,
    "fourteen": 14,
    "eighteen": 18,
    "twenty-one": 21,
    "thirty-six": 36,
    "forty": 40,
    "fifty": 50,
    "seventy-five": 75,
    "one hundred and twenty": 120,
    "one hundred twenty": 120,
    "one hundred and eighty": 180,
    "one hundred eighty": 180,
    "fifteen": 15,
    "twenty": 20,
    "twenty-four": 24,
    "thirty": 30,
    "forty-five": 45,
    "sixty": 60,
    "ninety": 90,
    "a": 1,
    "an": 1,
}
UNIT_DAYS = {"day": 1, "business day": 1.4, "week": 7, "month": 30, "year": 365, "calendar day": 1}
_NUM = r"\b(\d+(?:\.\d+)?|" + "|".join(sorted(WORDS, key=len, reverse=True)) + r")"
DURATION = re.compile(
    _NUM + r"(?:\s*\(\d+\))?[\s-]+(calendar day|business day|day|week|month|year)s?\b",
    re.I,
)
PERCENT = re.compile(r"(\d+(?:\.\d+)?)\s*(?:%|per\s*cent|percent)", re.I)
PERIOD = re.compile(
    r"\b(?:per|a|each|every|for each|for every)\s+(?:calendar\s+|business\s+)?(day|week|month|annum|year)\b|"
    r"\b(daily|weekly|monthly|annually|yearly)\b(?!\s+(?:rent|fees?|payments?|amounts?|charges?|instal\w*|subscription))",
    re.I,
)
MONEY = re.compile(
    r"(?:(USD|EUR|GBP|GEL|US\$|\$|€|£|₾)\s?(\d[\d,]*(?:\.\d+)?))|(?:(\d[\d,]*(?:\.\d+)?)\s?(USD|EUR|GBP|GEL|dollars|euros|lari))",
    re.I,
)
PLACE = re.compile(
    r"\b(?:courts?|tribunals?|laws?|arbitration|seated|venue)\b[^.;]{0,40}?\b(?:of|in|at)\s+(?:the\s+)?"
    r"((?:State of |Republic of |Commonwealth of )?[A-Z][a-zA-Z]+(?:[ ,]+[A-Z][a-zA-Z]+){0,2})"
)
WORLDWIDE = re.compile(r"\b(worldwide|anywhere in the world|globally|throughout the world|any country)\b", re.I)
_PERIOD_DAYS = {"day": 1, "daily": 1, "week": 7, "weekly": 7, "month": 30, "monthly": 30}


def _num(token: str) -> float:
    token = token.lower()
    return float(WORDS[token]) if token in WORDS else float(token)


def durations(text: str) -> list[tuple[float, str, float]]:
    """(amount, unit, days) for every period mentioned, in order."""
    out = []
    for m in DURATION.finditer(text):
        amount, unit = _num(m.group(1)), m.group(2).lower()
        out.append((amount, unit, amount * UNIT_DAYS[unit]))
    return out


_NOTICE_AFTER = re.compile(
    r"^(?:'s|s'|')?\s*(?:(?:prior|written|advance|calendar|business|clear|of|the)\s+){0,3}"
    r"(?:notice|before|prior\b|in advance|preceding|ahead)",
    re.I,
)
_NOTICE_BEFORE = re.compile(
    r"(?:at least|no later than|not less than|upon|on|giving|with|by giving|minimum of)\s*$", re.I
)


def notice_days(text: str) -> float | None:
    """Days of notice the clause asks for, e.g. 'at least ninety (90) days before the end of the term'."""
    for m in DURATION.finditer(text):
        after = text[m.end() : m.end() + 30]
        before = text[max(0, m.start() - 25) : m.start()]
        if _NOTICE_AFTER.search(after) or (
            _NOTICE_BEFORE.search(before) and "notice" in text[m.end() : m.end() + 40].lower()
        ):
            return _num(m.group(1)) * UNIT_DAYS[m.group(2).lower()]
    return None


def longest_days(text: str) -> float | None:
    found = durations(text)
    return max(d for _, _, d in found) if found else None


def rate(text: str) -> tuple[float, str, float] | None:
    """(percent, period, annualised percent) for a late fee or penalty, if the clause gives one."""
    pm = PERCENT.search(text)
    if not pm:
        return None
    value = float(pm.group(1))
    per = PERIOD.search(text[pm.end() : pm.end() + 60]) or PERIOD.search(text)
    period = (per.group(1) or per.group(2)).lower() if per else "once"
    if period in {"annum", "year", "annually", "yearly"}:
        return value, "year", value
    days = _PERIOD_DAYS.get(period)
    annual = value * 365 / days if days else value
    return value, period, round(annual, 1)


def money(text: str) -> list[tuple[str, float]]:
    out = []
    for m in MONEY.finditer(text):
        cur = m.group(1) or m.group(4)
        amount = m.group(2) or m.group(3)
        out.append((cur, float(amount.replace(",", ""))))
    return out


_COURT = re.compile(
    r"\b(?:courts?|tribunals?|arbitration|seated|venue)\b[^.;]{0,40}?\b(?:of|in|at)\s+(?:the\s+)?(?:city of\s+)?"
    r"((?:State of |Republic of )?[A-Z][a-zA-Z]+(?:,? [A-Z][a-zA-Z]+){0,2})"
)


def place(text: str) -> str | None:
    """Where disputes go: the court or arbitration seat if named, otherwise the governing law."""
    m = _COURT.search(text) or PLACE.search(text)
    return m.group(1).strip(" ,") if m else None


def human_days(days: float) -> str:
    if days >= 365 and days % 365 == 0:
        n = int(days // 365)
        return f"{n} year" + ("s" if n != 1 else "")
    if days >= 28 and days % 30 == 0:
        n = int(days // 30)
        return f"{n} month" + ("s" if n != 1 else "")
    n = int(round(days))
    return f"{n} day" + ("s" if n != 1 else "")


_KA_UNITS = {  # nominative, instrumental, adjective stem
    "year": ("წელი", "წლით", "წლიანი"),
    "month": ("თვე", "თვით", "თვიანი"),
    "day": ("დღე", "დღით", "დღიანი"),
}


def human_days_ka(days: float, form: str = "nom") -> str:
    """'3 თვე' (nom), '3 თვით' (ins, "by/for 3 months"), '3-თვიანი' (adj, "3-month")."""
    if days >= 365 and days % 365 == 0:
        n, unit = int(days // 365), "year"
    elif days >= 28 and days % 30 == 0:
        n, unit = int(days // 30), "month"
    else:
        n, unit = int(round(days)), "day"
    nom, ins, adj = _KA_UNITS[unit]
    if form == "ins":
        return f"{n} {ins}"
    if form == "adj":
        return f"{n}-{adj}"
    return f"{n} {nom}"
