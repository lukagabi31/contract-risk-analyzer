"""Clause-level evaluation against hand-labelled gold sets."""

from __future__ import annotations

import json
from collections import Counter
from collections.abc import Callable
from pathlib import Path

from .engine import Options, labels_for_text
from .rules import RULES

Predictor = Callable[[dict], set[str]]


def load(path: str | Path) -> list[dict]:
    items = []
    for n, line in enumerate(Path(path).read_text(encoding="utf-8").splitlines(), 1):
        if not line.strip():
            continue
        item = json.loads(line)
        for key in ("id", "parties", "party", "text", "labels"):
            if key not in item:
                raise ValueError(f"{path}:{n}: missing {key!r}")
        unknown = set(item["labels"]) - {r.key for r in RULES}
        if unknown:
            raise ValueError(f"{path}:{n}: unknown labels {sorted(unknown)}")
        items.append(item)
    return items


def rules_predictor(options: Options | None = None) -> Predictor:
    return lambda item: labels_for_text(item["text"], list(item["parties"]), item["party"], options)


def _prf(tp: int, fp: int, fn: int) -> dict:
    p = tp / (tp + fp) if tp + fp else 0.0
    r = tp / (tp + fn) if tp + fn else 0.0
    f = 2 * p * r / (p + r) if p + r else 0.0
    return {"precision": round(p, 3), "recall": round(r, 3), "f1": round(f, 3), "tp": tp, "fp": fp, "fn": fn}


def evaluate(items: list[dict], predict: Predictor) -> dict:
    tp, fp, fn = Counter(), Counter(), Counter()
    exact = 0
    clean_total = clean_flagged = 0
    errors = []
    for item in items:
        gold, pred = set(item["labels"]), predict(item)
        for k in gold & pred:
            tp[k] += 1
        for k in pred - gold:
            fp[k] += 1
        for k in gold - pred:
            fn[k] += 1
        exact += gold == pred
        if not gold:
            clean_total += 1
            clean_flagged += bool(pred)
        if gold != pred:
            errors.append(
                {
                    "id": item["id"],
                    "party": item["party"],
                    "gold": sorted(gold),
                    "pred": sorted(pred),
                    "text": item["text"],
                }
            )
    per_label = {r.key: _prf(tp[r.key], fp[r.key], fn[r.key]) for r in RULES if tp[r.key] + fp[r.key] + fn[r.key]}
    micro = _prf(sum(tp.values()), sum(fp.values()), sum(fn.values()))
    support = [k for k in per_label if per_label[k]["tp"] + per_label[k]["fn"]]
    macro = round(sum(per_label[k]["f1"] for k in support) / len(support), 3) if support else 0.0
    return {
        "items": len(items),
        "micro": micro,
        "macro_f1": macro,
        "exact_match": round(exact / len(items), 3) if items else 0.0,
        "clean_clauses": clean_total,
        "false_alarm_rate": round(clean_flagged / clean_total, 3) if clean_total else 0.0,
        "per_label": per_label,
        "errors": errors,
    }


ABLATIONS = {
    "full": Options(),
    "no-direction": Options(direction=False),
    "no-excludes": Options(excludes=False),
}
