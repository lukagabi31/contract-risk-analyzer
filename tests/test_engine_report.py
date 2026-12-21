import json

from cra.engine import analyze, score
from cra.explain import explain
from cra.ingest import read_pages
from cra.report import mask, to_html, to_json, to_markdown
from cra.segment import segment
from cra.types import Finding, Gap


def run(contracts, name, party):
    return analyze(segment(read_pages(contracts / f"{name}.txt"), name), party)


def test_risky_freelance_contract(contracts):
    result = run(contracts, "freelance-services", "Contractor")
    found = {f.risk for f in result.findings}
    assert {"ip_assignment", "non_compete", "unlimited_liability", "slow_payment", "termination_convenience"} <= found
    assert result.grade == "very high"


def test_balanced_version_is_clean(contracts):
    result = run(contracts, "freelance-services-balanced", "Contractor")
    assert result.findings == [] and result.gaps == [] and result.index == 0


def test_reading_as_the_other_side_changes_the_result(contracts):
    as_client = run(contracts, "freelance-services", "Client")
    risks = {f.risk for f in as_client.findings}
    assert "unlimited_liability" not in risks and "non_compete" not in risks
    assert "unlimited_liability" in {f.risk for f in as_client.favourable}


def test_saas_contract_findings_and_params(contracts):
    result = run(contracts, "saas-subscription", "Customer")
    by_risk = {f.risk: f for f in result.findings}
    assert by_risk["auto_renewal"].params == {"notice_days": 90.0, "term_days": 360.0}
    assert by_risk["penalty"].params["annual"] == 36.5
    assert by_risk["dispute_forum"].params["place"] == "Wilmington, Delaware"
    assert "no_exit_for_you" in {g.key for g in result.gaps}


def test_score_counts_each_risk_type_once():
    f = Finding("penalty", "high", "c1", "1", "x")
    assert score([f], []) == score([f, f], [])
    assert score([], []) == (0, "low")
    assert score([], [Gap("no_governing_law", "low")])[0] == 3


def test_explanations_use_numbers():
    f = Finding("auto_renewal", "high", "c1", "3.2", "x", params={"notice_days": 90, "term_days": 365})
    assert "for another year" in explain(f, "Customer", "en").explanation
    assert "3 months before the end" in f.explanation
    assert "3 თვით" in explain(f, "Customer", "ka").explanation


def test_georgian_names_take_the_dative_case():
    f = Finding("indemnity", "high", "c1", "6.3", "x", actor="Provider")
    assert "მომწოდებელს ზარალი" in explain(f, "Customer", "ka").explanation


def test_reports_have_disclaimer_and_escape_html(contracts):
    result = run(contracts, "saas-subscription", "Customer")
    result.findings[0].evidence = "<script>alert(1)</script> call +995 555 123 456 or a@b.ge"
    html = to_html(result, "en")
    assert "not legal advice" in html and "<script>" not in html
    md = to_markdown(result, "ka")
    assert "არა იურიდიული რჩევა" in md
    data = json.loads(to_json(result, "en"))
    assert data["disclaimer"] and data["risk_index"] == result.index
    assert "[phone]" in data["findings"][0]["evidence"] and "[email]" in data["findings"][0]["evidence"]


def test_mask():
    assert mask("mail me at x.y@z.com or +1 (555) 010-9999") == "mail me at [email] or [phone]"
