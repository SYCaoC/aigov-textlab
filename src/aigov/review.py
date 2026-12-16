"""Targeted human review of the clause types the dictionary is known to over-score.

The dictionary scores every "must" as 3 (binding) and every "Decides" of a resolution as 3.
Codebook v0.3 scores a "must" whose subject is an abstract thing and that obliges no one 0
(rule 9; "AI must be inclusive"), counts a marker inside affirmed or emphasised content not at
all (coding step 2), and asks that procedural "Decides" be analysed apart (rule 5). In a blind
review of every such clause in 18 AI governance texts, a human coder confirmed 18 of the 57 that
the dictionary scored 3 (decision D46). The release therefore flags these clauses for review by
hand instead of trusting their score (decision D47).

Workflow::

    flagged = flag_for_review(clauses)            # which clauses, and why
    review_sheet(flagged, "review_blind.xlsx")     # shuffled, no scores, to code blind
    # a coder fills code_clause_type, code_strength and procedural (1 for a procedural Decides)
    reviewed = apply_review(clauses, codes)        # strength_reviewed, binding_reviewed

or on the command line: ``aigov review flag`` and ``aigov review apply``.
"""
from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd

REASONS = {
    "decides": "scored 3 through 'Decides': procedural decisions are analysed apart (codebook rule 5)",
    "must_only": "scored 3 through 'must' with no 'shall': often declaratory, with no one obliged (codebook rule 9)",
    "whole_document": "every operative clause of a document chosen for full review",
}
CODE_COLUMNS = ["code_clause_type", "code_strength", "procedural", "uncertain", "comment"]


def strength_column(clauses: pd.DataFrame) -> str:
    """``strength`` where a project renamed it, else the tool's own ``modal_primary``."""
    if "strength" in clauses:
        return "strength"
    if "modal_primary" in clauses:
        return "modal_primary"
    raise KeyError("no strength column: expected 'strength' or 'modal_primary'")


def flag_for_review(clauses: pd.DataFrame, documents: list[str] | tuple[str, ...] = (),
                    strength_col: str | None = None) -> pd.DataFrame:
    """Operative clauses to review by hand, with ``review_reason``.

    A clause is flagged when the dictionary scored it 3 and its score rests on "Decides", or on
    "must" with no "shall" in the clause. ``documents`` adds every operative clause of those
    documents (for a document whose score looks doubtful as a whole).
    """
    s = strength_col or strength_column(clauses)
    terms = clauses["modal_terms"].fillna("").astype(str).str.lower()
    operative = clauses["clause_type"].eq("operative") if "clause_type" in clauses else pd.Series(True, clauses.index)
    binding = clauses[s].eq(3) & operative
    decides = terms.str.contains(r"\bdecides\b")
    must_only = terms.str.contains(r"\bmust\b") & ~terms.str.contains(r"\bshall\b")
    whole = operative & clauses["doc_id"].isin(list(documents))
    reason = np.select([binding & decides, binding & must_only, whole],
                       ["decides", "must_only", "whole_document"], default="")
    out = clauses.assign(review_reason=reason)
    return out[out["review_reason"].ne("")].copy()


def review_sheet(flagged: pd.DataFrame, path: str | Path, seed: int = 20261210) -> Path:
    """Write a blind coding sheet: rows shuffled, no scores, empty code columns.

    ``.xlsx`` needs openpyxl (``pip install aigov-textlab[excel]``); any other suffix writes CSV.
    The sheet holds the clause text: keep it out of public repositories when the texts are not
    yours to redistribute.
    """
    path = Path(path)
    keep = [c for c in ["clause_id", "doc_id", "heading", "context_before", "text"] if c in flagged]
    sheet = flagged[keep].sample(frac=1, random_state=seed).reset_index(drop=True)
    sheet.insert(0, "item", range(1, len(sheet) + 1))
    for c in CODE_COLUMNS:
        sheet[c] = None
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.suffix == ".xlsx":
        sheet.to_excel(path, index=False)
    else:
        sheet.to_csv(path, index=False, encoding="utf-8-sig")
    return path


def apply_review(clauses: pd.DataFrame, codes: pd.DataFrame, strength_col: str | None = None) -> pd.DataFrame:
    """Replace the dictionary's score with the hand code for the reviewed clauses.

    ``codes`` needs ``clause_id`` and ``code_strength``; ``code_clause_type`` (a clause coded as not
    operative leaves the table) and ``procedural`` (1 = a procedural decision, not counted as
    binding) are optional. Adds ``reviewed``, ``strength_reviewed`` and ``binding_reviewed``.
    """
    s = strength_col or strength_column(clauses)
    if not {"clause_id", "code_strength"} <= set(codes):
        raise KeyError("codes need the columns clause_id and code_strength")
    if codes["clause_id"].duplicated().any():
        raise ValueError("codes hold a clause_id more than once")
    unknown = set(codes["clause_id"]) - set(clauses["clause_id"])
    if unknown:
        raise ValueError(f"{len(unknown)} coded clause_id(s) not in the clause table, e.g. {sorted(unknown)[0]}")
    c = clauses.merge(codes[[k for k in ["clause_id", "code_clause_type", "code_strength", "procedural"] if k in codes]],
                      on="clause_id", how="left")
    if "code_clause_type" in c:
        c = c[c["code_clause_type"].isna() | c["code_clause_type"].eq("operative")]
    c["reviewed"] = c["code_strength"].notna()
    c["strength_reviewed"] = c["code_strength"].fillna(c[s]).astype(int)
    procedural = c["procedural"].fillna(0).astype(int).eq(1) if "procedural" in c else False
    c["binding_reviewed"] = c["strength_reviewed"].eq(3) & ~procedural
    return c.drop(columns=[k for k in ["code_clause_type", "code_strength", "procedural"] if k in c])
