"""Segmentation rules decided after the check of 7 December 2026 (report/tables/segmentation_check/README.md)."""

from aigov.segmentation import segment_text

REGULATION = """
# REGULATION (EU) 2099/1 OF THE EUROPEAN PARLIAMENT AND OF THE COUNCIL

- (1) The purpose of this Regulation is to improve the internal market.

- (2) Member States should cooperate closely.

HAVE ADOPTED THIS REGULATION:

## CHAPTER I

# _Article 1_

# **Subject matter**

1. This Regulation lays down rules on AI systems.

# _Article 2_

# **Prohibited practices**

1. The following practices shall be prohibited:

- (a) the use of a system that deploys subliminal techniques;

- (h) the use of remote identification, unless strictly necessary for one of the following objectives:

   - (i) the targeted search for victims;

   - (ii) the prevention of a threat;

- (b) the placing on the market of a system that exploits vulnerabilities;

ELI: http://data.europa.eu/eli/reg/2099/1/oj

EN

OJ L, 12.7.2099

2. Member States shall notify the Commission of their rules.

The Commission shall publish the notifications.

# _Article 3_

# **Entry into force**

This Regulation shall enter into force on the twentieth day following its publication.

## _ANNEX I_

# **List of criminal offences**

- terrorism,

- trafficking in human beings,
"""


def by_text(rows, start):
    return next(r for r in rows if r["text"].startswith(start))


def test_recitals_are_preamble():
    rows = segment_text(REGULATION, "REG")
    assert by_text(rows, "Member States should cooperate")["clause_type"] == "preamble"
    assert by_text(rows, "HAVE ADOPTED")["clause_type"] == "preamble"


def test_articles_paragraphs_and_headings():
    rows = segment_text(REGULATION, "REG")
    r = by_text(rows, "Member States shall notify")
    assert (r["article"], r["para"], r["heading"]) == ("2", "2", "Article 2 – Prohibited practices")
    # an unnumbered subparagraph keeps the number of its paragraph
    assert by_text(rows, "The Commission shall publish")["para"] == "2"


def test_list_items_point_to_their_lead_in():
    rows = segment_text(REGULATION, "REG")
    lead = by_text(rows, "The following practices shall be prohibited")
    h = by_text(rows, "the use of remote identification")
    assert by_text(rows, "the use of a system that deploys")["cap_id"] == lead["clause_id"]
    assert by_text(rows, "the targeted search")["cap_id"] == h["clause_id"]
    # after a nested list, the next letter item goes back to the first lead-in
    assert by_text(rows, "the placing on the market")["cap_id"] == lead["clause_id"]


def test_page_furniture_is_removed():
    text = " ".join(r["text"] for r in segment_text(REGULATION, "REG"))
    assert "ELI:" not in text and "OJ L" not in text


def test_annex_is_labelled_and_not_operative():
    rows = segment_text(REGULATION, "REG", min_words=1)
    r = by_text(rows, "trafficking in human beings")
    assert (r["clause_type"], r["annex"], r["article"]) == ("annex", "I", None)


def test_signature_formula_and_article_title_in_list_are_not_clauses():
    treaty = """
## **Preamble**

The member States of the Council of Europe and the other signatories hereto,

Have agreed as follows:

## **Article 1 – Object**

- 1 Each Party shall adopt measures.

   - **Article 2 – Conference of the Parties**

- 1 The Conference of the Parties shall be composed of representatives of the Parties.

## **Article 3 – Final clause**

- 1 This Convention shall enter into force on the first day of the month.

In witness whereof the undersigned, being duly authorised thereto, have signed this Convention.
"""
    rows = segment_text(treaty, "T")
    assert not any(r["text"].startswith("Article 2") for r in rows)
    assert by_text(rows, "The Conference of the Parties")["heading"] == "Article 2 – Conference of the Parties"
    assert by_text(rows, "In witness whereof")["clause_type"] == "noise"
    assert by_text(rows, "The member States")["clause_type"] == "preamble"
