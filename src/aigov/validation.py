"""Validation of the automatic deontic-strength score against blind human coding.

Workflow
--------
1. :func:`draw_blind_sample` draws a random sample of clauses and writes a CSV
   *without* the automatic scores (blind coding avoids anchoring on the machine
   answer). Each row carries the preceding clause as context for list items.
2. A coder fills ``code_clause_type`` (preamble/operative), ``code_strength``
   (0-3), ``uncertain`` (1 if unsure) and ``comment`` following
   ``docs/codebook_strength.md``.
3. :func:`score_blind` joins the codes back to the automatic scores and returns
   accuracy, quadratic weighted kappa, the confusion matrix and the list of
   disagreements. Krippendorff's alpha is reserved for agreement between two
   *human* coders (:func:`krippendorff_alpha_ordinal`).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

import numpy as np
import pandas as pd

LEVELS = [0, 1, 2, 3]
CODE_COLUMNS = ["code_clause_type", "code_strength", "uncertain", "comment"]


def draw_blind_sample(clauses: pd.DataFrame, n: int = 50, seed: int = 42,
                      operative_only: bool = False) -> pd.DataFrame:
    """Random sample in shuffled order, without any automatic score."""
    c = clauses.sort_values(["doc_id", "clause_index"]).copy()
    c["context_before"] = c.groupby("doc_id")["text"].shift(1).fillna("")
    pool = c[c["clause_type"] == "operative"] if operative_only else c
    s = pool.sample(min(n, len(pool)), random_state=seed).reset_index(drop=True)
    out = s[["clause_id", "doc_id", "para", "context_before", "text"]].copy()
    out.insert(0, "item", range(1, len(out) + 1))
    for col in CODE_COLUMNS:
        out[col] = ""
    return out


def blind_sample_coded(path: Path) -> bool:
    """True if any code column of an existing blind sample has been filled in."""
    if not Path(path).exists():
        return False
    try:
        df = pd.read_csv(path, encoding="utf-8-sig", dtype=str, keep_default_na=False)
    except Exception:
        return True
    return any(df[c].str.strip().ne("").any() for c in CODE_COLUMNS if c in df)


def weighted_kappa(a, b, levels=LEVELS) -> float:
    """Cohen's kappa with quadratic weights (ordinal agreement between two raters)."""
    a, b = np.asarray(a, int), np.asarray(b, int)
    k = len(levels)
    idx = {v: i for i, v in enumerate(levels)}
    obs = np.zeros((k, k))
    for x, y in zip(a, b):
        obs[idx[x], idx[y]] += 1
    obs /= obs.sum()
    exp = np.outer(obs.sum(1), obs.sum(0))
    w = np.array([[(i - j) ** 2 for j in range(k)] for i in range(k)]) / (k - 1) ** 2
    den = (w * exp).sum()
    return float("nan") if den == 0 else 1 - (w * obs).sum() / den


def krippendorff_alpha_ordinal(data: pd.DataFrame) -> float:
    """Krippendorff's alpha, ordinal metric. ``data``: rows = units, columns = coders (NaN = missing)."""
    values = sorted(pd.unique(data.stack().dropna()))
    if len(values) < 2:
        return float("nan")
    pos = {v: i for i, v in enumerate(values)}
    k = len(values)
    o = np.zeros((k, k))
    for _, row in data.iterrows():
        r = [pos[v] for v in row.dropna()]
        m = len(r)
        if m < 2:
            continue
        for i in range(m):
            for j in range(m):
                if i != j:
                    o[r[i], r[j]] += 1 / (m - 1)
    n_c = o.sum(1)
    n = n_c.sum()
    delta = np.zeros((k, k))
    for c in range(k):
        for d in range(k):
            lo, hi = min(c, d), max(c, d)
            delta[c, d] = (n_c[lo:hi + 1].sum() - (n_c[c] + n_c[d]) / 2) ** 2
    d_obs = (o * delta).sum() / n
    d_exp = (np.outer(n_c, n_c) * delta).sum() / (n * (n - 1))
    return float("nan") if d_exp == 0 else 1 - d_obs / d_exp


@dataclass
class ValidationResult:
    n_coded: int
    n_uncertain: int
    accuracy: float
    within_one: float
    kappa_w: float
    type_accuracy: float
    confusion: pd.DataFrame
    disagreements: pd.DataFrame = field(repr=False)


def score_blind(sample: pd.DataFrame, clauses: pd.DataFrame,
                operative_only: bool = False) -> ValidationResult | None:
    """Compare blind human codes with the automatic scores. ``None`` if nothing is coded yet.

    ``operative_only=True`` (used for test set A, decision D24) computes strength agreement
    only on clauses the human coded as operative, because preambles are outside the
    strength measure (D13); clause-type accuracy still uses every coded clause.
    """
    s = sample.copy()
    s["code_strength"] = pd.to_numeric(s["code_strength"], errors="coerce")
    coded = s[s["code_strength"].isin(LEVELS)].copy()
    if operative_only:
        typed_all = s[s["code_clause_type"].astype(str).str.strip().str.lower().isin(["preamble", "operative"])]
        coded = coded[coded["code_clause_type"].astype(str).str.strip().str.lower() == "operative"]
    if coded.empty:
        return None
    auto = clauses[["clause_id", "clause_type", "modal_primary", "modal_terms"]]
    m = coded.drop(columns=[c for c in ("modal_primary", "modal_terms") if c in coded]).merge(
        auto, on="clause_id", how="left")
    m["code_strength"] = m["code_strength"].astype(int)
    m["modal_primary"] = m["modal_primary"].astype(int)
    typed = m[m["code_clause_type"].astype(str).str.strip().isin(["preamble", "operative"])]
    conf = pd.crosstab(pd.Categorical(m["modal_primary"], LEVELS), pd.Categorical(m["code_strength"], LEVELS),
                       rownames=["automatic"], colnames=["human"], dropna=False)
    dis = m[m["modal_primary"] != m["code_strength"]][
        ["item", "clause_id", "modal_primary", "code_strength", "modal_terms", "comment", "text"]]
    return ValidationResult(
        n_coded=len(m),
        n_uncertain=int(pd.to_numeric(m["uncertain"], errors="coerce").fillna(0).eq(1).sum()),
        accuracy=float((m["modal_primary"] == m["code_strength"]).mean()),
        within_one=float(((m["modal_primary"] - m["code_strength"]).abs() <= 1).mean()),
        kappa_w=weighted_kappa(m["modal_primary"], m["code_strength"]),
        type_accuracy=float((typed["clause_type"] == typed["code_clause_type"].str.strip()).mean())
        if len(typed) else float("nan"),
        confusion=conf,
        disagreements=dis.reset_index(drop=True),
    )


def rematch(labels: pd.DataFrame, clauses: pd.DataFrame, min_ratio: float = 0.8) -> pd.DataFrame:
    """Attach labels to the clauses of the *current* segmentation by text, not by clause_id.

    Clause ids depend on segmentation (a fix that splits or merges paragraphs
    shifts every later index), while a human label belongs to a piece of text.
    Within the same document, exact text match first; otherwise the clause with
    the highest similarity on the first 200 characters, if it reaches
    ``min_ratio``. Adds ``match`` ('exact', 'fuzzy', 'none') and ``match_ratio``,
    and replaces ``clause_id`` with the id in ``clauses``.
    """
    from difflib import SequenceMatcher

    def norm(t: str) -> str:
        return " ".join(str(t).split()).lower()

    by_doc = {d: g for d, g in clauses.groupby("doc_id")}
    out = labels.copy()
    out["label_clause_id"] = out["clause_id"]
    ids, how, ratios = [], [], []
    for _, r in out.iterrows():
        g = by_doc.get(r["doc_id"])
        if g is None:
            ids.append(None); how.append("none"); ratios.append(0.0); continue
        t = norm(r["text"])
        exact = g[g["text"].map(norm) == t]
        if len(exact):
            ids.append(exact["clause_id"].iloc[0]); how.append("exact"); ratios.append(1.0); continue
        head = t[:200]
        scores = g["text"].map(lambda x: SequenceMatcher(None, head, norm(x)[:200]).ratio())
        best = scores.idxmax()
        if scores[best] >= min_ratio:
            ids.append(g.loc[best, "clause_id"]); how.append("fuzzy"); ratios.append(round(float(scores[best]), 3))
        else:
            ids.append(None); how.append("none"); ratios.append(round(float(scores[best]), 3))
    out["clause_id"], out["match"], out["match_ratio"] = ids, how, ratios
    return out
