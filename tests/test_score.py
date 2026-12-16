import pytest

from aigov.score import opd_obligation, run_score


def test_opd_obligation_rule():
    assert [opd_obligation(s, False) for s in (0, 1, 2, 3)] == [1, 1, 2, 3]
    assert opd_obligation(3, True) == 2


def test_score_new_markdown_file(tmp_path):
    f = tmp_path / "new.md"
    f.write_text("1. Each Party shall adopt measures to ensure transparency.\n\n"
                 "2. We commit to:\n\n(a) Develop common standards;\n\n(b) Promote digital literacy.\n\n"
                 "3. We recognize the potential of artificial intelligence.\n", encoding="utf-8")
    # the November 2026 segmenter, for which this expectation was written
    res = run_score([f], tmp_path / "out", reference_dir=None, root=tmp_path, segmenter="legacy")
    d = res["documents"].iloc[0]
    assert d["n_operative"] == 5
    assert abs(d["mean_strength"] - (3 + 2 + 2 + 2 + 0) / 5) < 1e-9
    assert (tmp_path / "out" / "score_report.md").exists()


LIST_DOC = "2. We commit to:\n\n- (a) Develop common standards;\n\n- (b) Promote digital literacy.\n"


def test_default_pipeline_scores_list_items(tmp_path):
    f = tmp_path / "list.md"
    f.write_text(LIST_DOC, encoding="utf-8")
    res = run_score([f], tmp_path / "out", reference_dir=None, root=tmp_path)
    assert res["clauses"]["modal_primary"].tolist() == [2, 2, 2]


def test_chapeau_option_reproduces_the_original_v02_rule(tmp_path):
    # documented limitation of v0.2's own lead-in rule on the v0.3 segmentation (decision D44)
    f = tmp_path / "list.md"
    f.write_text(LIST_DOC, encoding="utf-8")
    res = run_score([f], tmp_path / "out", reference_dir=None, root=tmp_path, inherit="chapeau")
    assert res["clauses"]["modal_primary"].tolist() == [2, 0, 0]
