"""One segmentation entry point, so that every command scores the way the measure was validated.

Release 1.0.0 segments with the v0.3 segmenter (:mod:`aigov.segmentation`, decision D32): the
segmentation on which test set C was drawn, coded and scored (D39). The earlier segmenter
(:mod:`aigov.segment`) is kept as ``segmenter="legacy"`` only to reproduce results from
November 2026 (pilot, test set A, training set B).
"""
from __future__ import annotations

import pandas as pd

SEGMENTERS = ("v0.3", "legacy")
# document metadata that the descriptive tables, draft comparison and warehouse read
META_KEYS = ("actor", "variable_pool", "version_order", "source_id")


def segment_documents(docs, segmenter: str = "v0.3", unit: str = "paragraph",
                      min_tokens: int | None = None) -> pd.DataFrame:
    """Clause table for ``docs`` (a list of :class:`aigov.io.Document`)."""
    if segmenter == "legacy":
        from .segment import segment_corpus
        kw = {"unit": unit}
        if min_tokens is not None:
            kw["min_tokens"] = min_tokens
        return segment_corpus(docs, **kw)
    if segmenter != "v0.3":
        raise ValueError(f"segmenter must be one of {SEGMENTERS}, not {segmenter!r}")
    from .segmentation import segment_text
    rows: list[dict] = []
    for d in docs:
        recs = segment_text(d.text, d.doc_id, d.meta)
        for r in recs:
            for k in META_KEYS:
                if k in d.meta and k not in r:
                    r[k] = d.meta[k]
        rows.extend(recs)
    df = pd.DataFrame(rows)
    if not df.empty:
        df["n_tokens"] = df["n_words"]      # name used by the descriptive tables and the score report
    return df
