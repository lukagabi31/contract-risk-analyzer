"""Write the analysis as Markdown, HTML and JSON, in English or Georgian."""

from __future__ import annotations

import html
import json
import re
from pathlib import Path

from .explain import explain, explain_gap
from .rules import BY_KEY
from .types import Result

TEXT = {
    "en": {
        "title": "Contract risk report",
        "disclaimer": "Automated review, not legal advice. It finds common risky wording in English-language "
        "contracts and can miss or misread clauses. Ask a qualified lawyer before you sign anything important.",
        "index": "Risk index",
        "grade": {"low": "low", "moderate": "moderate", "high": "high", "very high": "very high"},
        "read_as": "Read from the side of",
        "unknown_side": "not set (findings apply to whichever side they name; use --party to choose yours)",
        "parties": "Parties found",
        "clauses": "Clauses checked",
        "found": "Findings",
        "sev": {"high": "high", "medium": "medium", "low": "low"},
        "fix_first": "Fix first",
        "other": "Also worth negotiating",
        "means": "What it means",
        "ask": "What to ask for",
        "clause": "clause",
        "page": "page",
        "favourable": "In your favour",
        "fav_note": "Clauses that would be risky for you if the sides were reversed.",
        "gaps": "Missing protections",
        "none": "No risky wording found by the rules. That does not mean the contract is safe; read it in full.",
        "engine": "Engine",
    },
    "ka": {
        "title": "ხელშეკრულების რისკების ანგარიში",
        "disclaimer": "ავტომატური შემოწმება, არა იურიდიული რჩევა. ის ინგლისურენოვან ხელშეკრულებებში ხშირ სარისკო "
        "ფორმულირებებს პოულობს და შეიძლება რომელიმე პუნქტი გამოტოვოს ან არასწორად წაიკითხოს. მნიშვნელოვანი "
        "ხელშეკრულების ხელმოწერამდე კვალიფიციურ იურისტს მიმართეთ.",
        "index": "რისკის ინდექსი",
        "grade": {"low": "დაბალი", "moderate": "ზომიერი", "high": "მაღალი", "very high": "ძალიან მაღალი"},
        "read_as": "შემოწმებულია მხარის პოზიციიდან",
        "unknown_side": "არ არის მითითებული (მიგნებები ეხება იმ მხარეს, რომელსაც ასახელებს; თქვენი მხარე --party-ით აირჩიეთ)",
        "parties": "ნაპოვნი მხარეები",
        "clauses": "შემოწმებული პუნქტები",
        "found": "მიგნებები",
        "sev": {"high": "მაღალი", "medium": "საშუალო", "low": "დაბალი"},
        "fix_first": "პირველ რიგში გამოსასწორებელი",
        "other": "ასევე ღირს მოლაპარაკება",
        "means": "რას ნიშნავს",
        "ask": "რა მოითხოვოთ",
        "clause": "პუნქტი",
        "page": "გვერდი",
        "favourable": "თქვენს სასარგებლოდ",
        "fav_note": "პუნქტები, რომლებიც თქვენთვის სარისკო იქნებოდა, მხარეები რომ პირიქით ყოფილიყო.",
        "gaps": "რა აკლია ხელშეკრულებას",
        "none": "წესებმა სარისკო ფორმულირება ვერ იპოვა. ეს არ ნიშნავს, რომ ხელშეკრულება უსაფრთხოა; სრულად წაიკითხეთ.",
        "engine": "ძრავი",
    },
}
_EMAIL = re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+")
_PHONE = re.compile(r"\+?\d[\d\s()-]{7,}\d")


def mask(text: str) -> str:
    return _PHONE.sub("[phone]", _EMAIL.sub("[email]", text))


def _title(key: str, lang: str) -> str:
    rule = BY_KEY[key]
    return rule.title if lang == "en" else rule.title_ka


def prepare(result: Result, lang: str) -> Result:
    for f in result.findings + result.favourable:
        explain(f, result.party, lang)
    for g in result.gaps:
        explain_gap(g, lang)
    return result


def _party_name(result: Result, lang: str) -> str:
    t = TEXT[lang]
    if not result.party:
        return t["unknown_side"]
    if result.party == "you":
        return "you" if lang == "en" else "თქვენ"
    return result.party


def to_markdown(result: Result, lang: str = "en") -> str:
    t = TEXT[lang]
    prepare(result, lang)
    doc = result.document
    sev_counts = {s: sum(1 for f in result.findings if f.severity == s) for s in ("high", "medium", "low")}
    found = ", ".join(f"{n} {t['sev'][s]}" for s, n in sev_counts.items())
    lines = [
        f"# {t['title']}: {doc.title}",
        "",
        f"> {t['disclaimer']}",
        "",
        f"| {t['index']} | **{result.index}/100 ({t['grade'][result.grade]})** |",
        "|---|---|",
        f"| {t['read_as']} | {_party_name(result, lang)} |",
        f"| {t['parties']} | {', '.join(doc.parties) or '-'} |",
        f"| {t['clauses']} | {len(doc.clauses)} |",
        f"| {t['found']} | {found} |",
        f"| {t['engine']} | {result.engine} |",
        "",
    ]
    if not result.findings:
        lines += [t["none"], ""]
    groups = [
        (t["fix_first"], [f for f in result.findings if f.severity == "high"]),
        (t["other"], [f for f in result.findings if f.severity != "high"]),
    ]
    n = 0
    for heading, items in groups:
        if not items:
            continue
        lines += [f"## {heading}", ""]
        for f in items:
            n += 1
            where = f"{t['clause']} {f.clause_label}" + (f", {t['page']} {f.page}" if f.page and doc.pages > 1 else "")
            lines += [
                f"### {n}. {_title(f.risk, lang)}",
                "",
                f"`{t['sev'][f.severity]}` · {where}",
                "",
                f"> {mask(f.evidence)}",
                "",
                f"**{t['means']}:** {f.explanation}",
                "",
                f"**{t['ask']}:** {f.ask}",
                "",
            ]
    if result.gaps:
        lines += [f"## {t['gaps']}", ""]
        lines += [f"- {g.explanation}" for g in result.gaps]
        lines.append("")
    if result.favourable:
        lines += [f"## {t['favourable']}", "", t["fav_note"], ""]
        lines += [f"- {_title(f.risk, lang)} ({t['clause']} {f.clause_label})" for f in result.favourable]
        lines.append("")
    return "\n".join(lines)


_CSS = """
body{font:15px/1.55 system-ui,-apple-system,Segoe UI,Roboto,"Noto Sans Georgian",sans-serif;max-width:860px;margin:2rem auto;padding:0 1rem;color:#1d2330}
h1{font-size:1.5rem}h2{margin-top:2rem;border-bottom:1px solid #dde2ea;padding-bottom:.3rem}
.note{background:#fff7e6;border-left:4px solid #e0a106;padding:.6rem .9rem;border-radius:4px}
.score{display:flex;gap:1rem;align-items:center;margin:1rem 0}.big{font-size:2.4rem;font-weight:700}
table{border-collapse:collapse}td{padding:.25rem .8rem .25rem 0;vertical-align:top}
.card{border:1px solid #dde2ea;border-radius:8px;padding:.8rem 1rem;margin:1rem 0}
.card h3{margin:.1rem 0 .4rem;font-size:1.05rem}.meta{color:#5b6475;font-size:.9rem}
blockquote{margin:.6rem 0;padding:.4rem .8rem;background:#f5f7fa;border-left:3px solid #9aa5b8;color:#33394a}
.sev{display:inline-block;padding:.05rem .5rem;border-radius:99px;font-size:.8rem;font-weight:600;color:#fff}
.high{background:#c0392b}.medium{background:#d68910}.low{background:#7f8c8d}
.grade-low{color:#1e8449}.grade-moderate{color:#b9770e}.grade-high,.grade-very-high{color:#c0392b}
"""


def to_html(result: Result, lang: str = "en") -> str:
    t = TEXT[lang]
    prepare(result, lang)
    doc = result.document
    e = html.escape
    parts = [
        f"<!doctype html><html lang='{lang}'><head><meta charset='utf-8'>",
        "<meta name='viewport' content='width=device-width,initial-scale=1'>",
        f"<title>{e(t['title'])}: {e(doc.title)}</title><style>{_CSS}</style></head><body>",
        f"<h1>{e(t['title'])}: {e(doc.title)}</h1>",
        f"<p class='note'>{e(t['disclaimer'])}</p>",
        f"<div class='score'><div class='big grade-{result.grade.replace(' ', '-')}'>{result.index}</div>",
        f"<div>{e(t['index'])} / 100<br><b>{e(t['grade'][result.grade])}</b></div></div>",
        "<table>",
        f"<tr><td>{e(t['read_as'])}</td><td>{e(_party_name(result, lang))}</td></tr>",
        f"<tr><td>{e(t['parties'])}</td><td>{e(', '.join(doc.parties) or '-')}</td></tr>",
        f"<tr><td>{e(t['clauses'])}</td><td>{len(doc.clauses)}</td></tr>",
        f"<tr><td>{e(t['engine'])}</td><td>{e(result.engine)}</td></tr>",
        "</table>",
    ]
    if not result.findings:
        parts.append(f"<p>{e(t['none'])}</p>")
    groups = [
        (t["fix_first"], [f for f in result.findings if f.severity == "high"]),
        (t["other"], [f for f in result.findings if f.severity != "high"]),
    ]
    for heading, items in groups:
        if not items:
            continue
        parts.append(f"<h2>{e(heading)}</h2>")
        for f in items:
            where = f"{t['clause']} {f.clause_label}" + (f", {t['page']} {f.page}" if f.page and doc.pages > 1 else "")
            parts.append(
                f"<div class='card'><h3>{e(_title(f.risk, lang))}</h3>"
                f"<div class='meta'><span class='sev {f.severity}'>{e(t['sev'][f.severity])}</span> {e(where)}</div>"
                f"<blockquote>{e(mask(f.evidence))}</blockquote>"
                f"<p><b>{e(t['means'])}:</b> {e(f.explanation)}</p>"
                f"<p><b>{e(t['ask'])}:</b> {e(f.ask)}</p></div>"
            )
    if result.gaps:
        parts.append(f"<h2>{e(t['gaps'])}</h2><ul>")
        parts += [f"<li>{e(g.explanation)}</li>" for g in result.gaps]
        parts.append("</ul>")
    if result.favourable:
        parts.append(f"<h2>{e(t['favourable'])}</h2><p>{e(t['fav_note'])}</p><ul>")
        parts += [
            f"<li>{e(_title(f.risk, lang))} ({e(t['clause'])} {e(f.clause_label)})</li>" for f in result.favourable
        ]
        parts.append("</ul>")
    parts.append("</body></html>")
    return "\n".join(parts)


def to_json(result: Result, lang: str = "en") -> str:
    prepare(result, lang)
    data = result.to_dict()
    for f in data["findings"] + data["favourable"]:
        f["title"] = _title(f["risk"], lang)
        f["evidence"] = mask(f["evidence"])
    data["language"] = lang
    return json.dumps(data, ensure_ascii=False, indent=2)


def write_reports(result: Result, out_dir: str | Path, lang: str = "en") -> dict[str, Path]:
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    paths = {"md": out / "report.md", "html": out / "report.html", "json": out / "report.json"}
    paths["md"].write_text(to_markdown(result, lang) + "\n", encoding="utf-8")
    paths["html"].write_text(to_html(result, lang) + "\n", encoding="utf-8")
    paths["json"].write_text(to_json(result, lang) + "\n", encoding="utf-8")
    return paths
