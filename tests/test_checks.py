import pandas as pd

from aigov import checks as ck

GOOD = dict(file="a/x.pdf", doc_id="X", mechanism_id="M", doc_type="final", variable_pool="DV",
            date="2024-03-21", source_url="https://example.org/x.pdf", sha256="a" * 64)


def _man(**over):
    rows = [GOOD, {**GOOD, "doc_id": "Y", "file": "a/y.pdf", "sha256": "b" * 64, **over}]
    return pd.DataFrame(rows)


def failed(checks):
    return {c.name for c in checks if not c.passed}


def test_manifest_ok():
    assert failed(ck.check_manifest(_man())) == set()


def test_manifest_catches_bad_values():
    bad = failed(ck.check_manifest(_man(date="21/03/2024", source_url="ftp://x", sha256="a" * 64,
                                        doc_type="memo")))
    assert "date is ISO YYYY-MM-DD (output texts must have one)" in bad
    assert "source_url is http(s)" in bad
    assert "no duplicate content (sha256 unique)" in bad
    assert "doc_type in allowed set" in bad


def test_manifest_impossible_date_and_missing_file(tmp_path):
    bad = failed(ck.check_manifest(_man(date="2024-02-31"), raw_dir=tmp_path))
    assert "date is ISO YYYY-MM-DD (output texts must have one)" in bad
    assert "every listed file exists" in bad


def test_clause_range_rule():
    c = pd.DataFrame({"clause_id": ["a", "b"], "doc_id": ["X", "X"], "clause_type": ["operative", "preamble"],
                      "n_tokens": [5, 7], "modal_primary": [3, 4], "hedge_count": [0, 1], "text": ["x", "y"]})
    res = ck.check_clauses(c)
    bad = [r for r in res if r.name == "modal strength in 0..3"][0]
    assert not bad.passed and bad.n_failed == 1 and "b" in bad.detail


def test_assert_ok_raises():
    import pytest
    with pytest.raises(ck.ValidationError):
        ck.assert_ok(ck.check_manifest(_man(doc_type="memo")))
