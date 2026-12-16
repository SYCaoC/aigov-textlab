"""Data validation for every pipeline stage.

Each stage has a declared contract (required columns, types, allowed values,
formats). ``check_<stage>`` returns a list of :class:`Check` results instead
of raising, so a build can report every problem at once; ``assert_ok`` turns
failures into an exception when a hard stop is wanted.

Stage         Input checked                  Examples of rules
-----------   ----------------------------   ------------------------------------------------
collection    raw/manifest.csv               doc_id unique, ISO dates, http(s) URL,
                                             SHA-256 has 64 hex chars and is unique (dedup),
                                             every listed file exists on disk
conversion    corpus/*.md front matter       required keys present, doc_type / variable_pool
                                             in the allowed sets, dates parse, non-empty body
clauses       clause table                   clause_id unique, modal strength in 0..3,
                                             clause_type in {preamble, operative, noise}
transitions   aligned draft pairs            status values valid, similarity in [0, 1],
                                             deleted rows have no target, added rows no source
documents     warehouse documents table      every output text has a date and a checksum
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Iterable

import pandas as pd

ISO_DATE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
SHA256 = re.compile(r"^[0-9a-f]{64}$")
URL = re.compile(r"^https?://\S+$")

DOC_TYPES = {"draft", "final", "position", "report", "explanatory_report", "meeting_report", "other"}
POOLS = {"DV", "IV", "CONTEXT", "PROCESS"}
STATUSES = {"unchanged", "modified", "deleted", "added"}

MANIFEST_COLUMNS = ["file", "doc_id", "mechanism_id", "doc_type", "variable_pool", "date", "source_url", "sha256"]
FRONT_MATTER_KEYS = ["doc_id", "mechanism_id", "doc_type", "variable_pool", "date"]


@dataclass
class Check:
    name: str
    passed: bool
    detail: str = ""
    stage: str = ""
    n_failed: int = 0


class ValidationError(ValueError):
    pass


def _rule(stage: str, name: str, bad: Callable[[], pd.Series | list]) -> Check:
    """``bad`` returns the offending ids (empty = pass). Exceptions become failures."""
    try:
        offenders = list(bad())
    except Exception as exc:  # a broken rule must never crash the build
        return Check(name, False, f"rule raised {exc!r}", stage, -1)
    shown = ", ".join(map(str, offenders[:8])) + (" ..." if len(offenders) > 8 else "")
    return Check(name, not offenders, shown, stage, len(offenders))


def _missing_columns(stage: str, df: pd.DataFrame, cols: Iterable[str]) -> Check:
    return _rule(stage, "required columns present", lambda: [c for c in cols if c not in df])


def _bad_dates(s: pd.Series, required: bool) -> pd.Series:
    v = s.fillna("").astype(str).str.strip().str[:10]
    fmt_bad = v.ne("") & ~v.str.match(ISO_DATE.pattern)
    parse_bad = v.ne("") & pd.to_datetime(v.where(v.ne("")), format="%Y-%m-%d", errors="coerce").isna()
    empty_bad = v.eq("") if required else pd.Series(False, index=s.index)
    return fmt_bad | parse_bad | empty_bad


# ---------------------------------------------------------------------------
# Stage contracts
# ---------------------------------------------------------------------------
def check_manifest(manifest: pd.DataFrame, raw_dir: str | Path | None = None) -> list[Check]:
    st, m = "collection", manifest.fillna("")
    out = [_missing_columns(st, m, MANIFEST_COLUMNS)]
    if not out[0].passed:
        return out
    dv = m["variable_pool"].isin(["DV", ""])
    out += [
        _rule(st, "doc_id unique", lambda: m.loc[m["doc_id"].duplicated(), "doc_id"]),
        _rule(st, "date is ISO YYYY-MM-DD (output texts must have one)",
              lambda: m.loc[_bad_dates(m["date"], required=False) | (dv & m["date"].eq("")), "doc_id"]),
        _rule(st, "source_url is http(s)",
              lambda: m.loc[m["source_url"].ne("") & ~m["source_url"].str.match(URL.pattern), "doc_id"]),
        _rule(st, "sha256 is 64 hex characters",
              lambda: m.loc[~m["sha256"].str.lower().str.match(SHA256.pattern), "doc_id"]),
        _rule(st, "no duplicate content (sha256 unique)",
              lambda: m.loc[m["sha256"].ne("") & m["sha256"].duplicated(keep=False), "doc_id"]),
        _rule(st, "doc_type in allowed set", lambda: m.loc[~m["doc_type"].isin(DOC_TYPES), "doc_id"]),
        _rule(st, "variable_pool in allowed set", lambda: m.loc[~m["variable_pool"].isin(POOLS), "doc_id"]),
    ]
    if raw_dir is not None:
        root = Path(raw_dir)
        out.append(_rule(st, "every listed file exists",
                         lambda: [f for f in m["file"] if f and not (root / f).exists()]))
    return out


def check_corpus(docs) -> list[Check]:
    """Front matter contract for converted Markdown documents."""
    st = "conversion"
    rows = pd.DataFrame([{**{k: d.get(k) for k in FRONT_MATTER_KEYS}, "doc_id": d.doc_id,
                          "body_chars": len(d.text or "")} for d in docs])
    if rows.empty:
        return [Check("corpus not empty", False, "no documents", st, 1)]
    r = rows.fillna("")
    return [
        _rule(st, "front matter has required keys",
              lambda: [f"{i}:{k}" for i, row in r.iterrows() for k in FRONT_MATTER_KEYS
                       if k != "date" and str(row[k]).strip() == ""]),
        _rule(st, "doc_id unique", lambda: r.loc[r["doc_id"].duplicated(), "doc_id"]),
        _rule(st, "date is ISO YYYY-MM-DD",
              lambda: r.loc[_bad_dates(r["date"].astype(str), required=False), "doc_id"]),
        _rule(st, "doc_type in allowed set", lambda: r.loc[~r["doc_type"].isin(DOC_TYPES), "doc_id"]),
        _rule(st, "variable_pool in allowed set", lambda: r.loc[~r["variable_pool"].isin(POOLS), "doc_id"]),
        _rule(st, "body has at least 200 characters", lambda: r.loc[r["body_chars"] < 200, "doc_id"]),
    ]


def check_clauses(c: pd.DataFrame) -> list[Check]:
    st = "clauses"
    req = ["clause_id", "doc_id", "clause_type", "n_tokens", "modal_primary", "hedge_count", "text"]
    out = [_missing_columns(st, c, req)]
    if not out[0].passed:
        return out
    return out + [
        _rule(st, "clause_id unique", lambda: c.loc[c["clause_id"].duplicated(), "clause_id"]),
        _rule(st, "modal strength in 0..3", lambda: c.loc[~c["modal_primary"].between(0, 3), "clause_id"]),
        _rule(st, "clause_type in {preamble, operative, noise}",
              lambda: c.loc[~c["clause_type"].isin(["preamble", "operative", "noise"]), "clause_id"]),
        _rule(st, "hedge_count is a non-negative integer",
              lambda: c.loc[(c["hedge_count"] < 0) | (c["hedge_count"] % 1 != 0), "clause_id"]),
        _rule(st, "n_tokens positive", lambda: c.loc[c["n_tokens"] <= 0, "clause_id"]),
        _rule(st, "text not empty", lambda: c.loc[c["text"].fillna("").str.strip().eq(""), "clause_id"]),
    ]


def check_transitions(t: pd.DataFrame) -> list[Check]:
    st = "transitions"
    if t.empty:
        return [Check("no draft transitions (nothing to check)", True, "", st, 0)]
    matched = t["status"].isin(["unchanged", "modified"])
    return [
        _rule(st, "status in allowed set", lambda: t.loc[~t["status"].isin(STATUSES), "status"].unique()),
        _rule(st, "matched pairs have similarity in [0, 1]",
              lambda: t.index[matched & ~t["similarity"].between(0, 1)]),
        _rule(st, "deleted clauses have no target",
              lambda: t.index[(t["status"] == "deleted") & t["to_clause"].notna()]),
        _rule(st, "added clauses have no source",
              lambda: t.index[(t["status"] == "added") & t["from_clause"].notna()]),
        _rule(st, "modal strength in 0..3",
              lambda: t.index[~t["modal_from"].fillna(0).between(0, 3) | ~t["modal_to"].fillna(0).between(0, 3)]),
    ]


def check_documents(d: pd.DataFrame, clauses: pd.DataFrame | None = None) -> list[Check]:
    st = "documents"
    dv = d[d["variable_pool"].fillna("DV") == "DV"]
    out = [
        _rule(st, "doc_id unique", lambda: d.loc[d["doc_id"].duplicated(), "doc_id"]),
        _rule(st, "every document has a mechanism", lambda: d.loc[d["mechanism_id"].isna(), "doc_id"]),
        _rule(st, "every mechanism maps to an organisation (organizations.yaml)",
              lambda: d.loc[d["organization"].isna(), "mechanism_id"].unique() if "organization" in d else []),
        _rule(st, "every output text has a date", lambda: dv.loc[dv["date"].isna(), "doc_id"]),
        _rule(st, "every document has a checksum",
              lambda: d.loc[d["sha256"].fillna("").str.len() != 64, "doc_id"]),
        _rule(st, "drafts carry a version order",
              lambda: d.loc[(d["doc_type"] == "draft") & d["version_order"].isna(), "doc_id"]),
        _rule(st, "no empty document", lambda: d.loc[d["n_clauses"] == 0, "doc_id"]),
    ]
    if clauses is not None:
        out.append(_rule(st, "every clause belongs to a document",
                         lambda: sorted(set(clauses["doc_id"]) - set(d["doc_id"]))))
    return out


# ---------------------------------------------------------------------------
# Reporting
# ---------------------------------------------------------------------------
def to_frame(checks: Iterable[Check]) -> pd.DataFrame:
    return pd.DataFrame([vars(c) for c in checks], columns=["stage", "name", "passed", "n_failed", "detail"])


def assert_ok(checks: Iterable[Check]) -> None:
    failed = [c for c in checks if not c.passed]
    if failed:
        raise ValidationError("; ".join(f"[{c.stage}] {c.name}: {c.detail}" for c in failed))
