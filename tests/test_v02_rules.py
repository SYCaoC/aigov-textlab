"""Rules added in codebook / lexicon v0.2 after the 2026-11-08 blind validation."""
import pandas as pd

from aigov.hedging import HedgeAnalyzer
from aigov.segment import strip_inline_furniture
from aigov.validation import rematch

HA = HedgeAnalyzer()


def _clauses(rows):
    df = pd.DataFrame(rows, columns=["para", "text"])
    df.insert(0, "doc_id", "d")
    df.insert(0, "clause_id", [f"d::{i:04d}" for i in range(len(df))])
    df["heading"] = None
    return HA.annotate(df)


def test_acknowledgement_is_zero_and_strongest_marker_wins():
    assert HA.analyze("We recognize the potential of AI.")["modal_primary"] == 0
    r = HA.analyze("We call on organizations to act. We also commit to develop proposals.")
    assert r["modal_primary"] == 2 and r["modal_first"] == 1
    assert HA.analyze("Each Party undertakes to adopt measures.")["modal_primary"] == 3
    assert HA.analyze("We aim to strengthen cooperation.")["modal_primary"] == 2


def test_chapeau_unnumbered_lowercase_items():
    c = _clauses([(None, "We are taking concrete steps to:"),
                  (None, "support Ukraine for as long as it takes;"),
                  (None, "drive the transition to clean energy;"),
                  (None, "The economy grew strongly last year.")])
    assert c["modal_primary"].tolist() == [2, 2, 2, 0]
    assert c["modal_source"].tolist()[1:3] == ["chapeau", "chapeau"]


def test_chapeau_numbered_objectives_and_own_marker_first():
    c = _clauses([("7", "To achieve our goal, we will pursue the following objectives:"),
                  ("1", "Close all digital divides;"),
                  ("2", "Expand inclusion in the digital economy;"),
                  ("8", "We note the report of the Secretary-General."),
                  ("9", "We commit to:"),
                  ("a", "Call on governments to support assessments;"),
                  ("b", "Develop common standards;")])
    assert c["modal_primary"].tolist() == [2, 2, 2, 0, 2, 1, 2]


def test_letter_items_with_dot():
    c = _clauses([(None, "Each Party shall ensure that providers, where applicable:"),
                  (None, "a. apply sufficient preventive measures;"),
                  (None, "b. document and keep the records.")])
    assert c["modal_primary"].tolist() == [3, 3, 3]


def test_inline_furniture():
    assert strip_inline_furniture("agreed terms 24-15616 15/16 A/79/L.2 and capacity") == "agreed terms and capacity"
    assert strip_inline_furniture("resolution 75/1 of 2020") == "resolution 75/1 of 2020"


def test_rematch_by_text_after_resegmentation():
    labels = pd.DataFrame({"clause_id": ["d::0005"], "doc_id": ["d"], "text": ["Develop common standards;"]})
    clauses = pd.DataFrame({"clause_id": ["d::0001", "d::0002"], "doc_id": ["d", "d"],
                            "text": ["Close all digital divides;", "Develop common  standards;"]})
    m = rematch(labels, clauses)
    assert m.loc[0, "clause_id"] == "d::0002" and m.loc[0, "match"] == "exact"


def test_v03_rules_are_opt_in():
    from aigov.hedging import HedgeAnalyzer
    v2, v3 = HedgeAnalyzer(rules="0.2"), HedgeAnalyzer(rules="0.3")
    hedged = "Each Party shall, in accordance with its domestic law, ensure transparency."
    assert v2.analyze(hedged)["modal_primary"] == 3 and v3.analyze(hedged)["modal_primary"] == 2
    emb = "We recognize that Internet governance must remain global."
    assert v2.analyze(emb)["modal_primary"] == 3 and v3.analyze(emb)["modal_primary"] == 0
    assert v3.analyze("Rights may be affected by such systems.")["modal_primary"] == 0
    assert v3.analyze("We request the Secretary-General to report.")["modal_primary"] == 2
