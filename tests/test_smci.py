import numpy as np
import pandas as pd
import pytest

from aigov.io import Document
from aigov.smci import (SovereigntyDictionary, dominance_hhi, impute_scenarios, run_smci,
                        shares_from_counts, smci_pairwise)


def test_worked_example_mechanism_a():
    a = [shares_from_counts(c) for c in ([30, 10, 10], [25, 15, 10], [20, 20, 10])]
    assert smci_pairwise(a) == pytest.approx(1 - 0.4 / 3, abs=1e-9)   # 0.8667
    assert dominance_hhi(a) == pytest.approx((0.38 - 1 / 3) / (2 / 3))


def test_hhi_cannot_distinguish_opposed_from_identical():
    opposed = [np.array([1, 0, 0]), np.array([0, 1, 0])]
    identical = [np.array([.5, .5, 0]), np.array([.5, .5, 0])]
    assert dominance_hhi(opposed) == pytest.approx(dominance_hhi(identical))
    assert smci_pairwise(opposed) == pytest.approx(0.0)
    assert smci_pairwise(identical) == pytest.approx(1.0)


def test_fewer_than_two_profiles_is_nan():
    assert np.isnan(smci_pairwise([np.array([1, 0, 0])]))
    assert np.isnan(smci_pairwise([None, None]))


def test_scenarios_ordering():
    obs = [np.array([.6, .3, .1]), np.array([.5, .4, .1])]
    s = impute_scenarios(obs, n_missing=2)
    assert s["smci_pessimistic"] <= s["smci_uniform"] <= s["smci_optimistic"]


def _doc(i, actor, date, text, mech=None):
    meta = {"doc_id": i, "actor": actor, "date": date, "language": "en"}
    if mech:
        meta["mechanism_id"] = mech
    return Document(i, text, meta)


def test_pipeline_eligibility_rules():
    text = ("Artificial intelligence must protect human rights, privacy, personal data, "
            "human dignity and fundamental rights. AI needs redress, remedies, democracy, "
            "the rule of law and consent for individuals.")
    docs = [
        _doc("A1", "A", "2022-01-01", text),
        _doc("B1", "B", "2023-06-01", text),                 # after start
        _doc("C1", "C", "2015-01-01", text),                 # outside window
        _doc("D1", "D", "2022-02-01", text, mech="OTHER"),   # tagged elsewhere
    ]
    participants = pd.DataFrame({"mechanism_id": ["M"] * 4, "actor": list("ABCD")})
    mechanisms = pd.DataFrame({"mechanism_id": ["M", "OTHER"],
                               "negotiation_start_date": ["2023-01-01", "2023-01-01"]})
    res = run_smci(docs, participants, mechanisms, min_hits=5, anchor="negotiation_start")
    reasons = res["assignments"].set_index("doc_id")["reason"].to_dict()
    assert reasons == {"A1": "eligible", "B1": "after_negotiation_start",
                       "C1": "outside_window", "D1": "actor_not_participant"}
    row = res["mechanism_scores"].iloc[0]
    assert row["n_valid"] == 1 and row["coverage"] == 0.25


def test_ai_passage_filter():
    d = SovereigntyDictionary()
    text = "Our economy relies on innovation. We discuss trade. Artificial intelligence must respect privacy."
    passage = d.ai_passages(text, "en", window=0)
    assert passage == "Artificial intelligence must respect privacy."


def test_anchor_t0_vs_negotiation_start():
    text = ("Artificial intelligence must protect human rights, privacy, personal data, "
            "human dignity and fundamental rights. AI needs redress, remedies, democracy.")
    docs = [_doc("A1", "A", "2022-06-01", text),   # before negotiation start
            _doc("B1", "B", "2023-06-01", text)]   # during negotiation, before t0
    participants = pd.DataFrame({"mechanism_id": ["M", "M"], "actor": ["A", "B"]})
    mechanisms = pd.DataFrame({"mechanism_id": ["M"], "t0_date": ["2024-01-01"],
                               "negotiation_start_date": ["2023-01-01"]})
    main = run_smci(docs, participants, mechanisms, min_hits=1)["assignments"]
    rob = run_smci(docs, participants, mechanisms, min_hits=1, anchor="negotiation_start")["assignments"]
    assert main.set_index("doc_id")["eligible"].to_dict() == {"A1": True, "B1": True}
    assert rob.set_index("doc_id")["reason"].to_dict() == {"A1": "eligible", "B1": "after_negotiation_start"}
