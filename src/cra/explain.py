"""Plain-language explanations and negotiation asks, in English and Georgian.

The text is filled from the numbers the rules extracted (notice period, rate, cap, place), so the reader sees
what *this* clause means, not a generic definition.
"""

from __future__ import annotations

from .extract import human_days, human_days_ka
from .types import Finding, Gap


def _them(actor: str | None, you: str | None, lang: str) -> str:
    if actor and actor not in {"you", "we"} and (you is None or actor.lower() != you.lower()):
        return f"the {actor}" if lang == "en" else actor
    if actor == "we":
        return "the company" if lang == "en" else "კომპანია"
    return "the other side" if lang == "en" else "მეორე მხარე"


ROLES_KA = {
    "Provider": "მომწოდებელი",
    "Service Provider": "მომწოდებელი",
    "Supplier": "მიმწოდებელი",
    "Vendor": "მომწოდებელი",
    "Customer": "მომხმარებელი",
    "Client": "დამკვეთი",
    "Contractor": "შემსრულებელი",
    "Consultant": "კონსულტანტი",
    "Freelancer": "ფრილანსერი",
    "Agency": "სააგენტო",
    "Company": "კომპანია",
    "Employer": "დამსაქმებელი",
    "Employee": "დასაქმებული",
    "Landlord": "გამქირავებელი",
    "Lessor": "გამქირავებელი",
    "Tenant": "დამქირავებელი",
    "Lessee": "დამქირავებელი",
    "Licensor": "ლიცენზიარი",
    "Licensee": "ლიცენზიატი",
    "Buyer": "მყიდველი",
    "Purchaser": "მყიდველი",
    "Seller": "გამყიდველი",
    "Distributor": "დისტრიბუტორი",
    "Subscriber": "აბონენტი",
    "User": "მომხმარებელი",
    "Member": "წევრი",
    "Borrower": "მსესხებელი",
    "Lender": "გამსესხებელი",
    "Discloser": "გამცემი",
    "Recipient": "მიმღები",
    "Owner": "მესაკუთრე",
}


def _ka_names(actor: str | None, you: str | None) -> tuple[str, str]:
    """Nominative and dative of the other side in Georgian ("მომწოდებელი", "მომწოდებელს")."""
    if actor == "we":
        nom = "კომპანია"
    elif actor and actor != "you" and (you is None or actor.lower() != you.lower()):
        nom = ROLES_KA.get(actor, actor)
    else:
        nom = "მეორე მხარე"
    words = nom.split()
    last = words[-1]
    dat_last = last[:-1] + "ს" if last.endswith("ი") else last + "ს"
    adj = [w[:-1] if w.endswith("ი") else w for w in words[:-1]]
    return nom, " ".join(adj + [dat_last])


def _en(f: Finding, them: str) -> tuple[str, str]:
    p = f.params
    Them = them[0].upper() + them[1:]
    k = f.risk
    if k == "unilateral_change":
        when = " at any time" if f.severity == "high" else ""
        if p.get("notice_days"):
            when = f" after giving {human_days(p['notice_days'])} notice"
        return (
            f"{Them} can change the terms, prices or services on its own{when}. You would be bound by conditions you never agreed to.",
            "Ask that changes need your written agreement, or at least 30 days' notice and the right to leave without cost if you do not accept them.",
        )
    if k == "termination_convenience":
        notice = f" with only {human_days(p['notice_days'])} notice" if p.get("notice_days") else " without notice"
        return (
            f"{Them} can end the contract without giving any reason{notice}. You could lose the service, the home or the income at short notice.",
            "Ask for the same right for both sides, at least 30 days' notice, and payment for work done or a refund of prepaid amounts.",
        )
    if k == "auto_renewal":
        term = f" for another {human_days(p['term_days']).removeprefix('1 ')}" if p.get("term_days") else ""
        notice = (
            f" unless you cancel at least {human_days(p['notice_days'])} before the end"
            if p.get("notice_days")
            else " unless you cancel in time"
        )
        return (
            f"The contract renews by itself{term}{notice}. If you miss that deadline, you are bound for another period.",
            "Put the cancellation deadline in your calendar now. Ask for a short notice period (30 days or less) and a reminder before each renewal.",
        )
    if k == "lock_in":
        extra = f" (for example {p['amount']})" if p.get("amount") else ""
        return (
            f"Leaving early is not allowed or costs money{extra}. You may have to keep paying even if you no longer use or need the contract.",
            "Ask for a right to leave with reasonable notice, and a fee capped at one or two months of payments.",
        )
    if k == "non_refundable":
        return (
            "Money you pay is not returned, even if the contract ends early or you do not get what you paid for.",
            "Ask for a pro-rata refund if the contract ends early, and for any deposit to be returned minus documented damage.",
        )
    if k == "penalty":
        if p.get("percent") is not None and p.get("period") not in (None, "once"):
            what = f" of {p['percent']:g}% per {p['period']}, about {p['annual']:g}% a year"
        elif p.get("amount"):
            what = f" of {p['amount']}" + (" for every day" if p.get("per_day") else "")
        else:
            what = ""
        return (
            f"You pay a penalty{what}. Penalties like this can quickly grow larger than the original amount.",
            "Ask for a grace period and a cap on the total penalty (for example 10% of the amount), and check whether local law limits it.",
        )
    if k == "slow_payment":
        if p.get("conditional"):
            text = f"You get paid only when {them} approves or is satisfied, which it decides on its own, or only after it has been paid itself."
        else:
            text = f"You may wait up to {human_days(p['days'])} to be paid for work you have already done."
        return (
            text,
            "Ask for payment within 14-30 days, clear acceptance criteria, and automatic acceptance if no defect is reported within a set time.",
        )
    if k == "liability_cap":
        if p.get("amount"):
            cap = f" to {p['amount']}"
        elif p.get("window") == "short":
            cap = " to what you paid in a very short period"
        else:
            cap = ""
        return (
            f"{Them} limits or excludes its own liability{cap}. If it causes you a loss, you may get back little or nothing.",
            "Ask for a cap that applies to both sides and is at least 12 months of fees, with no cap for negligence, wilful misconduct, data breaches or injury.",
        )
    if k == "unlimited_liability":
        return (
            "Your liability has no upper limit. One mistake could cost you more than the whole contract is worth.",
            "Ask for a cap equal to the contract value, and to exclude indirect losses and lost profit.",
        )
    if k == "indemnity":
        return (
            f"You must pay {them}'s losses and legal costs, possibly even when the problem is not your fault.",
            "Ask for a mutual indemnity, limited to claims caused by your own breach or negligence and covered by the liability cap.",
        )
    if k == "ip_assignment":
        return (
            f"You give {them} ownership of more than the work it pays for, such as earlier work, ideas or things you create in your own time.",
            "Limit the transfer to the deliverables made for this contract, effective after full payment, and keep your earlier work and tools.",
        )
    if k == "non_compete":
        period = f" for {human_days(p['period_days'])} after the contract" if p.get("period_days") else ""
        where = " anywhere in the world" if p.get("worldwide") else ""
        return (
            f"You may not work for competitors or other clients{period}{where}. This can block your income.",
            "Ask to remove it, or narrow it to named direct competitors, a short period (3-6 months) and your own area, with compensation.",
        )
    if k == "data_use":
        return (
            f"{Them} may use your data or content for its own purposes, such as sharing it, selling it, marketing or training AI models.",
            "Allow use of your data only to provide the service. Ask to opt out of AI training, marketing and sharing, and for deletion when the contract ends.",
        )
    if k == "dispute_forum":
        if p.get("arbitration"):
            where = f"by arbitration in {p['place']}" if p.get("place") else "by private arbitration, not in court"
        else:
            where = f"only by the courts of {p['place']}" if p.get("place") else "only by one court chosen in advance"
        return (
            f"Disputes must be decided {where}. Going there may be expensive or impractical for you.",
            "Ask for the courts where you are based, or at least the right to use local courts for small claims.",
        )
    if k == "rights_waiver":
        if p.get("days"):
            text = f"You give up the right to claim after only {human_days(p['days'])}, much shorter than the normal legal time limit."
        else:
            text = "You give up rights you would otherwise have, such as joining a class action, a jury trial or claims you may not know about yet."
        return (
            text,
            "Ask to remove the waiver. Many waivers like this cannot be enforced against consumers or employees, so check local law.",
        )
    if k == "warranty_disclaimer":
        return (
            f"{Them} promises nothing about whether the product or service works or fits your purpose.",
            "Ask for a basic promise that it works as described, and a remedy (repair, replacement or refund) if it does not.",
        )
    if k == "assignment_free":
        return (
            f"{Them} can pass the contract to another company without asking you. You could end up dealing with someone you did not choose.",
            "Ask that a transfer needs your consent, or that you can end the contract without cost if it is transferred.",
        )
    return "", ""


def _ka(f: Finding, them: str, them_dat: str) -> tuple[str, str]:
    p = f.params
    k = f.risk
    if k == "unilateral_change":
        when = " ნებისმიერ დროს" if f.severity == "high" else ""
        if p.get("notice_days"):
            when = f" {human_days_ka(p['notice_days'], 'adj')} შეტყობინებით"
        return (
            f"{them_dat} შეუძლია პირობები, ფასები ან მომსახურება ცალმხრივად შეცვალოს{when}. თქვენ შეიძლება ისეთი პირობები დაგევალოთ, რაზეც არ დათანხმებულხართ.",
            "მოითხოვეთ, რომ ცვლილებას თქვენი წერილობითი თანხმობა სჭირდებოდეს, ან მინიმუმ 30 დღით ადრე შეტყობინება და უფასოდ გასვლის უფლება.",
        )
    if k == "termination_convenience":
        notice = (
            f" მხოლოდ {human_days_ka(p['notice_days'], 'adj')} შეტყობინებით"
            if p.get("notice_days")
            else " გაფრთხილების გარეშე"
        )
        return (
            f"{them_dat} შეუძლია ხელშეკრულება ყოველგვარი მიზეზის გარეშე შეწყვიტოს{notice}. შეიძლება მოულოდნელად დაკარგოთ მომსახურება, საცხოვრებელი ან შემოსავალი.",
            "მოითხოვეთ იგივე უფლება ორივე მხარისთვის, მინიმუმ 30 დღიანი შეტყობინება და შესრულებული სამუშაოს ანაზღაურება ან წინასწარ გადახდილის დაბრუნება.",
        )
    if k == "auto_renewal":
        term = f" კიდევ {human_days_ka(p['term_days'], 'ins')}" if p.get("term_days") else ""
        notice = (
            f", თუ ვადის ბოლომდე მინიმუმ {human_days_ka(p['notice_days'], 'ins')} ადრე არ გააუქმებთ"
            if p.get("notice_days")
            else ", თუ დროულად არ გააუქმებთ"
        )
        return (
            f"ხელშეკრულება თავისით გრძელდება{term}{notice}. ვადის გაცდენის შემთხვევაში კიდევ ერთი პერიოდით ხართ ვალდებული.",
            "გაუქმების ბოლო ვადა ახლავე ჩაწერეთ კალენდარში. მოითხოვეთ მოკლე შეტყობინების ვადა (30 დღე ან ნაკლები) და შეხსენება ყოველ გაგრძელებამდე.",
        )
    if k == "lock_in":
        extra = f" (მაგალითად {p['amount']})" if p.get("amount") else ""
        return (
            f"ვადამდე გასვლა აკრძალულია ან ფული ჯდება{extra}. შეიძლება გადახდა მოგიწიოთ მაშინაც, როცა ხელშეკრულება აღარ გჭირდებათ.",
            "მოითხოვეთ გასვლის უფლება გონივრული შეტყობინებით და საფასური, რომელიც ერთი-ორი თვის გადასახადს არ აღემატება.",
        )
    if k == "non_refundable":
        return (
            "გადახდილი თანხა არ ბრუნდება, მაშინაც კი, თუ ხელშეკრულება ადრე შეწყდა ან ის, რაშიც გადაიხადეთ, არ მიგიღიათ.",
            "მოითხოვეთ პროპორციული დაბრუნება ვადამდე შეწყვეტისას, ხოლო დეპოზიტის დაბრუნება დოკუმენტურად დადასტურებული ზიანის გამოკლებით.",
        )
    if k == "penalty":
        unit = {"day": "დღეში", "week": "კვირაში", "month": "თვეში", "year": "წელიწადში"}
        if p.get("percent") is not None and p.get("period") in unit:
            what = f" {p['percent']:g}% {unit[p['period']]}, ანუ დაახლოებით {p['annual']:g}% წელიწადში"
        elif p.get("amount"):
            what = f" {p['amount']}" + (" ყოველ დღეზე" if p.get("per_day") else "")
        else:
            what = ""
        return (
            f"თქვენ იხდით ჯარიმას{what}. ასეთი ჯარიმა სწრაფად შეიძლება თავდაპირველ თანხაზე დიდი გახდეს.",
            "მოითხოვეთ საშეღავათო პერიოდი და ჯარიმის ზედა ზღვარი (მაგალითად თანხის 10%). შეამოწმეთ, ზღუდავს თუ არა მას ადგილობრივი კანონი.",
        )
    if k == "slow_payment":
        if p.get("conditional"):
            text = f"ანაზღაურებას მხოლოდ მაშინ მიიღებთ, როცა {them} ნამუშევარს დაამტკიცებს ან კმაყოფილი დარჩება (ამას თვითონ წყვეტს), ან როცა მას თავად გადაუხდიან."
        else:
            text = f"უკვე შესრულებული სამუშაოს ანაზღაურებას შეიძლება {human_days_ka(p['days'])} დაელოდოთ."
        return (
            text,
            "მოითხოვეთ გადახდა 14-30 დღეში, მიღების მკაფიო კრიტერიუმები და ავტომატური მიღება, თუ დადგენილ ვადაში ხარვეზზე არ მოგწერენ.",
        )
    if k == "liability_cap":
        if p.get("amount"):
            cap = f" {p['amount']}-მდე"
        elif p.get("window") == "short":
            cap = " ძალიან მოკლე პერიოდში გადახდილი თანხით"
        else:
            cap = ""
        return (
            f"{them} საკუთარ პასუხისმგებლობას ზღუდავს{cap} ან გამორიცხავს. თუ ზიანს მოგაყენებთ, შეიძლება ცოტა ან საერთოდ ვერაფერი აინაზღაუროთ.",
            "მოითხოვეთ ორმხრივი ზღვარი, მინიმუმ 12 თვის საფასურის ოდენობით, და გამონაკლისი გაუფრთხილებლობის, განზრახვის, მონაცემების გაჟონვისა და ჯანმრთელობის დაზიანებისთვის.",
        )
    if k == "unlimited_liability":
        return (
            "თქვენს პასუხისმგებლობას ზედა ზღვარი არ აქვს. ერთმა შეცდომამ შეიძლება მთელი ხელშეკრულების ღირებულებაზე მეტი დაგიჯდეთ.",
            "მოითხოვეთ ზღვარი ხელშეკრულების ღირებულების ოდენობით და არაპირდაპირი ზიანისა და მიუღებელი შემოსავლის გამორიცხვა.",
        )
    if k == "indemnity":
        return (
            f"თქვენ უნდა აუნაზღაუროთ {them_dat} ზარალი და იურიდიული ხარჯები, შესაძლოა მაშინაც, როცა თქვენი ბრალი არ არის.",
            "მოითხოვეთ ორმხრივი ვალდებულება, მხოლოდ თქვენი დარღვევით ან გაუფრთხილებლობით გამოწვეულ შემთხვევებზე და პასუხისმგებლობის ზღვრის ფარგლებში.",
        )
    if k == "ip_assignment":
        return (
            f"{them_dat} გადაეცემა იმაზე მეტი, ვიდრე ის იხდის: ადრინდელი ნამუშევარი, იდეები ან ის, რასაც თავისუფალ დროს ქმნით.",
            "გადაცემა შემოფარგლეთ ამ ხელშეკრულებისთვის შექმნილი ნამუშევრით, სრული გადახდის შემდეგ. ადრინდელი ნამუშევარი და ინსტრუმენტები თქვენ დაიტოვეთ.",
        )
    if k == "non_compete":
        period = f" ხელშეკრულების შემდეგ {human_days_ka(p['period_days'])} განმავლობაში" if p.get("period_days") else ""
        where = " მთელ მსოფლიოში" if p.get("worldwide") else ""
        return (
            f"არ შეგიძლიათ კონკურენტებთან ან სხვა კლიენტებთან მუშაობა{period}{where}. ეს შეიძლება შემოსავალს მოგიკვეთოთ.",
            "მოითხოვეთ პუნქტის ამოღება ან შევიწროება: კონკრეტული კონკურენტები, მოკლე ვადა (3-6 თვე), თქვენი რეგიონი და კომპენსაცია.",
        )
    if k == "data_use":
        return (
            f"{them_dat} შეუძლია თქვენი მონაცემები ან კონტენტი საკუთარი მიზნებისთვის გამოიყენოს: გაზიარება, გაყიდვა, მარკეტინგი ან AI მოდელების გაწვრთნა.",
            "დაუშვით მონაცემების გამოყენება მხოლოდ მომსახურების გასაწევად. მოითხოვეთ AI-ს გაწვრთნაზე, მარკეტინგსა და გაზიარებაზე უარის თქმის უფლება და წაშლა ხელშეკრულების ბოლოს.",
        )
    if k == "dispute_forum":
        if p.get("arbitration"):
            where = f"არბიტრაჟში ({p['place']})" if p.get("place") else "კერძო არბიტრაჟში და არა სასამართლოში"
        else:
            where = f"მხოლოდ ამ სასამართლოში: {p['place']}" if p.get("place") else "მხოლოდ წინასწარ არჩეულ სასამართლოში"
        return (
            f"დავა განიხილება {where}. იქ საქმის წარმოება შეიძლება ძვირი ან პრაქტიკულად შეუძლებელი იყოს.",
            "მოითხოვეთ თქვენი ადგილსამყოფლის სასამართლო, ან მინიმუმ მცირე დავებისთვის ადგილობრივ სასამართლოზე მიმართვის უფლება.",
        )
    if k == "rights_waiver":
        if p.get("days"):
            text = f"სარჩელის შეტანის უფლება მხოლოდ {human_days_ka(p['days'])} გაქვთ, რაც კანონით დადგენილ ვადაზე გაცილებით მოკლეა."
        else:
            text = "თქვენ უარს ამბობთ უფლებებზე, მაგალითად ჯგუფურ სარჩელზე, ნაფიც მსაჯულებზე ან მოთხოვნებზე, რომელთა შესახებაც ჯერ არ იცით."
        return (
            text,
            "მოითხოვეთ ამ პუნქტის ამოღება. ბევრი ასეთი უარი მომხმარებლებისა და დასაქმებულების მიმართ ძალას ვერ იძენს, ამიტომ ადგილობრივი კანონი შეამოწმეთ.",
        )
    if k == "warranty_disclaimer":
        return (
            f"{them} არაფერს გპირდებათ იმაზე, იმუშავებს თუ არა პროდუქტი ან მომსახურება და მოერგება თუ არა თქვენს მიზანს.",
            "მოითხოვეთ ძირითადი გარანტია, რომ ის აღწერილისამებრ მუშაობს, და გამოსწორება, შეცვლა ან თანხის დაბრუნება, თუ არ მუშაობს.",
        )
    if k == "assignment_free":
        return (
            f"{them_dat} შეუძლია ხელშეკრულება თქვენი თანხმობის გარეშე სხვა კომპანიას გადასცეს. შეიძლება ისეთ მხარესთან მოგიწიოთ საქმე, რომელიც არ აგირჩევიათ.",
            "მოითხოვეთ, რომ გადაცემას თქვენი თანხმობა სჭირდებოდეს, ან უფასოდ გასვლის უფლება გადაცემის შემთხვევაში.",
        )
    return "", ""


GAPS = {
    "no_exit_for_you": (
        "The contract gives you no right to end it early.",
        "ხელშეკრულება ვადამდე შეწყვეტის უფლებას არ გაძლევთ.",
    ),
    "no_cap_for_you": (
        "Nothing limits how much you could owe if something goes wrong.",
        "არაფერი ზღუდავს, რამდენის გადახდა მოგიწევთ, თუ რამე არასწორად წავა.",
    ),
    "no_governing_law": (
        "The contract does not say which country's law applies.",
        "ხელშეკრულებაში არ წერია, რომელი ქვეყნის კანონი ვრცელდება.",
    ),
    "no_notice_clause": (
        "The contract does not say how notices must be given.",
        "ხელშეკრულებაში არ წერია, როგორ უნდა გაიგზავნოს შეტყობინებები.",
    ),
}


def explain(f: Finding, you: str | None, lang: str = "en") -> Finding:
    """Fill ``explanation`` and ``ask`` in place and return the finding."""
    if f.source == "llm" and f.explanation and lang == "en":
        them = _them(f.actor, you, lang)
        f.ask = f.ask or _en(f, them)[1]
        return f
    if lang == "ka":
        f.explanation, f.ask = _ka(f, *_ka_names(f.actor, you))
    else:
        f.explanation, f.ask = _en(f, _them(f.actor, you, lang))
    return f


def explain_gap(g: Gap, lang: str = "en") -> Gap:
    en, ka = GAPS.get(g.key, ("", ""))
    g.explanation = en if lang == "en" else ka
    return g
