import numpy as np
import pandas as pd

from aigov.validation import (draw_blind_sample, krippendorff_alpha_ordinal, score_blind,
                              weighted_kappa)


def _data():
    rng = np.random.default_rng(0)
    a = rng.integers(0, 4, 60)
    b = np.clip(a + rng.integers(-1, 2, 60), 0, 3)
    return a, b


def test_weighted_kappa_matches_reference():
    a, b = _data()
    assert abs(weighted_kappa(a, b) - 0.7928571428571428) < 1e-9   # sklearn quadratic kappa


def test_alpha_matches_reference():
    a, b = _data()
    c = b.astype(float)
    c[:5] = np.nan
    df = pd.DataFrame({"x": a, "y": b, "z": c})
    assert abs(krippendorff_alpha_ordinal(df) - 0.8553302196317597) < 1e-9   # krippendorff package


def test_blind_sample_hides_scores_and_scoring():
    clauses = pd.DataFrame({
        "clause_id": [f"c{i}" for i in range(6)], "doc_id": ["d"] * 6, "clause_index": range(6),
        "para": range(6), "clause_type": ["preamble"] + ["operative"] * 5,
        "modal_primary": [0, 3, 2, 1, 0, 3], "modal_terms": ["", "shall", "should", "encourages", "", "must"],
        "text": [f"text {i}" for i in range(6)]})
    s = draw_blind_sample(clauses, n=6, seed=1)
    assert "modal_primary" not in s and "context_before" in s
    assert score_blind(s, clauses) is None                       # nothing coded yet
    human = dict(zip(clauses["clause_id"], [0, 3, 1, 1, 0, 3]))   # one disagreement (c2)
    s["code_strength"] = s["clause_id"].map(human)
    s["code_clause_type"] = s["clause_id"].map(dict(zip(clauses["clause_id"], clauses["clause_type"])))
    r = score_blind(s, clauses)
    assert r.n_coded == 6 and abs(r.accuracy - 5 / 6) < 1e-9 and r.type_accuracy == 1.0
    assert r.disagreements["clause_id"].tolist() == ["c2"]
    assert r.confusion.loc[2, 1] == 1
