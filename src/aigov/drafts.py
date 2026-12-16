"""Draft-to-draft softening analysis (method C1).

For one mechanism with several versions (zero draft, revisions, final text),
consecutive versions are aligned clause by clause:

- similarity: word-level ``difflib`` ratio (CJK characters are tokens)
- matching: optimal one-to-one assignment (Hungarian algorithm)
- status: ``unchanged`` / ``modified`` / ``deleted`` / ``added``

For every matched pair the change in deontic strength (``modal_primary``)
and in hedge count is classified as ``softened``, ``hardened``, ``mixed`` or
``no_change``. If manual OPD scores are supplied, their deltas are added.

Note: automatic proxies cannot see every softening. Removing a deadline
("within 30 days") lowers precision without touching modals or hedges, and
scope exclusions ("shall not apply to national defence") look *strong* to a
modal counter. Treat the output as a map for close reading.
"""

from __future__ import annotations

from dataclasses import dataclass
from difflib import SequenceMatcher

import numpy as np
import pandas as pd
from scipy.optimize import linear_sum_assignment

from .hedging import HedgeAnalyzer
from .opd import DIMENSIONS
from .text import tokenize


@dataclass
class DraftResult:
    pairs: pd.DataFrame       # one row per aligned / deleted / added clause
    summary: pd.DataFrame     # one row per version transition
    lineage: pd.DataFrame     # clause trajectories across all versions


def similarity(a: str, b: str) -> float:
    return SequenceMatcher(None, tokenize(a), tokenize(b), autojunk=False).ratio()


def word_diff(a: str, b: str, limit: int = 200) -> tuple[str, str]:
    ta, tb = tokenize(a), tokenize(b)
    removed, added = [], []
    for op, i1, i2, j1, j2 in SequenceMatcher(None, ta, tb, autojunk=False).get_opcodes():
        if op in ("delete", "replace"):
            removed.append(" ".join(ta[i1:i2]))
        if op in ("insert", "replace"):
            added.append(" ".join(tb[j1:j2]))
    return " | ".join(removed)[:limit], " | ".join(added)[:limit]


def classify_change(d_modal: float, d_hedge: float) -> str:
    soft = d_modal < 0 or d_hedge > 0
    hard = d_modal > 0 or d_hedge < 0
    if soft and hard:
        return "mixed"
    if soft:
        return "softened"
    if hard:
        return "hardened"
    return "no_change"


def order_versions(clauses: pd.DataFrame) -> list[str]:
    docs = clauses.groupby("doc_id").agg(
        version_order=("version_order", "first") if "version_order" in clauses else ("doc_id", "first"),
        date=("date", "first") if "date" in clauses else ("doc_id", "first"),
    )
    if "version_order" in clauses and docs["version_order"].notna().all():
        docs["_k"] = pd.to_numeric(docs["version_order"], errors="coerce")
    else:
        docs["_k"] = pd.to_datetime(docs["date"], errors="coerce")
    return docs.sort_values("_k").index.tolist()


def similarity_matrix(old_texts: list[str], new_texts: list[str], threshold: float) -> np.ndarray:
    """difflib ratios for all pairs, skipping pairs that provably cannot reach ``threshold``.

    For token sequences a, b: ratio <= 2 * sum_k min(a_k, b_k) / (|a| + |b|), and
    sum_k min(a_k, b_k) <= min(A . 1[B>0], 1[A>0] . B). Both bounds are sparse matrix
    products, so the expensive SequenceMatcher runs only on candidate pairs.
    """
    from scipy.sparse import csr_matrix

    tok_old = [tokenize(t) for t in old_texts]
    tok_new = [tokenize(t) for t in new_texts]
    vocab: dict[str, int] = {}

    def counts(docs):
        rows, cols, vals = [], [], []
        for i, toks in enumerate(docs):
            c: dict[int, int] = {}
            for t in toks:
                k = vocab.setdefault(t, len(vocab))
                c[k] = c.get(k, 0) + 1
            rows += [i] * len(c)
            cols += list(c)
            vals += list(c.values())
        return rows, cols, vals

    ro, co, vo = counts(tok_old)
    rn, cn, vn = counts(tok_new)
    shape_o, shape_n = (len(tok_old), len(vocab)), (len(tok_new), len(vocab))
    A = csr_matrix((vo, (ro, co)), shape=shape_o, dtype=float)
    B = csr_matrix((vn, (rn, cn)), shape=shape_n, dtype=float)
    Ab, Bb = A.copy(), B.copy()
    Ab.data[:] = 1
    Bb.data[:] = 1
    shared = np.minimum((A @ Bb.T).toarray(), (Ab @ B.T).toarray())
    la = np.array([len(t) for t in tok_old], dtype=float)[:, None]
    lb = np.array([len(t) for t in tok_new], dtype=float)[None, :]
    bound = np.divide(2 * shared, la + lb, out=np.zeros_like(shared), where=(la + lb) > 0)
    sim = np.zeros_like(bound)
    for i, j in zip(*np.nonzero(bound >= threshold)):
        sim[i, j] = SequenceMatcher(None, tok_old[i], tok_new[j], autojunk=False).ratio()
    return sim


def align(old: pd.DataFrame, new: pd.DataFrame, match_threshold: float) -> list[tuple[int | None, int | None, float]]:
    """Return (old_pos, new_pos, sim) triples; None marks deletion/addition."""
    if old.empty or new.empty:
        return [(i, None, 0.0) for i in range(len(old))] + [(None, j, 0.0) for j in range(len(new))]
    sim = similarity_matrix(list(old["text"]), list(new["text"]), match_threshold)
    rows, cols = linear_sum_assignment(-sim)
    matched_old, matched_new, out = set(), set(), []
    for i, j in zip(rows, cols):
        if sim[i, j] >= match_threshold:
            out.append((i, j, float(sim[i, j])))
            matched_old.add(i)
            matched_new.add(j)
    out += [(i, None, 0.0) for i in range(len(old)) if i not in matched_old]
    out += [(None, j, 0.0) for j in range(len(new)) if j not in matched_new]
    return out


def analyze_drafts(clauses: pd.DataFrame, mechanism_id: str, *, operative_only: bool = True,
                   match_threshold: float = 0.45, unchanged_threshold: float = 0.97,
                   modal_col: str = "modal_primary", opd: pd.DataFrame | None = None,
                   analyzer: HedgeAnalyzer | None = None) -> DraftResult:
    df = clauses[clauses["mechanism_id"] == mechanism_id].copy()
    if operative_only and "clause_type" in df:
        df = df[df["clause_type"] == "operative"]
    if modal_col not in df or "hedge_count" not in df:
        df = (analyzer or HedgeAnalyzer()).annotate(df)
    if opd is not None:
        df = df.drop(columns=[d for d in DIMENSIONS if d in df]).merge(
            opd[["clause_id", *[d for d in DIMENSIONS if d in opd]]], on="clause_id", how="left")

    versions = order_versions(df)
    if len(versions) < 2:
        raise ValueError(f"{mechanism_id}: need at least two versions, found {versions}")
    by_doc = {v: df[df["doc_id"] == v].sort_values("clause_index").reset_index(drop=True) for v in versions}
    stage_of = df.groupby("doc_id")["stage"].first().to_dict() if "stage" in df else {}

    pair_rows, summary_rows = [], []
    lineage_of: dict[str, str] = {}
    counter = 0
    for _, r in by_doc[versions[0]].iterrows():
        counter += 1
        lineage_of[r["clause_id"]] = f"L{counter:03d}"

    for step, (v_old, v_new) in enumerate(zip(versions[:-1], versions[1:]), start=1):
        old, new = by_doc[v_old], by_doc[v_new]
        for i, j, sim in align(old, new, match_threshold):
            o = old.iloc[i] if i is not None else None
            n = new.iloc[j] if j is not None else None
            if o is not None and n is not None:
                status = "unchanged" if sim >= unchanged_threshold else "modified"
                lineage_of[n["clause_id"]] = lineage_of[o["clause_id"]]
            elif o is not None:
                status = "deleted"
            else:
                status = "added"
                counter += 1
                lineage_of[n["clause_id"]] = f"L{counter:03d}"
            rec = {
                "mechanism_id": mechanism_id, "step": step,
                "from_doc": v_old, "to_doc": v_new,
                "from_stage": stage_of.get(v_old), "to_stage": stage_of.get(v_new),
                "lineage_id": lineage_of[(o if o is not None else n)["clause_id"]],
                "status": status, "similarity": round(sim, 3),
                "from_clause": o["clause_id"] if o is not None else None,
                "to_clause": n["clause_id"] if n is not None else None,
                "from_article": o["article"] if o is not None else None,
                "to_article": n["article"] if n is not None else None,
                "modal_from": o[modal_col] if o is not None else np.nan,
                "modal_to": n[modal_col] if n is not None else np.nan,
                "hedges_from": o["hedge_count"] if o is not None else np.nan,
                "hedges_to": n["hedge_count"] if n is not None else np.nan,
            }
            if status in ("unchanged", "modified"):
                rec["delta_modal"] = rec["modal_to"] - rec["modal_from"]
                rec["delta_hedges"] = rec["hedges_to"] - rec["hedges_from"]
                rec["direction"] = classify_change(rec["delta_modal"], rec["delta_hedges"])
                rec["words_removed"], rec["words_added"] = word_diff(o["text"], n["text"])
                for d in DIMENSIONS:
                    if d in df:
                        rec[f"delta_{d}"] = n[d] - o[d]
            else:
                rec["direction"] = status
            rec["text_from"] = o["text"] if o is not None else ""
            rec["text_to"] = n["text"] if n is not None else ""
            pair_rows.append(rec)

        p = pd.DataFrame([r for r in pair_rows if r["step"] == step])
        mod = p[p["status"].isin(["modified", "unchanged"])]
        n_mod = int((p["status"] == "modified").sum())
        soft = int((mod["direction"] == "softened").sum())
        hard = int((mod["direction"] == "hardened").sum())
        summary_rows.append({
            "mechanism_id": mechanism_id, "step": step, "from_doc": v_old, "to_doc": v_new,
            "from_stage": stage_of.get(v_old), "to_stage": stage_of.get(v_new),
            "n_from": len(old), "n_to": len(new),
            "unchanged": int((p["status"] == "unchanged").sum()), "modified": n_mod,
            "deleted": int((p["status"] == "deleted").sum()), "added": int((p["status"] == "added").sum()),
            "softened": soft, "hardened": hard, "mixed": int((mod["direction"] == "mixed").sum()),
            "softening_index": round((soft - hard) / n_mod, 3) if n_mod else np.nan,
            "binding_deleted": int(((p["status"] == "deleted") & (p["modal_from"] == 3)).sum()),
            "binding_added": int(((p["status"] == "added") & (p["modal_to"] == 3)).sum()),
            "mean_modal_from": round(old[modal_col].mean(), 3),
            "mean_modal_to": round(new[modal_col].mean(), 3),
            "share_binding_from": round((old[modal_col] == 3).mean(), 3),
            "share_binding_to": round((new[modal_col] == 3).mean(), 3),
            "hedges_from": int(old["hedge_count"].sum()), "hedges_to": int(new["hedge_count"].sum()),
        })

    lineage_rows = []
    for k, v in enumerate(versions):
        for _, r in by_doc[v].iterrows():
            lineage_rows.append({"lineage_id": lineage_of[r["clause_id"]], "version": k + 1,
                                 "doc_id": v, "stage": stage_of.get(v), "clause_id": r["clause_id"],
                                 "article": r["article"], "modal": r[modal_col],
                                 "hedges": r["hedge_count"], "text": r["text"][:160]})
    lineage = pd.DataFrame(lineage_rows).sort_values(["lineage_id", "version"]).reset_index(drop=True)
    return DraftResult(pd.DataFrame(pair_rows), pd.DataFrame(summary_rows), lineage)


def lineage_matrix(lineage: pd.DataFrame, value: str = "modal") -> pd.DataFrame:
    """Wide view: one row per clause lineage, one column per version."""
    wide = lineage.pivot_table(index="lineage_id", columns="version", values=value, aggfunc="first")
    wide.columns = [f"v{c}" for c in wide.columns]
    return wide.reset_index()
