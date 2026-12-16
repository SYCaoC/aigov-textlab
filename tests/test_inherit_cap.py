"""inherit="cap": lead-ins recorded by the v0.3 segmenter (decision D40)."""
import pandas as pd
import pytest

from aigov.hedging import HedgeAnalyzer


def _clauses():
    return pd.DataFrame({
        "clause_id": ["d::1", "d::2", "d::3"],
        "doc_id": ["d"] * 3,
        "para": [None, None, None],
        "heading": [None, None, None],
        "cap_id": [None, "d::1", "d::1"],
        "text": ["Member States shall ensure that:", "(a) data are protected;",
                 "(b) records are kept, in accordance with national law."],
    })


def test_cap_inheritance_with_v02_lexicon():
    out = HedgeAnalyzer(rules="0.2").annotate(_clauses(), inherit="cap").set_index("clause_id")
    assert out.loc["d::1", "modal_primary"] == 3
    assert out.loc["d::2", "modal_primary"] == 3
    assert out.loc["d::2", "modal_source"] == "cap"
    assert out.loc["d::3", "modal_primary"] == 2        # inherited 3 with a domestic-law qualifier (rule 2)


def test_default_v02_unchanged_and_cap_needs_column():
    c = _clauses()
    default = HedgeAnalyzer(rules="0.2").annotate(c).set_index("clause_id")
    assert default.loc["d::2", "modal_primary"] == 3     # default uses cap_id when present (D44)
    with pytest.raises(ValueError):
        HedgeAnalyzer(rules="0.2").annotate(c.drop(columns="cap_id"), inherit="cap")
