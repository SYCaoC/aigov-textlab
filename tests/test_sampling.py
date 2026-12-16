import pandas as pd

from aigov.sampling import make_splits, near_duplicate_groups


def test_near_duplicates_grouped_and_splits_disjoint():
    base = "Each Party shall adopt or maintain measures to ensure transparency and oversight of systems"
    texts = [base, base + " in its jurisdiction", "We recognize the potential of artificial intelligence for all",
             "Member States are encouraged to develop national strategies on artificial intelligence",
             "The Conference of the Parties shall review the implementation of this Convention regularly",
             "We commit to bridge the digital divides between and within countries by 2030 together"]
    c = pd.DataFrame({"clause_id": [f"c{i}" for i in range(6)], "doc_id": ["d"] * 6,
                      "mechanism_id": ["M"] * 6, "text": texts, "n_tokens": [12] * 6})
    fam = near_duplicate_groups(c)
    assert fam[0] == fam[1] and len(set(fam)) == 5
    test, train, man = make_splits(c, pilot_ids={"c0"}, n_test=2, n_train=2)
    assert "c1" not in set(test.clause_id) | set(train.clause_id)        # family of the pilot clause excluded
    assert not set(test.family) & set(train.family)
