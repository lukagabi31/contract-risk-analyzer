import pytest

from cra import extract
from cra.parties import actor, detect_parties, side

PARTIES = ["Provider", "Customer"]


def test_detect_parties_from_definitions():
    text = 'This Agreement is between Acme Ltd (the "Provider") and Beta (the "Customer"). The "Services" are ...'
    assert detect_parties(text) == ["Provider", "Customer"]


def test_detect_you_and_we():
    assert detect_parties("You may cancel. We may change these terms.") == ["you", "we"]


@pytest.mark.parametrize(
    "sentence, anchor_word, expected",
    [
        ("The Provider may terminate this Agreement at any time.", "terminate", "Provider"),
        ("Either party may terminate this Agreement at any time.", "terminate", "mutual"),
        ("Neither party shall be liable for indirect loss.", "liable", "mutual"),
        ("This Agreement may be terminated by the Provider at any time.", "terminated", "Provider"),
        ("In no event shall the Provider be liable for any damages.", "liable", "Provider"),
        ("The Customer agrees that the Provider may change the Fees.", "change", "Provider"),
        ("Provider's liability shall not exceed EUR 100.", "liability", "Provider"),
        ("Customer shall buy exclusively from Provider and shall not sell competing goods.", "shall not", "Customer"),
    ],
)
def test_actor(sentence, anchor_word, expected):
    assert actor(sentence, PARTIES, sentence.index(anchor_word)) == expected


def test_side():
    assert side("Provider", "Customer", PARTIES) == "them"
    assert side("Customer", "Customer", PARTIES) == "you"
    assert side("mutual", "Customer", PARTIES) == "mutual"
    assert side("Provider", None, PARTIES) == "unknown"
    assert side("we", "you", ["you", "we"]) == "them"


def test_notice_days():
    s = "renews for successive twelve (12) month periods unless notice is given at least ninety (90) days before end"
    assert extract.notice_days(s) == 90
    assert extract.notice_days("on fourteen (14) days' notice") == 14
    assert extract.notice_days("within 30 days of the invoice date") is None


def test_rate_is_annualised_and_ignores_monthly_rent():
    assert extract.rate("interest at 3% per month") == (3.0, "month", 36.5)
    assert extract.rate("a late charge of 1% of the monthly rent for each day of delay")[:2] == (1.0, "day")
    assert extract.rate("interest of 8% per annum") == (8.0, "year", 8.0)


def test_money_place_durations():
    assert extract.money("limited to EUR 1,500 and USD 20") == [("EUR", 1500.0), ("USD", 20.0)]
    assert extract.place("the courts of the city of Batumi shall have exclusive jurisdiction") == "Batumi"
    assert extract.place("binding arbitration in Wilmington, Delaware") == "Wilmington, Delaware"
    assert extract.longest_days("one hundred and twenty (120) days") == 120
    assert extract.human_days(365) == "1 year" and extract.human_days(90) == "3 months"
