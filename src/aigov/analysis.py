"""Inferential and comparative analyses that need no manual coding.

A. ``softening_*``   Are stronger obligations more likely to be weakened during drafting?
                     Clause-level logistic regression on aligned draft transitions.
B. ``reuse_*``       Do AI governance texts reuse each other's wording?
                     Word n-gram shingling, containment, directed reuse network.
C. ``log_odds``      Which words distinguish two groups of texts?
                     Weighted log-odds ratio with an informative Dirichlet prior
                     (Monroe, Colaresi & Quinn 2008).

All functions return tidy DataFrames so that every number shown in the book
can be inspected and exported.
"""

from __future__ import annotations

import math
import re
from collections import Counter
from dataclasses import dataclass
from typing import Iterable, Sequence

import numpy as np
import pandas as pd

from .io import Document
from .text import strip_markdown

# ---------------------------------------------------------------------------
# A. Softening during drafting
# ---------------------------------------------------------------------------
MODAL_NAMES = {0: "none", 1: "exhortation", 2: "commitment", 3: "binding"}


def softening_dataset(transitions: pd.DataFrame, clauses: pd.DataFrame | None = None) -> pd.DataFrame:
    """One row per clause that exists in version t, with its fate in version t+1.

    ``weakened`` = deleted, or kept with a lower deontic strength or more hedges
    (direction 'softened' or 'mixed'). Added clauses are dropped: they have no
    starting state.
    """
    t = transitions[transitions["status"] != "added"].copy()
    t["deleted"] = (t["status"] == "deleted").astype(int)
    t["softened"] = t["direction"].isin(["softened", "mixed"]).astype(int)
    t["weakened"] = ((t["deleted"] == 1) | (t["softened"] == 1)).astype(int)
    t["modal_from"] = t["modal_from"].astype(int)
    t["modal_level"] = pd.Categorical(t["modal_from"].map(MODAL_NAMES),
                                      categories=list(MODAL_NAMES.values()))
    t["binding"] = (t["modal_from"] == 3).astype(int)
    t["hedged"] = (t["hedges_from"].fillna(0) > 0).astype(int)
    if clauses is not None and "n_tokens" in clauses:
        tok = clauses.set_index("clause_id")["n_tokens"]
        t["log_tokens"] = np.log(t["from_clause"].map(tok).astype(float).clip(lower=1))
    t["transition"] = t["mechanism_id"] + " " + t["step"].astype(str)
    keep = ["mechanism_id", "step", "transition", "lineage_id", "from_clause", "modal_from", "modal_level",
            "binding", "hedged", "log_tokens", "deleted", "softened", "weakened"]
    return t[[c for c in keep if c in t]].reset_index(drop=True)


def wilson(k: int, n: int, z: float = 1.96) -> tuple[float, float]:
    """Wilson score interval for a proportion."""
    if n == 0:
        return (math.nan, math.nan)
    p = k / n
    den = 1 + z * z / n
    centre = (p + z * z / (2 * n)) / den
    half = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / den
    return centre - half, centre + half


def softening_rates(data: pd.DataFrame, outcome: str = "weakened",
                    by: Sequence[str] = ("modal_level",)) -> pd.DataFrame:
    """Share of clauses with the outcome, with 95% Wilson intervals."""
    rows = []
    for key, g in data.groupby(list(by), observed=True):
        k, n = int(g[outcome].sum()), len(g)
        lo, hi = wilson(k, n)
        rows.append({**dict(zip(by, key if isinstance(key, tuple) else (key,))),
                     "n": n, "k": k, "rate": k / n, "ci_low": lo, "ci_high": hi})
    return pd.DataFrame(rows)


@dataclass
class ModelResult:
    formula: str
    table: pd.DataFrame       # odds ratios with 95% CI and p-values
    n: int
    n_clusters: int
    pseudo_r2: float
    summary_text: str
    converged: bool = True


def softening_model(data: pd.DataFrame, outcome: str = "weakened",
                    formula_rhs: str = "C(modal_level, Treatment('exhortation')) + hedged + log_tokens + C(transition)",
                    cluster: str = "lineage_id") -> ModelResult:
    """Logit of the outcome on starting strength, with transition fixed effects.

    Standard errors are clustered by clause lineage, because one clause can be
    observed at several drafting steps.
    """
    import statsmodels.formula.api as smf

    df = data.dropna(subset=[outcome, cluster]).copy()
    if "C(transition)" in formula_rhs:
        # steps where the outcome never (or always) occurs are perfectly predicted by their fixed
        # effect and carry no information about the other coefficients: drop them, as in FE logit
        var = df.groupby("transition")[outcome].transform(lambda s: s.nunique() > 1)
        df = df[var]
    groups = pd.factorize(df[cluster])[0]
    formula = f"{outcome} ~ {formula_rhs}"
    import warnings
    from statsmodels.tools.sm_exceptions import ConvergenceWarning
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", ConvergenceWarning)   # reported via ``converged`` instead
        fit = smf.logit(formula, data=df).fit(disp=False, cov_type="cluster", cov_kwds={"groups": groups},
                                              maxiter=200)
    ci = fit.conf_int()
    table = pd.DataFrame({
        "term": fit.params.index,
        "coef": fit.params.values,
        "odds_ratio": np.exp(fit.params.values),
        "or_low": np.exp(ci[0].values),
        "or_high": np.exp(ci[1].values),
        "p_value": fit.pvalues.values,
    })
    table["term"] = (table["term"].str.replace(r"C\(modal_level, Treatment\('exhortation'\)\)\[T\.(\w+)\]",
                                               r"strength: \1 (vs exhortation)", regex=True)
                     .str.replace(r"C\(transition\)\[T\.(.+)\]", r"step: \1", regex=True))
    return ModelResult(formula, table, int(fit.nobs), int(len(set(groups))), float(fit.prsquared),
                       str(fit.summary()), bool(fit.mle_retvals.get("converged", True)))


# ---------------------------------------------------------------------------
# B. Text reuse
# ---------------------------------------------------------------------------
WORD_RE = re.compile(r"[a-z][a-z\-']*[a-z]|[a-z]")
TAG_RE = re.compile(r"<[^>]{1,20}>")


def words(text: str) -> list[str]:
    return WORD_RE.findall(strip_markdown(TAG_RE.sub(" ", text)).lower())


def operative_texts(clauses: pd.DataFrame) -> dict[str, str]:
    """Concatenate each document's operative clauses (drops preambles and front matter)."""
    op = clauses[clauses["clause_type"] == "operative"].sort_values(["doc_id", "clause_index"])
    return op.groupby("doc_id")["text"].apply(" ".join).to_dict()


def shingles(text: str, n: int = 6) -> set[tuple[str, ...]]:
    w = words(text)
    return {tuple(w[i:i + n]) for i in range(max(0, len(w) - n + 1))}


def reuse_matrix(docs: Sequence[Document], n: int = 6, texts: dict[str, str] | None = None) -> pd.DataFrame:
    """Pairwise containment: share of the target's n-grams already present in the source.

    Long-form table with one row per ordered pair (source, target). Only
    directions where the source is not later than the target are meaningful
    as reuse; ``earlier`` flags them. ``texts`` overrides the full text, e.g.
    with :func:`operative_texts` to exclude preambles and boilerplate.
    """
    texts = texts or {}
    sh = {d.doc_id: shingles(texts.get(d.doc_id, d.text), n) for d in docs}
    meta = {d.doc_id: (d.get("mechanism_id"), pd.to_datetime(str(d.get("date")), errors="coerce")) for d in docs}
    rows = []
    for s in sh:
        for t in sh:
            if s == t or not sh[t]:
                continue
            inter = len(sh[s] & sh[t])
            ms, ds = meta[s]
            mt, dt = meta[t]
            rows.append({
                "source": s, "target": t, "source_mechanism": ms, "target_mechanism": mt,
                "source_date": ds, "target_date": dt, "shared": inter,
                "containment": inter / len(sh[t]),
                "jaccard": inter / len(sh[s] | sh[t]) if (sh[s] | sh[t]) else 0.0,
                "same_mechanism": ms == mt,
                "earlier": bool(pd.notna(ds) and pd.notna(dt) and ds <= dt),
            })
    return pd.DataFrame(rows)


def reuse_edges(matrix: pd.DataFrame, threshold: float = 0.05, cross_mechanism_only: bool = True) -> pd.DataFrame:
    """Directed edges source -> target: source is earlier and covers >= threshold of the target."""
    e = matrix[matrix["earlier"] & (matrix["containment"] >= threshold)]
    if cross_mechanism_only:
        e = e[~e["same_mechanism"]]
    return e.sort_values("containment", ascending=False).reset_index(drop=True)


def reuse_graph(edges: pd.DataFrame, nodes: Iterable[str] | None = None):
    import networkx as nx

    g = nx.DiGraph()
    if nodes is not None:
        g.add_nodes_from(nodes)
    for r in edges.itertuples():
        g.add_edge(r.source, r.target, weight=r.containment)
    return g


def reused_passages(source: Document, target: Document, n: int = 6, min_len: int = 12) -> pd.DataFrame:
    """Maximal runs of the target's words that also occur as n-grams in the source."""
    src = shingles(source.text, n)
    w = words(target.text)
    hit = [tuple(w[i:i + n]) in src for i in range(max(0, len(w) - n + 1))]
    rows, i = [], 0
    while i < len(hit):
        if hit[i]:
            j = i
            while j + 1 < len(hit) and hit[j + 1]:
                j += 1
            length = j - i + n
            if length >= min_len:
                rows.append({"start": i, "n_words": length, "passage": " ".join(w[i:i + length])})
            i = j + 1
        else:
            i += 1
    return pd.DataFrame(rows, columns=["start", "n_words", "passage"]).sort_values("n_words", ascending=False)


# ---------------------------------------------------------------------------
# C. Weighted log-odds with informative Dirichlet prior
# ---------------------------------------------------------------------------
STOPWORDS = set("""
a about above after again against all also am an and any are as at be because been before being below between
both but by can could did do does doing down during each few for from further had has have having he her here
hers herself him himself his how i if in into is it its itself just me more most my myself no nor not now of off
on once only or other our ours ourselves out over own same she should so some such than that the their theirs
them themselves then there these they this those through to too under until up very was we were what when where
which while who whom why will with would you your yours yourself yourselves within including inter alia well
upon thereof therein whereas shall may must also its per via etc i ii iii iv v vi vii viii ix x
""".split())


def ngram_counts(texts: Iterable[str], ngram: tuple[int, int] = (1, 2), min_len: int = 3) -> Counter:
    c: Counter = Counter()
    for t in texts:
        w = [x for x in words(t) if len(x) >= min_len and x not in STOPWORDS]
        for n in range(ngram[0], ngram[1] + 1):
            c.update(" ".join(w[i:i + n]) for i in range(len(w) - n + 1))
    return c


def log_odds(group_a: Iterable[str], group_b: Iterable[str], background: Iterable[str] | None = None,
             prior_size: float = 500.0, ngram: tuple[int, int] = (1, 2), min_count: int = 3) -> pd.DataFrame:
    """Weighted log-odds ratio of each term in group A vs group B (Monroe et al. 2008, eq. 22).

    The prior a_w is proportional to the term's frequency in ``background``
    (default: both groups pooled), scaled to a total of ``prior_size``
    pseudo-counts. ``z`` > 1.96 means the term is distinctive of A; < -1.96 of B.
    """
    ya, yb = ngram_counts(group_a, ngram), ngram_counts(group_b, ngram)
    bg = ngram_counts(background, ngram) if background is not None else ya + yb
    na, nb, nbg = sum(ya.values()), sum(yb.values()), sum(bg.values())
    a0 = prior_size
    rows = []
    for w in set(ya) | set(yb):
        if ya[w] + yb[w] < min_count:
            continue
        aw = a0 * (bg[w] + 0.01) / nbg
        la = math.log((ya[w] + aw) / (na + a0 - ya[w] - aw))
        lb = math.log((yb[w] + aw) / (nb + a0 - yb[w] - aw))
        delta = la - lb
        var = 1 / (ya[w] + aw) + 1 / (yb[w] + aw)
        rows.append({"term": w, "count_a": ya[w], "count_b": yb[w], "delta": delta,
                     "z": delta / math.sqrt(var)})
    return pd.DataFrame(rows).sort_values("z", ascending=False).reset_index(drop=True)


SELF_REFERENCES = set("""
oecd council convention parties party summit summits france united kingdom korea japan italy canada g7 g20
recommendation resolution resolutions assembly general secretary-general nations committee ministers
leaders declaration statement hiroshima bletchley seoul paris apulia kananaskis
""".split())


def distinctive_terms(groups: dict[str, list[str]], prior_size: float = 500.0, top: int = 10,
                      ngram: tuple[int, int] = (1, 2), min_count: int = 5,
                      exclude: set[str] | None = None) -> pd.DataFrame:
    """For each group, the terms most distinctive of it against all other groups pooled.

    One-vs-rest application of :func:`log_odds`, with every group's text as the
    background. Scales to any number of groups (organisations, forum types,
    sovereignty models); returns the ``top`` terms per group, ranked by z.
    """
    out = []
    exclude = exclude or set()
    everything = [t for ts in groups.values() for t in ts]
    for g, texts in groups.items():
        rest = [t for h, ts in groups.items() if h != g for t in ts]
        if not texts or not rest:
            continue
        lo = log_odds(texts, rest, background=everything, prior_size=prior_size, ngram=ngram,
                      min_count=min_count)
        if exclude:                               # drop self-references (institution and place names)
            lo = lo[~lo["term"].str.split().map(lambda ws: any(w in exclude for w in ws))]
        lo = lo.head(top)
        out.append(lo.assign(group=g, rank=range(1, len(lo) + 1)))
    if not out:
        return pd.DataFrame(columns=["group", "rank", "term", "count_a", "count_b", "delta", "z"])
    return pd.concat(out, ignore_index=True)[["group", "rank", "term", "count_a", "count_b", "delta", "z"]]
