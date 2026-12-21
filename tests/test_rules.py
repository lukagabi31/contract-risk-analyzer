"""One positive and one look-alike negative per risk type, plus direction flips."""

import pytest

from cra.engine import Options, labels_for_text
from cra.rules import RULES

S = ["Provider", "Customer"]
F = ["Client", "Contractor"]
L = ["Landlord", "Tenant"]
C = ["you", "we"]

CASES = [
    # (parties, party, text, expected labels)
    (S, "Customer", "The Provider may change the Fees at any time.", {"unilateral_change"}),
    (S, "Customer", "The Fees may only be changed with the written agreement of both parties.", set()),
    (S, "Customer", "The Provider may terminate this Agreement for any reason.", {"termination_convenience"}),
    (S, "Customer", "The Provider may terminate if the Customer fails to pay within 30 days of notice.", set()),
    (S, "Customer", "This Agreement renews automatically for one-year terms.", {"auto_renewal"}),
    (S, "Customer", "This Agreement does not renew.", set()),
    (S, "Customer", "If the Customer cancels early, an early termination fee of USD 500 applies.", {"lock_in"}),
    (S, "Customer", "The Customer may cancel at any time and receives a pro-rata refund.", set()),
    (L, "Tenant", "The deposit is non-refundable.", {"non_refundable"}),
    (L, "Tenant", "Late rent incurs a late fee of 2% per day.", {"penalty"}),
    (L, "Landlord", "The Tenant shall pay a late fee of 2% per day.", set()),
    (F, "Contractor", "The Client shall pay invoices within ninety (90) days.", {"slow_payment"}),
    (F, "Contractor", "The Client shall pay invoices within fourteen (14) days.", set()),
    (S, "Customer", "The Provider's liability shall not exceed EUR 50.", {"liability_cap"}),
    (S, "Provider", "The Provider's liability shall not exceed EUR 50.", set()),
    (F, "Contractor", "The Contractor's liability shall be unlimited.", {"unlimited_liability"}),
    (S, "Customer", "The Customer shall indemnify the Provider against any and all claims.", {"indemnity"}),
    (S, "Customer", "Each party shall indemnify the other for its own breach.", set()),
    (
        F,
        "Contractor",
        "The Contractor assigns to the Client all intellectual property in anything it creates during the term.",
        {"ip_assignment"},
    ),
    (
        F,
        "Contractor",
        "Upon full payment, the Contractor assigns the copyright in the Deliverables to the Client.",
        set(),
    ),
    (
        F,
        "Contractor",
        "For two years after termination, the Contractor shall not work for any competitor of the Client.",
        {"non_compete"},
    ),
    (C, "you", "We may share your personal data with third parties for marketing.", {"data_use"}),
    (C, "you", "We share only anonymised, aggregated statistics with partners.", set()),
    (S, "Customer", "The courts of Delaware shall have exclusive jurisdiction.", {"dispute_forum"}),
    (S, "Customer", "This Agreement is governed by the laws of Georgia.", set()),
    (C, "you", "You waive any right to a jury trial.", {"rights_waiver"}),
    (S, "Customer", "The Services are provided as is.", {"warranty_disclaimer"}),
    (S, "Customer", "The Provider may assign this Agreement without the Customer's consent.", {"assignment_free"}),
    (S, "Customer", "Neither party may assign this Agreement without the other's consent.", set()),
]


@pytest.mark.parametrize("parties, party, text, expected", CASES)
def test_rule_cases(parties, party, text, expected):
    assert labels_for_text(text, parties, party) == expected


def test_every_rule_has_a_positive_case():
    covered = set().union(*(c[3] for c in CASES))
    assert covered == {r.key for r in RULES}


def test_direction_flips_with_the_reader():
    text = "The Contractor shall indemnify the Client against any and all claims."
    assert labels_for_text(text, F, "Contractor") == {"indemnity"}
    assert labels_for_text(text, F, "Client") == set()


def test_without_direction_everything_is_flagged():
    text = "The Provider's liability shall not exceed EUR 50."
    assert labels_for_text(text, S, "Provider", Options(direction=False)) == {"liability_cap"}
