import math

import numpy as np
import pandas as pd
import pytest

from aigov.analysis import (log_odds, operative_texts, reuse_edges, reuse_matrix, reused_passages,
                            softening_dataset, softening_rates, wilson)
from aigov.io import Document, resource_path

DEMO = resource_path("demo")


def test_wilson_interval():
    lo, hi = wilson(30, 100)
    assert lo == pytest.approx(0.2189, abs=1e-3) and hi == pytest.approx(0.3958, abs=1e-3)
    assert all(math.isnan(x) for x in wilson(0, 0))


def test_store_build_and_checks(tmp_path):
    pytest.importorskip("duckdb")
    from aigov.warehouse import build_store, query
    db, checks, tables = build_store(DEMO / "dv", tmp_path)
    names = {f"{c.stage}: {c.name}": c.passed for c in checks}
    assert names["clauses: clause_id unique"] and names["clauses: modal strength in 0..3"]
    assert not names["documents: every document has a checksum"]       # demo files have no manifest
    stored = query(db, "SELECT stage, count(*) AS n FROM checks GROUP BY stage")
    assert {"clauses", "documents", "transitions"} <= set(stored["stage"])
    n = query(db, "SELECT count(*) AS n FROM transitions WHERE mechanism_id = 'DEMO_CONVENTION'")["n"][0]
    assert n == len(tables["transitions"]) > 0
    assert (tmp_path / "clauses.parquet").exists()


def test_softening_dataset_and_rates():
    tr = pd.DataFrame({
        "mechanism_id": ["M"] * 5, "step": [1] * 5, "lineage_id": list("abcde"),
        "status": ["deleted", "modified", "unchanged", "added", "modified"],
        "direction": ["deleted", "softened", "no_change", "added", "hardened"],
        "from_clause": ["c1", "c2", "c3", None, "c5"],
        "modal_from": [3, 3, 1, np.nan, 2], "hedges_from": [0, 1, 0, np.nan, 0],
    })
    d = softening_dataset(tr)
    assert len(d) == 4 and d["weakened"].tolist() == [1, 1, 0, 0]
    r = softening_rates(d).set_index("modal_level")
    assert r.loc["binding", "rate"] == 1.0 and r.loc["exhortation", "rate"] == 0.0


def test_log_odds_direction():
    a = ["safe secure trustworthy systems safe secure trustworthy systems life cycle"] * 3
    b = ["capacity-building international cooperation developing countries capacity-building"] * 3
    lo = log_odds(a, b, min_count=2, prior_size=10)
    assert lo.iloc[0]["z"] > 0 and lo.iloc[-1]["z"] < 0
    assert lo.set_index("term").loc["capacity-building", "z"] < -1


def test_reuse_detects_copied_passage():
    shared = ("the improper or malicious design development deployment and use of artificial "
              "intelligence systems pose risks to sustainable development")
    d1 = Document("A", f"Recognizing that {shared}. Other text about markets.", {"mechanism_id": "X", "date": "2024-03-21"})
    d2 = Document("B", f"Recognizing also that {shared}. Different text on capacity.", {"mechanism_id": "Y", "date": "2024-07-01"})
    m = reuse_matrix([d1, d2], n=6)
    e = reuse_edges(m, threshold=0.2)
    assert list(zip(e["source"], e["target"])) == [("A", "B")]          # only the earlier -> later direction
    p = reused_passages(d1, d2, min_len=10)
    assert "malicious design" in p.iloc[0]["passage"]


def test_operative_texts():
    cl = pd.DataFrame({"doc_id": ["A", "A", "A"], "clause_index": [1, 2, 3],
                       "clause_type": ["preamble", "operative", "operative"], "text": ["p", "x", "y"]})
    assert operative_texts(cl) == {"A": "x y"}


def test_organization_of_prefix_matching():
    from aigov.warehouse import organization_of
    m = organization_of(["UNGA_RES_78_265", "UN_GDC", "COE_AI_CONVENTION", "AI_SUMMIT_PARIS", "XYZ"]).set_index("mechanism_id")
    assert m.loc["UNGA_RES_78_265", "organization"] == "UN"
    assert m.loc["COE_AI_CONVENTION", "forum_type"] == "regional_io"
    assert m.loc["AI_SUMMIT_PARIS", "organization"] == "AI Summits"
    assert m.loc["XYZ"].isna().all()


def test_distinctive_terms_one_vs_rest():
    groups = {"a": ["safety safety trustworthy systems"] * 5, "b": ["cooperation capacity cooperation"] * 5,
              "c": ["energy climate energy"] * 5}
    from aigov.analysis import distinctive_terms
    dt = distinctive_terms(groups, prior_size=10, top=2, min_count=1)
    assert set(dt["group"]) == {"a", "b", "c"}
    assert dt[dt["group"] == "b"].iloc[0]["term"] == "cooperation"


def test_record_and_fill_template(tmp_path, monkeypatch):
    from aigov import book
    (tmp_path / "pyproject.toml").write_text("")
    (tmp_path / "src" / "aigov").mkdir(parents=True)
    monkeypatch.chdir(tmp_path)
    book.record("x.or", 3.5123, ".2f")
    tpl = tmp_path / "t.md"
    tpl.write_text("OR = {{x.or}}; {{ y.missing }}")
    missing = book.fill_template(tpl, tmp_path / "out.md")
    assert (tmp_path / "out.md").read_text() == "OR = 3.51; [[MISSING y.missing]]"
    assert missing == ["y.missing"]
