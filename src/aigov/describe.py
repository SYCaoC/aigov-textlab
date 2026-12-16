"""Descriptive analysis of a clause table and its corpus.

All functions take the clause table produced by ``segment_corpus`` and
annotated by ``HedgeAnalyzer`` (columns ``modal_primary``, ``hedge_count``...),
or a list of ``Document`` objects, and return tidy pandas tables.
"""

from __future__ import annotations

from typing import Iterable, Sequence

import pandas as pd

from .io import Document, load_yaml
from .lexicon import Lexicon
from .text import count_tokens, lang_key, strip_markdown

MODAL_LABELS = {0: "no deontic marker", 1: "exhortation / permission", 2: "commitment", 3: "binding"}
SHARE_COLS = {0: "share_none", 1: "share_exhortation", 2: "share_commitment", 3: "share_binding"}
DOC_KEYS = ["doc_id", "mechanism_id", "doc_type", "stage", "version_order", "date"]


def outcome_pool(clauses: pd.DataFrame) -> pd.DataFrame:
    """Keep output texts (variable_pool DV) when the column is present."""
    if "variable_pool" in clauses and clauses["variable_pool"].notna().any():
        return clauses[clauses["variable_pool"].fillna("DV").str.upper() == "DV"]
    return clauses


def corpus_overview(clauses: pd.DataFrame) -> pd.DataFrame:
    """One row per document: size and clause composition."""
    keys = [k for k in DOC_KEYS if k in clauses]
    g = clauses.groupby(keys, dropna=False)
    out = g.agg(n_clauses=("clause_id", "count"),
                n_operative=("clause_type", lambda s: int((s == "operative").sum())),
                n_tokens=("n_tokens", "sum")).reset_index()
    if "date" in out:
        out["date"] = pd.to_datetime(out["date"], errors="coerce").dt.date
        out = out.sort_values(["date", "doc_id"], na_position="last")
    return out.reset_index(drop=True)


def obligation_profile(clauses: pd.DataFrame, operative_only: bool = True) -> pd.DataFrame:
    """Deontic strength and hedging per document (operative clauses by default)."""
    df = clauses[clauses["clause_type"] == "operative"] if operative_only else clauses
    keys = [k for k in DOC_KEYS if k in df]
    rows = []
    hedge_cols = [c for c in df.columns if c.startswith("hedge_") and c not in ("hedge_count", "hedge_density", "hedge_terms")]
    for key, g in df.groupby(keys, dropna=False):
        rec = dict(zip(keys, key if isinstance(key, tuple) else (key,)))
        n = len(g)
        rec["n_operative"] = n
        for level, col in SHARE_COLS.items():
            rec[col] = round((g["modal_primary"] == level).mean(), 3)
        rec["mean_modal"] = round(g["modal_primary"].mean(), 3)
        rec["share_hedged"] = round((g["hedge_count"] > 0).mean(), 3)
        rec["hedges_per_100_tokens"] = round(100 * g["hedge_count"].sum() / max(g["n_tokens"].sum(), 1), 3)
        for c in hedge_cols:
            rec[c] = int(g[c].sum())
        rows.append(rec)
    out = pd.DataFrame(rows)
    if not out.empty and "date" in out:
        out = out.assign(_d=pd.to_datetime(out["date"], errors="coerce")).sort_values(["_d", "doc_id"]).drop(columns="_d")
    return out.reset_index(drop=True)


def modal_terms(clauses: pd.DataFrame, top: int = 15) -> pd.DataFrame:
    """Most frequent deontic markers in operative clauses, with their strength."""
    df = clauses[(clauses["clause_type"] == "operative") & clauses["modal_terms"].fillna("").ne("")]
    first = df["modal_terms"].str.split("; ").str[0]
    out = pd.DataFrame({"term": first, "level": df["modal_primary"]}).value_counts().reset_index(name="n")
    return out.head(top)


class KeyTerms:
    def __init__(self, path: str | None = None):
        cfg = load_yaml(path, "key_terms.yaml")
        self.lexicons = {lang: Lexicon.from_mapping(groups) for lang, groups in cfg.items()}
        self.groups = list(dict.fromkeys(g for groups in cfg.values() for g in groups))

    def frequencies(self, docs: Iterable[Document], per: int = 1000) -> pd.DataFrame:
        """Group frequencies per ``per`` tokens for each document."""
        rows = []
        for d in docs:
            lex = self.lexicons[lang_key(d.language, tuple(self.lexicons))]
            n = max(count_tokens(d.text), 1)
            counts = lex.count(d.text, weighted=False)
            rows.append({**{k: d.get(k) for k in DOC_KEYS}, "n_tokens": n,
                         **{g: round(per * counts.get(g, 0) / n, 3) for g in self.groups}})
        out = pd.DataFrame(rows)
        if not out.empty:
            out["date"] = out["date"].astype(str)
        return out


def kwic(docs: Iterable[Document], term: str, width: int = 60, limit: int | None = None) -> pd.DataFrame:
    """Keyword-in-context lines for a phrase (same syntax as lexicon entries)."""
    lex = Lexicon.from_mapping({"q": [term]})
    rows = []
    for d in docs:
        text = strip_markdown(d.text)
        for h in lex.find(text):
            rows.append({"doc_id": d.doc_id, "mechanism_id": d.get("mechanism_id"),
                         "left": text[max(0, h.start - width):h.start],
                         "match": h.text, "right": text[h.end:h.end + width]})
            if limit and len(rows) >= limit:
                return pd.DataFrame(rows)
    return pd.DataFrame(rows, columns=["doc_id", "mechanism_id", "left", "match", "right"])


def mechanisms_with_versions(clauses: pd.DataFrame) -> list[str]:
    df = outcome_pool(clauses)
    if "mechanism_id" not in df:
        return []
    counts = df.groupby("mechanism_id")["doc_id"].nunique()
    multi = set(counts[counts > 1].index)
    if "doc_type" in df:
        # a drafting trajectory needs at least one draft; several final texts of one
        # forum (e.g. successive G7 communiques) are different documents, not versions
        has_draft = set(df.loc[df["doc_type"].fillna("").str.lower() == "draft", "mechanism_id"])
        multi &= has_draft
    return sorted(multi)


def short_label(doc_id: str, max_len: int = 28) -> str:
    return doc_id if len(doc_id) <= max_len else doc_id[: max_len - 1] + "…"


__all__: Sequence[str] = [
    "corpus_overview", "obligation_profile", "modal_terms", "KeyTerms", "kwic",
    "mechanisms_with_versions", "outcome_pool",
]
