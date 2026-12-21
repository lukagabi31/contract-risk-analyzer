import pytest

from cra.ingest import IngestError, read_bytes, read_pages, text_pages
from cra.pdfwrite import to_pdf
from cra.segment import segment, split_sentences

CONTRACT = """SERVICE AGREEMENT

This Agreement is made between Acme Ltd (the "Provider") and Beta LLC (the "Customer").

1. FEES
1.1 The Customer shall pay the Fees within
30 days of the invoice date.
1.2 The Provider may increase the Fees at any time.
2. Term and Termination
2.1 Either party may terminate this Agreement on 30 days' notice.
Section 3. Liability
In no event shall the Provider be liable for indirect damages.
"""


def test_segment_numbers_headings_and_wrapped_lines():
    doc = segment(text_pages(CONTRACT), "t")
    assert doc.title == "Service Agreement"
    labels = [c.label for c in doc.clauses]
    assert labels == ["Preamble", "1.1 Fees", "1.2 Fees", "2.1 Term and Termination", "3 Liability"]
    # "30 days of the invoice date." starts a line but is not clause 30.
    assert doc.clauses[1].text.endswith("within 30 days of the invoice date.")


def test_numbers_must_follow_in_order():
    doc = segment(["1. A\nThe first clause text\n5 apples are not a clause\n2. B\nSecond."], "t")
    assert [c.number for c in doc.clauses] == ["1", "2"]
    assert "5 apples" in doc.clauses[0].text


def test_sentence_split_keeps_abbreviations():
    parts = split_sentences("Pay e.g. by card. The Provider Ltd. may stop; Customer may not.")
    assert parts == ["Pay e.g. by card.", "The Provider Ltd. may stop;", "Customer may not."]


def test_hyphenated_line_breaks():
    pages = text_pages("The deposit is non-\nrefundable. Termi-\nnation is possible.")
    assert "non-refundable" in pages[0]
    assert "Termination" in pages[0]


def test_pdf_round_trip_matches_text(contracts):
    text = (contracts / "freelance-services.txt").read_text(encoding="utf-8")
    from_pdf = segment(read_bytes(to_pdf(text), "x.pdf"), "x")
    from_txt = segment(text_pages(text), "x")
    assert [c.label for c in from_pdf.clauses] == [c.label for c in from_txt.clauses]


def test_pdf_without_text_layer_is_reported():
    with pytest.raises(IngestError, match="scan"):
        read_bytes(to_pdf(""), "empty.pdf")


def test_unsupported_and_missing_files(tmp_path):
    with pytest.raises(IngestError):
        read_pages(tmp_path / "nope.pdf")
    bad = tmp_path / "a.docx"
    bad.write_bytes(b"x")
    with pytest.raises(IngestError, match="unsupported"):
        read_pages(bad)
