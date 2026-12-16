import pandas as pd
import pytest

from aigov.review import apply_review, flag_for_review, review_sheet


def clauses():
    return pd.DataFrame({
        "clause_id": ["a1", "a2", "a3", "a4", "a5", "b1"],
        "doc_id": ["A", "A", "A", "A", "A", "B"],
        "clause_type": ["operative", "operative", "operative", "operative", "preamble", "operative"],
        "modal_primary": [3, 3, 3, 2, 3, 1],
        "modal_terms": ["must", "shall; must", "decides", "should", "must", "encourages"],
        "text": ["AI must be inclusive.", "Each Party shall and must ...", "Decides to convene ...",
                 "States should ...", "Recognizing that AI must ...", "Encourages ..."],
    })


def test_flags_must_only_and_decides_among_binding_operative_clauses():
    f = flag_for_review(clauses())
    assert dict(zip(f["clause_id"], f["review_reason"])) == {"a1": "must_only", "a3": "decides"}


def test_whole_document_adds_every_operative_clause():
    f = flag_for_review(clauses(), documents=["B"])
    assert set(f["clause_id"]) == {"a1", "a3", "b1"}


def test_review_sheet_hides_scores(tmp_path):
    p = review_sheet(flag_for_review(clauses()), tmp_path / "sheet.csv")
    sheet = pd.read_csv(p)
    assert "modal_primary" not in sheet and "modal_terms" not in sheet
    assert {"code_strength", "procedural"} <= set(sheet.columns) and len(sheet) == 2


def test_apply_review_replaces_scores_and_handles_procedural():
    codes = pd.DataFrame({"clause_id": ["a1", "a3"], "code_clause_type": ["operative", "operative"],
                          "code_strength": [0, 3], "procedural": [0, 1]})
    out = apply_review(clauses(), codes).set_index("clause_id")
    assert out.loc["a1", "strength_reviewed"] == 0 and not out.loc["a1", "binding_reviewed"]
    assert out.loc["a3", "strength_reviewed"] == 3 and not out.loc["a3", "binding_reviewed"]
    assert out.loc["a2", "binding_reviewed"] and not out.loc["a2", "reviewed"]


def test_apply_review_drops_clauses_coded_as_not_operative():
    codes = pd.DataFrame({"clause_id": ["a1"], "code_clause_type": ["preamble"], "code_strength": [0]})
    assert "a1" not in set(apply_review(clauses(), codes)["clause_id"])


def test_apply_review_rejects_unknown_ids():
    with pytest.raises(ValueError):
        apply_review(clauses(), pd.DataFrame({"clause_id": ["zz"], "code_strength": [0]}))
