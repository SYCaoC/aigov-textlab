"""Leak-free annotation samples: pilot, test set (A) and training set (B).

Negotiation drafts repeat most clauses almost word for word. If one copy of a
clause is in the training or pilot set and another copy in the test set, the
test set has "seen the answer" and accuracy is overstated. So clauses are first
grouped into near-duplicate families, and whole families are assigned to one set:

1. ``near_duplicate_groups``: within each mechanism, clauses whose word 6-gram
   Jaccard similarity is >= 0.5 (or whose normalised text is identical) are linked;
   connected components are families.
2. ``make_splits``: families touching the pilot sample are excluded; from the rest,
   ``n_test`` families go to the test set and ``n_train`` to the training set, one
   randomly chosen clause per family, with a fixed seed. The assignment of every
   family is written to ``split_manifest.csv`` so the split can be audited and
   reproduced.
"""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd

from .analysis import shingles
from .validation import CODE_COLUMNS


def _norm(t: str) -> str:
    return " ".join(str(t).lower().split())


def near_duplicate_groups(clauses: pd.DataFrame, n: int = 6, threshold: float = 0.5,
                          by: str = "mechanism_id") -> pd.Series:
    """Family id for every clause (index aligned with ``clauses``)."""
    parent = {i: i for i in clauses.index}

    def find(x):
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    def union(a, b):
        ra, rb = find(a), find(b)
        if ra != rb:
            parent[rb] = ra

    for _, g in clauses.groupby(by if by in clauses else "doc_id", dropna=False):
        idx = list(g.index)
        sh = {i: shingles(clauses.at[i, "text"], n) for i in idx}
        normed = {i: _norm(clauses.at[i, "text"]) for i in idx}
        for a_pos, a in enumerate(idx):
            for b in idx[a_pos + 1:]:
                if normed[a] == normed[b]:
                    union(a, b)
                    continue
                sa, sb = sh[a], sh[b]
                if not sa or not sb:
                    continue
                inter = len(sa & sb)
                if inter and inter / len(sa | sb) >= threshold:
                    union(a, b)
    roots = {i: find(i) for i in clauses.index}
    codes = {r: k for k, r in enumerate(sorted(set(roots.values())))}
    return pd.Series({i: f"F{codes[r]:05d}" for i, r in roots.items()})


def make_splits(clauses: pd.DataFrame, pilot_ids: set[str], n_test: int = 150, n_train: int = 300,
                seed: int = 20261121, min_tokens: int = 4) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    """Return (test, train, manifest). ``clauses`` must have clause_id, doc_id, mechanism_id, text."""
    c = clauses[clauses["n_tokens"] >= min_tokens].copy() if "n_tokens" in clauses else clauses.copy()
    c["family"] = near_duplicate_groups(c)
    pilot_fams = set(c.loc[c["clause_id"].isin(pilot_ids), "family"])
    fams = sorted(set(c["family"]) - pilot_fams)
    rng = np.random.default_rng(seed)
    order = list(rng.permutation(fams))
    test_f, train_f = set(order[:n_test]), set(order[n_test:n_test + n_train])

    def pick(fset, name):
        rows = []
        for f in sorted(fset):
            g = c[c["family"] == f]
            rows.append(g.loc[rng.choice(g.index)])
        out = pd.DataFrame(rows)
        out = out.sample(frac=1, random_state=seed).reset_index(drop=True)
        out.insert(0, "item", range(1, len(out) + 1))
        out["set"] = name
        return out

    test, train = pick(test_f, "test"), pick(train_f, "train")
    fam_set = {**{f: "pilot" for f in pilot_fams}, **{f: "test" for f in test_f}, **{f: "train" for f in train_f}}
    manifest = c[["clause_id", "doc_id", "mechanism_id", "family"]].copy()
    manifest["set"] = manifest["family"].map(fam_set).fillna("unused")
    manifest["seed"] = seed
    return test, train, manifest


def blind_sheet(sample: pd.DataFrame, clauses: pd.DataFrame, corpus_dir: str | Path = "corpus") -> pd.DataFrame:
    """Coding sheet without automatic scores, with context and source file."""
    files = {p.stem: str(p.as_posix()) for p in Path(corpus_dir).rglob("*.md")}
    c = clauses.sort_values(["doc_id", "clause_index"]).copy()
    c["context_before"] = c.groupby("doc_id")["text"].shift(1).fillna("")
    s = sample[["item", "clause_id"]].merge(c[["clause_id", "doc_id", "para", "context_before", "text"]],
                                             on="clause_id", how="left")
    s.insert(s.columns.get_loc("para") + 1, "source_file", s["doc_id"].map(files))
    for col in CODE_COLUMNS:
        s[col] = ""
    return s
