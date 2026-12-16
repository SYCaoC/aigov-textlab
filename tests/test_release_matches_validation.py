"""The released scoring pipeline reproduces the scores recorded on test set C (decisions D39, D42, D44).

``aigov score`` (segmenter v0.3, dictionary v0.2, lead-ins from the segmenter) must give every clause
of test set C exactly the score recorded in ``test_set_C_scored_2026-12-08.csv`` (column
``v0.2+cap``); with ``inherit="chapeau"`` it must reproduce the pre-registered pipeline (column ``v0.2``). The official texts
are not distributed, so the corpus-based test runs only where ``corpus/`` exists; the synthetic
test always runs.
"""
from pathlib import Path

import pandas as pd
import pytest

from aigov.io import Document
from aigov.pipeline import segment_documents
from aigov.score import run_score

ROOT = Path(__file__).resolve().parents[1]
CORPUS = ROOT / "corpus"
SCORED = ROOT / "report" / "tables" / "annotation" / "test_set_C" / "test_set_C_scored_2026-12-08.csv"
SAMPLE = ROOT / "report" / "tables" / "annotation" / "test_set_C" / "test_set_C_sample.csv"


@pytest.mark.skipif(not (CORPUS.exists() and SCORED.exists()), reason="official texts not available")
@pytest.mark.parametrize("inherit,column", [(True, "v0.2+cap"), ("chapeau", "v0.2")])
def test_score_command_reproduces_test_set_c(tmp_path, inherit, column):
    res = run_score([CORPUS], tmp_path, reference_dir=None, inherit=inherit)
    machine = res["clauses"].set_index("clause_id")["modal_primary"]
    validated = pd.read_csv(SCORED)
    assert validated["clause_id"].isin(machine.index).all(), "a test-set clause is no longer produced"
    diff = validated[machine.loc[validated["clause_id"]].to_numpy() != validated[column].to_numpy()]
    assert diff.empty, f"{len(diff)} test-set clauses changed score: {list(diff['clause_id'][:5])}"
    sample = pd.read_csv(SAMPLE)
    assert sample["clause_id"].isin(machine.index).all(), "a sampled clause id is no longer produced"


def test_default_segmenter_is_v03():
    doc = Document(doc_id="demo", text="Member States shall ensure that:\n\n- (a) data are protected;\n\n"
                   "- (b) records are kept.\n", meta={"doc_id": "demo"}, path=None)
    clauses = segment_documents([doc])
    assert "cap_id" in clauses and clauses["cap_id"].notna().any()      # only segmenter v0.3 records lead-ins
    legacy = segment_documents([doc], segmenter="legacy")
    assert "cap_id" not in legacy
    with pytest.raises(ValueError):
        segment_documents([doc], segmenter="v9")
