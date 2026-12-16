"""Analytical data store: one DuckDB file plus Parquet exports.

Tables
------
documents    one row per document: metadata, provenance (source URL, checksum), size
clauses      one row per clause: structure, deontic strength, hedges
transitions  one row per clause per drafting step (aligned old -> new version)
manifest     raw/manifest.csv as collected (provenance of every file)
checks       data-quality checks run at build time (stage, name, passed, n_failed, detail)

The store is rebuilt from the corpus on every run, so it is always consistent
with the Markdown files and the lexicons in use. Every table carries a
``built_at`` timestamp and the package version, so results in the book can
be traced to the exact build that produced them.
"""

from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path

import pandas as pd

from . import __version__
from .checks import (Check, check_clauses, check_corpus, check_documents, check_manifest,
                     check_transitions)
from .describe import mechanisms_with_versions, outcome_pool
from .drafts import analyze_drafts
from .hedging import HedgeAnalyzer
from .io import load_corpus, load_yaml
from .pipeline import segment_documents

DOC_SCHEMA = {
    "doc_id": "object", "mechanism_id": "object", "organization": "object", "forum_type": "object",
    "doc_type": "object", "variable_pool": "object",
    "stage": "object", "version_order": "float64", "date": "datetime64[ns]", "language": "object",
    "source_url": "object", "sha256": "object", "n_clauses": "int64", "n_operative": "int64",
    "n_tokens": "int64",
}
CLAUSE_COLUMNS = ["clause_id", "doc_id", "mechanism_id", "clause_index", "article", "para", "heading",
                  "clause_type", "n_tokens", "modal_primary", "modal_max", "modal_source", "modal_terms",
                  "hedge_count", "hedge_density", "hedge_terms", "text"]
TRANSITION_COLUMNS = ["mechanism_id", "step", "from_doc", "to_doc", "from_stage", "to_stage", "lineage_id",
                      "status", "similarity", "from_clause", "to_clause", "modal_from", "modal_to",
                      "hedges_from", "hedges_to", "delta_modal", "delta_hedges", "direction",
                      "words_removed", "words_added", "text_from", "text_to"]


# ---------------------------------------------------------------------------
# Build
# ---------------------------------------------------------------------------
def organization_of(mechanism_ids, config: str | Path | None = None) -> pd.DataFrame:
    """Map mechanism ids to organisation and forum type (longest matching prefix wins)."""
    rules = sorted(load_yaml(config, "organizations.yaml")["organizations"],
                   key=lambda r: len(r["prefix"]), reverse=True)
    rows = []
    for m in mechanism_ids:
        hit = next((r for r in rules if str(m).startswith(r["prefix"])), None)
        rows.append({"mechanism_id": m, "organization": hit["organization"] if hit else None,
                     "forum_type": hit["forum_type"] if hit else None})
    return pd.DataFrame(rows, columns=["mechanism_id", "organization", "forum_type"])


def build_tables(corpus_dir: str | Path, manifest: str | Path | None = None,
                 unit: str = "paragraph", segmenter: str = "v0.3") -> dict[str, pd.DataFrame]:
    """Segment, annotate and align the corpus into tidy tables."""
    docs = load_corpus(corpus_dir)
    corpus_checks = check_corpus(docs)
    clauses = HedgeAnalyzer().annotate(segment_documents(docs, segmenter=segmenter, unit=unit))

    meta = pd.DataFrame([{**{k: d.get(k) for k in ("mechanism_id", "doc_type", "variable_pool", "stage",
                                                   "version_order", "date", "language", "source_url",
                                                   "sha256")}, "doc_id": d.doc_id} for d in docs])
    manifest_df = None
    if manifest and Path(manifest).exists():
        manifest_df = pd.read_csv(manifest, dtype=str, keep_default_na=False)
        man = manifest_df[["doc_id", "source_url", "sha256"]]
        meta = meta.drop(columns=["source_url", "sha256"]).merge(man, on="doc_id", how="left")
    size = clauses.groupby("doc_id").agg(
        n_clauses=("clause_id", "count"),
        n_operative=("clause_type", lambda s: int((s == "operative").sum())),
        n_tokens=("n_tokens", "sum")).reset_index()
    documents = meta.merge(size, on="doc_id", how="left").fillna({"n_clauses": 0, "n_operative": 0, "n_tokens": 0})
    documents = documents.merge(organization_of(documents["mechanism_id"].unique()), on="mechanism_id",
                                how="left")
    documents["version_order"] = pd.to_numeric(documents["version_order"], errors="coerce")
    documents["date"] = pd.to_datetime(documents["date"].astype(str), errors="coerce")
    for c in ("n_clauses", "n_operative", "n_tokens"):
        documents[c] = documents[c].astype("int64")
    documents = documents[list(DOC_SCHEMA)].sort_values(["mechanism_id", "version_order", "date"])

    trans = []
    for mech in mechanisms_with_versions(clauses):
        res = analyze_drafts(outcome_pool(clauses), mech)
        trans.append(res.pairs)
    transitions = (pd.concat(trans, ignore_index=True) if trans
                   else pd.DataFrame(columns=TRANSITION_COLUMNS))
    transitions = transitions[[c for c in TRANSITION_COLUMNS if c in transitions]]

    stamp = datetime.now(timezone.utc).isoformat(timespec="seconds")
    out = {"documents": documents.reset_index(drop=True),
           "clauses": clauses[[c for c in CLAUSE_COLUMNS if c in clauses]].reset_index(drop=True),
           "transitions": transitions.reset_index(drop=True)}
    if manifest_df is not None:
        out["manifest"] = manifest_df
    for df in out.values():
        df["built_at"] = stamp
        df["aigov_version"] = __version__
    out["_corpus_checks"] = corpus_checks          # carried to validate(), not written as a table
    out["_raw_dir"] = Path(manifest).parent if manifest_df is not None else None
    return out


# ---------------------------------------------------------------------------
# Validation
# ---------------------------------------------------------------------------
def validate(tables: dict) -> list[Check]:
    """Run the stage contracts of :mod:`aigov.checks` on the built tables."""
    out: list[Check] = []
    if "manifest" in tables:
        out += check_manifest(tables["manifest"], tables.get("_raw_dir"))
    out += tables.get("_corpus_checks", [])
    out += check_clauses(tables["clauses"])
    out += check_transitions(tables["transitions"])
    out += check_documents(tables["documents"], tables["clauses"])
    return out


# ---------------------------------------------------------------------------
# Persist
# ---------------------------------------------------------------------------
def write_store(tables: dict[str, pd.DataFrame], out_dir: str | Path,
                checks: list[Check] | None = None) -> Path:
    """Write Parquet files and a DuckDB database; return the database path."""
    import duckdb

    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    checks = checks if checks is not None else validate(tables)
    from .checks import to_frame
    all_tables = {k: v for k, v in tables.items() if not k.startswith("_")}
    all_tables["checks"] = to_frame(checks)
    db_path = out / "aigov.duckdb"
    if db_path.exists():
        db_path.unlink()
    con = duckdb.connect(str(db_path))
    try:
        for name, df in all_tables.items():
            con.register("_df", df)
            con.execute(f"CREATE TABLE {name} AS SELECT * FROM _df")
            con.unregister("_df")
            parquet = (out / f"{name}.parquet").as_posix().replace("'", "''")
            con.execute(f"COPY {name} TO '{parquet}' (FORMAT PARQUET)")
    finally:
        con.close()
    return db_path


def build_store(corpus_dir: str | Path, out_dir: str | Path, manifest: str | Path | None = None,
                unit: str = "paragraph") -> tuple[Path, list[Check], dict[str, pd.DataFrame]]:
    tables = build_tables(corpus_dir, manifest, unit)
    checks = validate(tables)
    return write_store(tables, out_dir, checks), checks, tables


def query(db_path: str | Path, sql: str) -> pd.DataFrame:
    """Run a read-only SQL query against the store."""
    import duckdb

    con = duckdb.connect(str(db_path), read_only=True)
    try:
        return con.execute(sql).df()
    finally:
        con.close()
