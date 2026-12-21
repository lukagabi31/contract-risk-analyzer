"""The risk taxonomy and the rules that find each risk.

Every rule has:
- ``triggers``: wording that signals the risk. A named group ``a`` marks the anchor, the word the actor is
  measured from ("Provider's *liability* shall not exceed"); otherwise the match start is the anchor.
- ``risk_if``: whose action makes it a risk for the reader. ``them``: the other side gets a right
  (terminate, change prices, use your data). ``you``: you carry a burden (indemnify, pay a penalty, not compete).
  ``any``: a risk whoever is named (automatic renewal, exclusive forum).
- ``excludes``: wording that turns the sentence into a safe version ("only by mutual written agreement").
- ``assess``: decides the severity and pulls out the numbers the explanation needs.

The rules are written for English-language contracts. They aim at the common drafting patterns, not every
possible wording; ``docs/methodology.md`` reports how often they are right on hand-labelled clauses.
"""

from __future__ import annotations

import re
from collections.abc import Callable
from dataclasses import dataclass, field

from . import extract

I = re.I  # noqa: E741 - short alias keeps the tables readable


def rx(pattern: str) -> re.Pattern[str]:
    return re.compile(pattern, I)


@dataclass(frozen=True)
class Trigger:
    pattern: re.Pattern[str]
    # "anchor": actor measured from the anchor; "none": no actor (applies to the reader whoever is named);
    # "flip": the actor *gives* the right away ("you grant us a licence"), so the risk is on the actor's side;
    # "recipient": the party named after the anchor receives the thing ("belong to the Company");
    # "payer": the party that pays under the contract, whoever the sentence names ("the deposit is retained by").
    actor_mode: str = "anchor"


@dataclass(frozen=True)
class Rule:
    key: str
    title: str
    title_ka: str
    risk_if: str
    triggers: tuple[Trigger, ...]
    excludes: re.Pattern[str] | None = None
    requires: re.Pattern[str] | None = None
    assess: Callable[[str, str], tuple[str | None, dict]] | None = None
    default_actor: str | None = None  # "payer": when no party is named, assume the paying party
    mutual_counts: bool = False
    tags: tuple[str, ...] = field(default=())


def T(pattern: str, mode: str = "anchor") -> Trigger:  # noqa: N802 - table constructor
    return Trigger(rx(pattern), mode)


# --- severity helpers ------------------------------------------------------------------------------------

_STRONG_DISCRETION = rx(
    r"at any time|without (?:prior )?notice|sole (?:and absolute )?discretion|effective immediately|immediately|"
    r"by posting|when (?:they are )?published|continued use|from time to time|unilateral"
)


def _unilateral(sentence: str, clause: str) -> tuple[str | None, dict]:
    params: dict = {}
    notice = extract.notice_days(sentence)
    if notice:
        params["notice_days"] = notice
    exit_right = re.search(r"\b(?:may|can) (?:terminate|cancel|close|reject)\b", sentence, I)
    if _STRONG_DISCRETION.search(sentence) and not (notice and notice >= 30):
        return "high", params
    if notice and notice >= 30 and exit_right:
        return "low", params
    return "medium", params


def _termination(sentence: str, clause: str) -> tuple[str | None, dict]:
    if re.search(
        r"\bif\b[^.;]{0,80}\b(?:breach|fails?\b|default|insolven|bankrupt|non-?payment|does not pay)", sentence, I
    ) and not re.search(r"for any reason|for convenience|without (?:cause|reason)|no reason", sentence, I):
        return None, {}
    params: dict = {}
    notice = extract.notice_days(sentence)
    if notice:
        params["notice_days"] = notice
    pays = re.search(
        r"\bpay\w*\b[^.;]{0,60}\b(?:work|services)\b[^.;]{0,40}\b(?:performed|completed|done|rendered)", sentence, I
    )
    if notice is None and re.search(
        r"at any time|without notice|immediately|whenever|discretion|no reason", sentence, I
    ):
        return ("medium" if pays else "high"), params
    if notice is not None and notice >= 30:
        return "low", params
    return "medium", params


def _renewal(sentence: str, clause: str) -> tuple[str | None, dict]:
    params: dict = {}
    notice = extract.notice_days(sentence)
    found = extract.durations(sentence)
    terms = [d for _, _, d in found if d != notice]
    if notice:
        params["notice_days"] = notice
    if terms:
        params["term_days"] = terms[0]
    elif re.search(r"\b(?:monthly|each month|every month)\b", sentence, I):
        params["term_days"] = 30
    elif re.search(r"\b(?:annual(?:ly)?|each year|one-year|yearly)\b", sentence, I):
        params["term_days"] = 365
    if notice and notice >= 60:
        return "high", params
    if re.search(r"until (?:you|the customer|customer) cancel|cancel (?:it )?at any time", sentence, I):
        return "low", params
    return "medium", params


def _lock_in(sentence: str, clause: str) -> tuple[str | None, dict]:
    params: dict = {}
    longest = extract.longest_days(sentence)
    if longest:
        params["period_days"] = longest
    amounts = extract.money(sentence)
    if amounts:
        params["amount"] = f"{amounts[0][0]} {amounts[0][1]:,.0f}"
    if re.search(r"remainder|remaining|non-?cancell?able|may not terminate|entire|in full", sentence, I):
        return "high", params
    return "medium", params


def _non_refundable(sentence: str, clause: str) -> tuple[str | None, dict]:
    if re.search(r"\bdeposit\b|for any reason|entire|even if", sentence, I):
        return "high", {}
    return "medium", {}


def _penalty(sentence: str, clause: str) -> tuple[str | None, dict]:
    params: dict = {}
    r = extract.rate(sentence)
    amounts = extract.money(sentence)
    per_day = re.search(r"\b(?:per|each|for (?:each|every)|a) (?:calendar |business )?day\b|\bdaily\b", sentence, I)
    if r:
        params.update(percent=r[0], period=r[1], annual=r[2])
    if amounts:
        params["amount"] = f"{amounts[0][0]} {amounts[0][1]:,.0f}"
    if per_day:
        params["per_day"] = True
    if not (r or amounts or re.search(r"liquidated damages|penalt", sentence, I)):
        return None, {}
    if (r and r[2] >= 36) or per_day or re.search(r"liquidated damages", sentence, I):
        return "high", params
    return "medium", params


def _slow_payment(sentence: str, clause: str) -> tuple[str | None, dict]:
    if re.search(
        r"satisf|sole discretion|absolute discretion|been paid by|received payment from|paid by its|pay-when-paid",
        sentence,
        I,
    ):
        return "high", {"conditional": True}
    m = re.search(r"\bwithin\s+(.{0,40})", sentence, I)
    days = extract.longest_days(m.group(0)) if m else None
    if days is None:
        return None, {}
    if days >= 90:
        return "high", {"days": days}
    if days >= 45:
        return "medium", {"days": days}
    return None, {}


def _liability_cap(sentence: str, clause: str) -> tuple[str | None, dict]:
    params: dict = {}
    amounts = extract.money(sentence)
    if amounts:
        params["amount"] = f"{amounts[0][0]} {amounts[0][1]:,.0f}"
    months = re.search(
        r"\b(?:in the|during the|for the)?\s*(?:last|preceding|prior|previous)?\s*"
        + extract._NUM
        + r"(?:\s*\(\d+\))?\s+months?\b",
        sentence,
        I,
    )
    small_window = bool(months) and extract._num(months.group(1)) <= 3
    if not months and re.search(r"\b(?:last|preceding|previous) month\b", sentence, I):
        small_window = True
    if small_window:
        params["window"] = "short"
    only_indirect = re.search(
        r"\b(?:indirect|consequential|incidental|special|punitive)\b", sentence, I
    ) and not re.search(
        r"\bany (?:loss|damage|damages)\b|whatsoever|howsoever|negligence|\bdirect\b(?! or)|\ball\b", sentence, I
    )
    if only_indirect:
        return "low", params
    if (
        small_window
        or (amounts and amounts[0][1] < 1000)
        or re.search(
            r"whatsoever|howsoever|however caused|negligence|any damages|any loss|all liability|no liability",
            sentence,
            I,
        )
    ):
        return "high", params
    return "medium", params


def _unlimited(sentence: str, clause: str) -> tuple[str | None, dict]:
    return "high", {}


def _indemnity(sentence: str, clause: str) -> tuple[str | None, dict]:
    if re.search(
        r"any and all|\ball (?:claims|losses)|howsoever|however arising|regardless of (?:cause|fault)|any losses|any claims?\b|\buse of\b",
        sentence,
        I,
    ):
        return "high", {}
    return "medium", {}


_IP_BROAD = rx(
    r"whether or not|during or outside|outside (?:of )?(?:normal )?working hours|at any time during|before the (?:start|commencement|effective date)|"
    r"prior to (?:the|this|employment)|pre-?existing|unrelated|all (?:inventions|work product|intellectual property)|"
    r"\banything\b|any inventions|ideas|before any payment|including works created before|all intellectual property"
)
_IP_NARROW = rx(
    r"upon (?:receipt of )?(?:full |final )?payment|upon payment in full|payment in full|in the course of|specifically created"
)


def _ip(sentence: str, clause: str) -> tuple[str | None, dict]:
    if not _IP_BROAD.search(sentence):
        return None, {}
    if _IP_NARROW.search(sentence) and not re.search(r"before any payment|whether or not|outside", sentence, I):
        return None, {}
    return "high", {}


def _non_compete(sentence: str, clause: str) -> tuple[str | None, dict]:
    params: dict = {}
    after = re.search(
        r"after (?:the )?(?:termination|end|expiry)|thereafter|following (?:the )?(?:termination|end)", sentence, I
    )
    longest = extract.longest_days(sentence)
    if longest and after:
        params["period_days"] = longest
    world = extract.WORLDWIDE.search(sentence)
    if world:
        params["worldwide"] = True
    if (longest and after and longest >= 365) or world:
        return "high", params
    return "medium", params


def _data(sentence: str, clause: str) -> tuple[str | None, dict]:
    if re.search(
        r"sell|rent|train|machine learning|artificial intelligence|\bAI\b|perpetual|irrevocable|any purpose|any other",
        sentence,
        I,
    ):
        return "high", {}
    return "medium", {}


def _forum(sentence: str, clause: str) -> tuple[str | None, dict]:
    params: dict = {}
    where = extract.place(sentence)
    if where:
        params["place"] = where
    if re.search(r"arbitration", sentence, I):
        params["arbitration"] = True
    return "medium", params


def _waiver(sentence: str, clause: str) -> tuple[str | None, dict]:
    days = extract.longest_days(sentence)
    if re.search(r"\b(?:brought|commenced|filed)\b[^.;]{0,30}\bwithin\b|no (?:claim|action) may", sentence, I):
        if days is None or days > 365:
            return None, {}
        return "high" if days <= 180 else "medium", {"days": days}
    if re.search(r"class|jury|all claims|unknown|statutory|overtime|compensation", sentence, I):
        return "high", {}
    return "medium", {}


def _warranty(sentence: str, clause: str) -> tuple[str | None, dict]:
    if re.search(r"as[- ]is|disclaims? all|of any kind", sentence, I):
        return "medium", {}
    return "low", {}


def _assignment(sentence: str, clause: str) -> tuple[str | None, dict]:
    return "low", {}


# --- the rules -------------------------------------------------------------------------------------------

_CHANGEABLE = r"(?:terms|agreement|lease|contract|fees?|prices?|price list|rent|rates?|charges|features|services?|policy|policies|bonus|scheme|duties|hours|place of work|conditions|plans?|tariffs?|product|this)"

RULES: tuple[Rule, ...] = (
    Rule(
        "unilateral_change",
        "The other side can change the deal on its own",
        "მეორე მხარეს შეუძლია პირობების ცალმხრივად შეცვლა",
        "them",
        (
            T(
                r"\b(?:may|can|will|reserves? the right to|is entitled to|has the right to)\s+(?:\w+\s+){0,3}?(?P<a>modify|amend|change|alter|revise|update|vary|increase|adjust)\b[^.;]{0,40}?\b"
                + _CHANGEABLE
                + r"\b"
            ),
            T(
                r"\b(?P<a>modify|amend|change)\w*\s+(?:its|their|our|the)\s+(?:\w+\s+){0,2}?"
                + _CHANGEABLE
                + r"\b[^.;]{0,30}\bunilateral"
            ),
            T(r"\bcontinued use\b[^.;]{0,60}\b(?:constitutes|signifies|means|indicates)\b[^.;]{0,20}\baccept", "none"),
            T(
                r"\b(?:amended|revised|updated|new) (?:terms|prices|fees|agreement)\b[^.;]{0,40}\btake effect (?:when|upon|on) (?:published|posting)",
                "none",
            ),
        ),
        excludes=rx(
            r"\bmutual\b|both parties|written agreement of both|signed by (?:\w+ )*both|agreed in writing by both|only be changed with|"
            r"\bno (?:change|amendment|variation)\b|may not (?:change|modify|amend|increase)|fixed for"
        ),
        assess=_unilateral,
    ),
    Rule(
        "termination_convenience",
        "The other side can end the contract without a reason",
        "მეორე მხარეს შეუძლია ხელშეკრულების მიზეზის გარეშე შეწყვეტა",
        "them",
        (
            T(
                r"\b(?:may|can|is entitled to|reserves the right to|has the right to)\s+(?:\w+\s+){0,3}?(?P<a>terminate|cancel|end|suspend|close|dismiss)\b"
            ),
            T(r"\bmay be (?P<a>terminated|cancelled)\b"),
        ),
        requires=rx(
            r"at any time|for any reason|for convenience|without (?:cause|reason|giving (?:a )?reasons?|a reason)|no reason|"
            r"whenever (?:we|it|they) (?:choose|wish|want)s?|at (?:its|our|their) (?:sole )?discretion|for any or no reason"
        ),
        assess=_termination,
    ),
    Rule(
        "auto_renewal",
        "Automatic renewal",
        "ავტომატური გაგრძელება",
        "any",
        (
            T(r"\b(?:automatic(?:ally)?|auto-?)\s*(?:\w+\s+){0,3}?(?:renew|extend|continue)\w*"),
            T(r"\b(?:renew|extend)\w*\b[^.;]{0,50}\bautomatic(?:ally)?\b"),
            T(r"\bauto-?renew\w*"),
            T(
                r"\b(?:renew|extend)\w*\s+for\s+(?:an?\s+)?(?:additional|successive|further)\s+(?:\w+\s+){0,3}?(?:terms?|periods?|years?)\b[^.;]{0,80}\bunless\b"
            ),
            T(r"\b(?:is|shall be|will be) (?:extended|renewed) (?:automatically|tacitly)"),
        ),
        excludes=rx(
            r"does not renew|shall not renew|will not (?:automatically )?renew|only if both|no automatic|not (?:be )?renewed automatically"
        ),
        assess=_renewal,
    ),
    Rule(
        "lock_in",
        "Hard or costly to leave early",
        "ვადამდე გასვლა რთული ან ძვირია",
        "you",
        (
            T(r"\bearly (?:termination|cancellation|exit|repayment) (?:fee|charge|penalty)"),
            T(r"\bnon-?cancell?able\b"),
            T(r"\bmay not (?:terminate|cancel|end)\b[^.;]{0,60}\b(?:during|before|prior to)\b"),
            T(
                r"\b(?:remainder|remaining|rest|balance) of the (?:initial |then-current |lease |contract )?(?:term|lease|contract|period)\b"
            ),
            T(
                r"\b(?P<a>repay|reimburse|refund)\w*\b[^.;]{0,90}\b(?:if|should|when)\b[^.;]{0,50}\b(?:resign|leave|leaves|terminat|quit)"
            ),
            T(
                r"\b(?:if|should)\b[^.;]{0,50}\b(?:resign|leaves?|terminat\w*|quits?)\b[^.;]{0,40}\bwithin\b[^.;]{0,60}\b(?P<a>repay|reimburse)"
            ),
            T(r"\bminimum (?:\w+ )?(?:period|term) of\b"),
            T(r"\b(?P<a>forfeits?)\b[^.;]{0,60}\b(?:if|should)\b[^.;]{0,40}\b(?:leave|leaves|terminat|before the end)"),
        ),
        excludes=rx(r"pro[- ]rata refund|without (?:any )?(?:penalty|fee|charge)"),
        assess=_lock_in,
        default_actor="payer",
    ),
    Rule(
        "non_refundable",
        "Money you pay is not refunded",
        "გადახდილი თანხა არ ბრუნდება",
        "you",
        (
            T(r"\bnon-?refundable\b", "payer"),
            T(r"\bnot refundable\b", "payer"),
            T(r"\bno refunds?\b", "payer"),
            T(r"\b(?:do|does|will) not (?:offer|give|provide|issue|make) (?:any )?refunds?\b", "payer"),
            T(r"\bwill not be refunded\b", "payer"),
            T(r"\b(?P<a>forfeits?)\b|\bshall be forfeited\b", "payer"),
            T(r"\b(?:purchases|sales|payments) (?:of [\w ]+ )?are final\b", "payer"),
        ),
        excludes=rx(r"\bfull refund\b|pro[- ]rata refund|shall (?:be )?refund(?:ed)? (?:to|within)"),
        assess=_non_refundable,
        default_actor="payer",
    ),
    Rule(
        "penalty",
        "Penalties, late fees or liquidated damages",
        "ჯარიმა, დაგვიანების საფასური ან წინასწარ განსაზღვრული ზიანი",
        "you",
        (
            T(
                r"\b(?:late (?:fee|charge|payment (?:fee|charge|interest))|penalt(?:y|ies)|liquidated damages|fines?\b|"
                r"(?:default |late payment )?interest (?:at|of)|bear (?:a )?(?:late charge|interest)|surcharge)"
            ),
        ),
        excludes=rx(r"no (?:late fee|penalty|interest)|without (?:penalty|interest)"),
        assess=_penalty,
        default_actor="payer",
    ),
    Rule(
        "slow_payment",
        "You get paid late or only if they are satisfied",
        "გადახდა გვიან ან მხოლოდ მათი კმაყოფილების შემთხვევაში",
        "them",
        (
            T(r"\b(?P<a>pay|paid|payable|payment)\b[^.;]{0,80}?\bwithin\s+"),
            T(
                r"\b(?P<a>pay|paid|payable|payment|fees)\b[^.;]{0,60}\b(?:only )?(?:after|once|upon|when|until)\b[^.;]{0,80}\b(?:approv|satisf|accept|received payment|been paid|paid by its)"
            ),
        ),
        excludes=rx(r"late|overdue|withhold|interest|fails? to pay|failure to pay|does not pay"),
        assess=_slow_payment,
        default_actor="payer",
    ),
    Rule(
        "liability_cap",
        "The other side limits or excludes its own liability",
        "მეორე მხარე საკუთარ პასუხისმგებლობას ზღუდავს ან გამორიცხავს",
        "them",
        (
            T(r"\b(?:shall|will|is|are)\s+not\s+(?:be\s+)?(?:held\s+)?(?P<a>liable|responsible)\b"),
            T(r"\bin no event\b[^.;]{0,80}\b(?P<a>liable|liability)\b"),
            T(
                r"\b(?P<a>liability)\b[^.;]{0,120}\b(?:shall not exceed|will not exceed|is limited to|shall be limited to|be limited to|limited to|is capped|not to exceed)\b"
            ),
            T(r"\b(?:accepts?|assumes?|bears?|has)\s+no\s+(?P<a>liability|responsibility)\b"),
            T(r"\b(?P<a>excludes?) (?:all |any )?liability\b"),
        ),
        excludes=rx(r"shall not apply|does not (?:limit|exclude)|nothing in this"),
        assess=_liability_cap,
    ),
    Rule(
        "unlimited_liability",
        "Your liability has no limit",
        "თქვენი პასუხისმგებლობა შეუზღუდავია",
        "you",
        (
            T(r"\b(?P<a>liab\w*)\b[^.;]{0,60}\b(?:shall|will|is)\s+(?:be\s+)?unlimited\b"),
            T(r"\bunlimited (?P<a>liability)\b"),
            T(r"\blimitations? (?:of|on) liability\b[^.;]{0,60}\b(?:shall|will|do|does)\s+not\s+apply\s+to\b"),
            T(
                r"\b(?:shall|will|is|are)\s+(?:be\s+)?(?:fully |solely |jointly and severally )?(?P<a>liable)\s+for\s+(?:all|any and all|any)\b"
                r"(?=[^.;]{0,140}\b(?:indirect|consequential|of any kind|whatsoever|however caused|howsoever|of whatever nature|direct or indirect|loss of profit|all damage))"
            ),
            T(
                r"(?<!including )(?<!including, )\bwithout (?:any )?limitation\b(?=\s*(?:[.;]|$|of (?:amount|liability)))"
            ),
        ),
        assess=_unlimited,
    ),
    Rule(
        "indemnity",
        "You must cover the other side's losses (indemnity)",
        "თქვენ უნდა აუნაზღაუროთ მეორე მხარეს ზარალი (ინდემნიტეტი)",
        "you",
        (
            T(r"\b(?P<a>indemnif\w*)\b"),
            T(r"\b(?P<a>hold)\s+(?:\w+\s+){0,4}?harmless\b"),
            T(r"\b(?P<a>compensate)\s+(?:\w+\s+){0,2}?for\s+(?:any|all)\s+(?:\w+\s+)?loss"),
        ),
        assess=_indemnity,
    ),
    Rule(
        "ip_assignment",
        "You give away more intellectual property than the paid work",
        "თქვენ გადასცემთ ინტელექტუალურ საკუთრებას, ანაზღაურებულ სამუშაოზე მეტს",
        "you",
        (
            T(
                r"\b(?P<a>assigns?|transfers?)\b[^.;]{0,120}\b(?:intellectual property|inventions?|copyright|work product|works|ideas|rights)\b"
            ),
            T(
                r"\b(?P<a>belong to|vest in|become the (?:sole |exclusive )?property of|owned exclusively by)\b",
                "recipient",
            ),
        ),
        excludes=rx(
            r"retains? (?:all )?ownership|shall remain the property of (?:the )?(?:contractor|employee|consultant|developer)"
        ),
        requires=rx(r"intellectual property|invention|copyright|work product|\bworks?\b|ideas|deliverables|anything"),
        assess=_ip,
    ),
    Rule(
        "non_compete",
        "Restrictions on working for others or competing",
        "შეზღუდვა სხვებთან მუშაობაზე ან კონკურენციაზე",
        "you",
        (
            T(r"\bshall not\b[^.;]{0,100}\b(?:compet\w*)\b"),
            T(r"\bnon-?compet\w*"),
            T(r"\b(?:shall|will|must) (?:work|act|provide services) exclusively for\b"),
            T(r"\bnot (?:to )?accept (?:any )?(?:engagements|work|employment) from any other\b"),
            T(r"\b(?:purchase|buy|source)\w* (?:\w+\s+){0,3}?exclusively from\b"),
            T(
                r"\bshall not\b[^.;]{0,60}\b(?:engage in|be employed by|work for)\b[^.;]{0,80}\b(?:compet\w*|similar business|same industry)"
            ),
        ),
        excludes=rx(r"\bfree to\b"),
        assess=_non_compete,
    ),
    Rule(
        "data_use",
        "The other side may use your data or content for its own purposes",
        "მეორე მხარეს შეუძლია თქვენი მონაცემების საკუთარი მიზნებისთვის გამოყენება",
        "them",
        (
            T(
                r"\b(?:may|can|will|to)\s+(?:\w+\s+){0,2}?(?P<a>use|share|sell|rent|disclose|transfer|license|commerciali[sz]e|sublicense|exploit)\b"
                r"(?=[^.;]{0,100}\b(?:personal (?:data|information)|data|content|messages|information|uploads?)\b)"
            ),
            T(r"\b(?P<a>grants?)\b[^.;]{0,40}\b(?:perpetual|irrevocable)\b", "flip"),
        ),
        requires=rx(
            r"for (?:any|their own|its own|our own|any other) (?:\w+ )*?purposes?|marketing|advertis|third part|partners|\btrain|improve (?:our|its) (?:\w+ )*?models|"
            r"machine learning|artificial intelligence|\bAI\b|perpetual|irrevocable|commerciali|\bsell\b|\brent\b|any other business purpose"
        ),
        excludes=rx(
            r"anonymi[sz]ed|aggregated|\bonly (?:on|for|to|as)\b|solely (?:to|for)|(?:will|shall|does|do) not (?:\w+ )?(?:use|share|sell|disclose)|other than (?:providing|to provide)"
        ),
        assess=_data,
    ),
    Rule(
        "dispute_forum",
        "Disputes must go to one chosen court or to arbitration",
        "დავები მხოლოდ კონკრეტულ სასამართლოში ან არბიტრაჟში განიხილება",
        "any",
        (
            T(r"\bexclusive(?:ly)?\b[^.;]{0,60}\b(?:jurisdiction|courts?|venue)\b"),
            T(r"\b(?:jurisdiction|courts?|venue)\b[^.;]{0,60}\bexclusive(?:ly)?\b"),
            T(r"\b(?:binding|mandatory|final(?:ly)?)\b[^.;]{0,50}\barbitration\b"),
            T(r"\barbitration\b[^.;]{0,60}\b(?:binding|final(?:ly)?)\b"),
            T(
                r"\bresolved (?:exclusively |finally |only )?(?:through|by|in) (?:binding |confidential )?(?:individual )?arbitration"
            ),
        ),
        excludes=rx(r"non-exclusive"),
        assess=_forum,
    ),
    Rule(
        "rights_waiver",
        "You give up legal rights",
        "თქვენ უარს ამბობთ კანონიერ უფლებებზე",
        "you",
        (
            T(
                r"\b(?P<a>waives?|waiving|waiver of)\b[^.;]{0,70}\b(?:right|rights|claims?|jury|class|set-?off|compensation|remedies|defen[cs]es)\b"
            ),
            T(r"\bclass action waiver\b"),
            T(r"\bnot as a (?:plaintiff|class member)\b|\bonly in (?:your|its|their) individual capacity\b"),
            T(
                r"\b(?:claims?|actions?|proceedings?)\b[^.;]{0,60}\b(?:must|may|shall) be (?:brought|commenced|filed)\b[^.;]{0,30}\bwithin\b",
                "none",
            ),
            T(r"\bno (?:claim|action) may be (?:brought|commenced)\b[^.;]{0,20}\bmore than\b", "none"),
        ),
        excludes=rx(
            r"moral rights|no waiver|shall not (?:be deemed|constitute) a waiver|failure to (?:enforce|exercise)"
        ),
        assess=_waiver,
        mutual_counts=True,
    ),
    Rule(
        "warranty_disclaimer",
        "No promise that the product or service works",
        "არანაირი გარანტია, რომ პროდუქტი ან მომსახურება იმუშავებს",
        "them",
        (
            T(r"\bas[- ]is\b"),
            T(r"\bas available\b"),
            T(r"\b(?P<a>disclaims?) (?:all|any)\b"),
            T(r"\bwithout (?:any )?warrant(?:y|ies)\b"),
            T(r"\b(?P<a>makes?) no (?:\w+ )?(?:representations? or )?warrant"),
            T(r"\b(?:does|do) not (?P<a>guarantee|warrant)\b"),
            T(r"\bno warrant(?:y|ies)\b"),
        ),
        assess=_warranty,
    ),
    Rule(
        "assignment_free",
        "The other side can hand the contract to someone else",
        "მეორე მხარეს შეუძლია ხელშეკრულების სხვისთვის გადაცემა",
        "them",
        (T(r"\bmay\s+(?:freely\s+)?(?:\w+\s+){0,4}?(?P<a>assign|transfer)\b"),),
        requires=rx(
            r"without (?:the )?(?:[\w']+ )?(?:prior )?(?:written )?(?:consent|notice|approval)|to any (?:third party|affiliate|successor|person|entity)|"
            r"to another|to the (?:buyer|purchaser|new owner)|any third party"
        ),
        excludes=rx(r"may not (?:assign|transfer)|personal (?:data|information)|\bdata\b"),
        assess=_assignment,
    ),
)

BY_KEY = {r.key: r for r in RULES}
PAYER_ROLES = {
    "Customer",
    "Client",
    "Tenant",
    "Lessee",
    "Licensee",
    "Buyer",
    "Purchaser",
    "Subscriber",
    "Member",
    "User",
    "Borrower",
    "Distributor",
    "Guest",
    "you",
}
