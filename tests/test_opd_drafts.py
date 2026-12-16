import numpy as np
import pandas as pd
import pytest

from aigov.drafts import analyze_drafts, classify_change
from aigov.opd import consensus, krippendorff_alpha, legalization_index

# Krippendorff (2011) "Computing Krippendorff's alpha-reliability", worked example
# 4 coders x 12 units; expected alpha: nominal .743, ordinal .815, interval .849
KRIPP = pd.DataFrame({
    "A": [1, 2, 3, 3, 2, 1, 4, 1, 2, np.nan, np.nan, np.nan],
    "B": [1, 2, 3, 3, 2, 2, 4, 1, 2, 5, np.nan, 3],
    "C": [np.nan, 3, 3, 3, 2, 3, 4, 2, 2, 5, 1, np.nan],
    "D": [1, 2, 3, 3, 2, 4, 4, 1, 2, 5, 1, np.nan],
})


@pytest.mark.parametrize("level,expected", [("nominal", 0.743), ("ordinal", 0.815), ("interval", 0.849)])
def test_krippendorff_reference_values(level, expected):
    assert krippendorff_alpha(KRIPP, level) == pytest.approx(expected, abs=0.001)


def test_alpha_perfect_agreement():
    assert krippendorff_alpha([[1, 1], [2, 2], [3, 3]]) == pytest.approx(1.0)


def test_consensus_and_index():
    long = pd.DataFrame({
        "clause_id": ["c1", "c1", "c2", "c2"], "coder": ["a", "b", "a", "b"],
        "doc_id": ["d"] * 4, "mechanism_id": ["m"] * 4,
        "obligation": [3, 3, 2, 1], "precision": [2, 2, 1, 1], "delegation": [1, 1, 3, 3],
    })
    final = consensus(long)
    assert final.set_index("clause_id").loc["c2", "needs_adjudication"]
    adj = pd.DataFrame({"clause_id": ["c2"], "obligation": [2]})
    final = consensus(long, adj)
    assert not final["needs_adjudication"].any()
    idx = legalization_index(final).iloc[0]
    assert idx["obligation"] == 2.5 and idx["legalization_index"] == pytest.approx((2.5 + 1.5 + 2) / 3, abs=1e-3)


def test_classify_change():
    assert classify_change(-1, 0) == "softened"
    assert classify_change(0, 1) == "softened"
    assert classify_change(1, 0) == "hardened"
    assert classify_change(-1, -1) == "mixed"
    assert classify_change(0, 0) == "no_change"


def test_drafts_alignment():
    def rows(doc, order, texts):
        return [{"clause_id": f"{doc}::{i}", "doc_id": doc, "mechanism_id": "M", "version_order": order,
                 "stage": doc, "clause_index": i, "article": str(i), "clause_type": "operative", "text": t,
                 "language": "en"} for i, t in enumerate(texts, 1)]
    df = pd.DataFrame(
        rows("v1", 1, ["Each Party shall establish an independent authority to oversee compliance.",
                       "Each Party shall publish an annual report on implementation.",
                       "Each Party shall share data with other Parties."]) +
        rows("v2", 2, ["Each Party should consider establishing an authority to oversee compliance.",
                       "Each Party shall publish an annual report on implementation.",
                       "Nothing in this instrument applies to national security matters."]))
    res = analyze_drafts(df, "M")
    status = res.pairs.set_index("from_clause")["status"].to_dict()
    assert status["v1::1"] == "modified" and status["v1::2"] == "unchanged" and status["v1::3"] == "deleted"
    assert (res.pairs["status"] == "added").sum() == 1
    assert res.pairs.set_index("from_clause").loc["v1::1", "direction"] == "softened"
    s = res.summary.iloc[0]
    assert s["binding_deleted"] == 1 and s["softened"] == 1
