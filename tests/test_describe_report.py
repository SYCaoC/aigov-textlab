import pandas as pd

from aigov.describe import KeyTerms, corpus_overview, kwic, mechanisms_with_versions, obligation_profile
from aigov.hedging import HedgeAnalyzer
from aigov.io import load_corpus, resource_path
from aigov.report import run_report
from aigov.segment import segment_corpus

DEMO = resource_path("demo")


def clauses():
    return HedgeAnalyzer().annotate(segment_corpus(load_corpus(DEMO / "dv")))


def test_obligation_profile_shares_sum_to_one():
    prof = obligation_profile(clauses())
    shares = prof[["share_none", "share_exhortation", "share_commitment", "share_binding"]].sum(axis=1)
    assert ((shares - 1).abs() < 0.01).all()
    res = prof.set_index("doc_id").loc["DEMO-RES-FINAL"]
    assert res["share_binding"] == 0 and res["share_hedged"] > 0


def test_overview_and_versions():
    c = clauses()
    ov = corpus_overview(c)
    assert set(ov["doc_id"]) == {"DEMO-CONV-V1", "DEMO-CONV-V2", "DEMO-RES-FINAL"}
    assert mechanisms_with_versions(c) == ["DEMO_CONVENTION"]


def test_key_terms_and_kwic():
    docs = load_corpus(DEMO / "dv")
    kt = KeyTerms()
    freq = kt.frequencies(docs).set_index("doc_id")
    assert freq.loc["DEMO-RES-FINAL", "development_and_capacity"] > freq.loc["DEMO-CONV-V2", "development_and_capacity"]
    k = kwic(docs, "national defence")
    assert len(k) == 2 and (k["doc_id"] == "DEMO-CONV-V2").all()


def test_report_end_to_end(tmp_path):
    res = run_report(DEMO / "dv", tmp_path)
    md = res["report"].read_text()
    assert "Drafting trajectories" in md and "DEMO_CONVENTION" in md
    for f in ["fig1_corpus_timeline", "fig2_obligation_profile", "fig3_hedging", "fig4_key_terms",
              "fig5a_DEMO_CONVENTION_trajectory", "fig5b_DEMO_CONVENTION_changes"]:
        assert (tmp_path / "figures" / f"{f}.png").stat().st_size > 5000
    sample = pd.read_csv(tmp_path / "tables" / "validation_sample_blind.csv")
    assert {"code_clause_type", "code_strength", "uncertain", "comment"} <= set(sample.columns)
    assert "modal_primary" not in sample.columns                # blind: no automatic score


def test_report_keeps_coded_sample(tmp_path):
    run_report(DEMO / "dv", tmp_path)
    p = tmp_path / "tables" / "validation_sample_blind.csv"
    df = pd.read_csv(p, encoding="utf-8-sig")
    df.loc[0, "code_strength"] = 1
    df.to_csv(p, index=False, encoding="utf-8-sig")
    run_report(DEMO / "dv", tmp_path, seed=7)
    again = pd.read_csv(p, encoding="utf-8-sig")
    assert again.loc[0, "code_strength"] == 1
