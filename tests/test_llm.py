import json

from cra.engine import analyze_llm
from cra.llm import LLMEngine, ProviderError, get_provider, parse_response
from cra.segment import segment


class FakeProvider:
    name = "fake:model"

    def __init__(self, answer):
        self.answer = answer
        self.prompts = []

    def complete(self, system, user):
        self.prompts.append(user)
        return self.answer


def test_parse_response_validates_schema():
    raw = (
        'Sure! {"risks": [{"risk": "penalty", "severity": "HIGH", "evidence": "2% per day"},'
        ' {"risk": "made_up", "severity": "high"}, {"risk": "penalty", "severity": "low"}, "junk",'
        ' {"risk": "indemnity", "severity": "extreme"}]}'
    )
    items = parse_response(raw)
    assert [(i["risk"], i["severity"]) for i in items] == [("penalty", "high"), ("indemnity", "medium")]
    assert parse_response("no json here") == []
    assert parse_response("{broken") == []


def test_engine_caches_answers(tmp_path):
    answer = json.dumps({"risks": [{"risk": "lock_in", "severity": "high", "evidence": "x", "explanation": "y"}]})
    provider = FakeProvider(answer)
    engine = LLMEngine(provider, tmp_path)
    item = {"text": "All fees are non-cancellable.", "parties": ["Provider", "Customer"], "party": "Customer"}
    assert engine.labels(item) == {"lock_in"}
    assert engine.labels(item) == {"lock_in"}
    assert engine.calls == 1
    assert "The person signing is: Customer" in provider.prompts[0]


def test_analyze_llm_builds_a_result():
    doc = segment(
        ['An agreement between A (the "Provider") and B (the "Customer").\n1. FEES\nAll fees are final.'], "t"
    )
    answer = json.dumps(
        {"risks": [{"risk": "non_refundable", "severity": "medium", "evidence": "final", "explanation": "No refunds."}]}
    )
    result = analyze_llm(doc, LLMEngine(FakeProvider(answer)), "Customer")
    assert result.engine == "llm:fake:model"
    assert {f.risk for f in result.findings} == {"non_refundable"}


def test_provider_spec_errors(monkeypatch):
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    import pytest

    with pytest.raises(ProviderError):
        get_provider("gpt-4o")
    with pytest.raises(ProviderError):
        get_provider("nobody:model")
    with pytest.raises(ProviderError, match="OPENAI_API_KEY"):
        get_provider("openai:gpt-4o-mini").complete("s", "u")
