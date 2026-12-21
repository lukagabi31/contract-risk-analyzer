"""Command line: cra risks | clauses | analyze | eval | samples | serve."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from . import __version__
from .engine import analyze, analyze_llm
from .evaluate import ABLATIONS, evaluate, load, rules_predictor
from .explain import explain_gap
from .ingest import IngestError, read_pages
from .report import write_reports
from .rules import RULES
from .segment import segment
from .types import SEVERITY_RANK

DISCLAIMER = "Automated review, not legal advice."


def _llm(args):
    from .llm import LLMEngine, get_provider

    return LLMEngine(get_provider(args.model), Path(args.cache) if args.cache else None)


def cmd_risks(args) -> int:
    for r in RULES:
        print(f"{r.key:24} {r.title}")
        print(f"{'':24} {r.title_ka}")
    return 0


def cmd_clauses(args) -> int:
    doc = segment(read_pages(args.file), Path(args.file).name)
    print(f"{doc.title}: {len(doc.clauses)} clauses, {doc.pages} page(s)")
    for c in doc.clauses:
        text = c.text.replace("\n", " ")
        print(f"  [{c.id:>4}] {c.label[:40]:40} p{c.page}  {text[:70]}{'...' if len(text) > 70 else ''}")
    return 0


def cmd_analyze(args) -> int:
    doc = segment(read_pages(args.file), Path(args.file).name)
    result = analyze_llm(doc, _llm(args), args.party) if args.engine == "llm" else analyze(doc, args.party)
    side = result.party or "not set (use --party)"
    print(f"{doc.title}: {len(doc.clauses)} clauses, read as {side}")
    print(f"Risk index {result.index}/100 ({result.grade})  |  {DISCLAIMER}")
    for f in result.findings:
        print(f"  {f.severity.upper():7} {f.clause_label[:28]:28} {f.risk}")
    for g in result.gaps:
        print(f"  {'MISSING':7} {'':28} {explain_gap(g).explanation}")
    if result.favourable:
        print("  in your favour: " + ", ".join(sorted({f.risk for f in result.favourable})))
    if args.out:
        paths = write_reports(result, args.out, args.lang)
        print("reports: " + ", ".join(str(p) for p in paths.values()))
    if args.fail_on:
        worst = max((SEVERITY_RANK[f.severity] for f in result.findings), default=-1)
        if worst >= SEVERITY_RANK[args.fail_on]:
            return 2
    return 0


def _print_eval(name: str, res: dict) -> None:
    m = res["micro"]
    print(
        f"  {name:14} micro P {m['precision']:.3f}  R {m['recall']:.3f}  F1 {m['f1']:.3f}"
        f"  |  macro F1 {res['macro_f1']:.3f}"
        f"  |  exact {res['exact_match']:.3f}  |  false alarms on clean clauses {res['false_alarm_rate']:.3f}"
    )


def cmd_eval(args) -> int:
    report: dict = {}
    status = 0
    for path in args.gold:
        items = load(path)
        print(f"{path}: {len(items)} clauses, {sum(bool(i['labels']) for i in items)} with risks")
        if args.engine == "llm":
            engine = _llm(args)
            res = evaluate(items, engine.labels)
            _print_eval(engine.name, res)
            report[path] = {engine.name: res}
        else:
            runs = ABLATIONS if args.ablation else {"full": ABLATIONS["full"]}
            report[path] = {}
            for name, opts in runs.items():
                res = evaluate(items, rules_predictor(opts))
                _print_eval(name, res)
                report[path][name] = res
        main = next(iter(report[path].values()))
        if args.per_label:
            for key, v in main["per_label"].items():
                print(
                    f"    {key:24} P {v['precision']:.2f}  R {v['recall']:.2f}  F1 {v['f1']:.2f}"
                    f"  (tp {v['tp']}, fp {v['fp']}, fn {v['fn']})"
                )
        if args.errors:
            for e in main["errors"]:
                print(f"    {e['id']} [{e['party']}] gold {e['gold']} pred {e['pred']}: {e['text'][:110]}")
        if args.min_f1 is not None and main["micro"]["f1"] < args.min_f1:
            print(f"  FAIL: micro F1 {main['micro']['f1']:.3f} < {args.min_f1}")
            status = 1
    if args.json:
        Path(args.json).parent.mkdir(parents=True, exist_ok=True)
        Path(args.json).write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return status


SAMPLES = {
    "saas-subscription": "Customer",
    "residential-lease": "Tenant",
    "freelance-services": "Contractor",
    "freelance-services-balanced": "Contractor",
}


def cmd_samples(args) -> int:
    from .pdfwrite import write_pdf

    root = Path(args.data)
    for name, party in SAMPLES.items():
        pdf = write_pdf(root / f"{name}.txt", root / "pdf" / f"{name}.pdf")
        result = analyze(segment(read_pages(pdf), pdf.name), party)
        for lang in ("en", "ka"):
            write_reports(result, Path(args.out) / name / lang, lang)
        print(f"{pdf}  ->  risk index {result.index} ({result.grade}), {len(result.findings)} findings as {party}")
    return 0


def cmd_serve(args) -> int:
    from .web import serve

    serve(args.host, args.port)
    return 0


def build_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(prog="cra", description=f"Find risky clauses in contracts. {DISCLAIMER}")
    ap.add_argument("--version", action="version", version=f"cra {__version__}")
    sub = ap.add_subparsers(dest="cmd", required=True)

    sub.add_parser("risks", help="list the risk types").set_defaults(func=cmd_risks)

    p = sub.add_parser("clauses", help="show how a contract is split into clauses")
    p.add_argument("file")
    p.set_defaults(func=cmd_clauses)

    def llm_args(p):
        p.add_argument("--engine", choices=["rules", "llm"], default="rules")
        p.add_argument("--model", default="openai:gpt-4o-mini", help="vendor:model for --engine llm")
        p.add_argument("--cache", default=".cache/llm", help="cache directory for model answers ('' to disable)")

    p = sub.add_parser("analyze", help="analyze a contract (PDF, TXT or MD)")
    p.add_argument("file")
    p.add_argument("--party", help="your side, as the contract names it (Customer, Tenant, Contractor, you ...)")
    p.add_argument("--lang", choices=["en", "ka"], default="en", help="report language")
    p.add_argument("--out", help="write report.md, report.html and report.json here")
    p.add_argument("--fail-on", choices=["low", "medium", "high"], help="exit with code 2 if a finding is this severe")
    llm_args(p)
    p.set_defaults(func=cmd_analyze)

    p = sub.add_parser("eval", help="evaluate against hand-labelled clauses")
    p.add_argument("gold", nargs="+")
    p.add_argument("--ablation", action="store_true", help="also run without direction logic and without exclusions")
    p.add_argument("--per-label", action="store_true")
    p.add_argument("--errors", action="store_true", help="print every misclassified clause")
    p.add_argument("--min-f1", type=float, help="fail if micro F1 is below this")
    p.add_argument("--json", help="write the full results here")
    llm_args(p)
    p.set_defaults(func=cmd_eval)

    p = sub.add_parser("samples", help="rebuild the sample PDFs and reports")
    p.add_argument("--data", default="data/contracts")
    p.add_argument("--out", default="reports/sample")
    p.set_defaults(func=cmd_samples)

    p = sub.add_parser("serve", help="local web page for uploading a contract")
    p.add_argument("--host", default="127.0.0.1")
    p.add_argument("--port", type=int, default=8765)
    p.set_defaults(func=cmd_serve)
    return ap


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        return args.func(args)
    except IngestError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
