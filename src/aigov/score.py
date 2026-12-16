"""Score new documents with the validated measurement: ``aigov score FILES -o scores/``.

Input: Markdown (with or without front matter), PDF, HTML, DOCX or TXT files, or
folders of them. Each file is converted, segmented into clauses and annotated with
the same code and lexicon used for the corpus, so a new document's numbers are
directly comparable with the reference corpus.

Output (in the output folder):

- ``scores_documents.csv``: one row per document, the obligation index;
- ``scores_clauses.csv``: one row per clause, with the marker that produced its score;
- ``score_report.md``: a readable summary, including where each document falls in the
  reference corpus and the accuracy of the measure on the latest validation sample.
"""

from __future__ import annotations

from pathlib import Path

import pandas as pd

from .hedging import HedgeAnalyzer
from .io import Document, load_corpus, parse_markdown
from .pipeline import segment_documents

SUFFIXES = {".md", ".pdf", ".html", ".htm", ".docx", ".txt"}
DEFERENCE = ("hedge_domestic_deference", "hedge_discretionary", "hedge_conditional")


def load_inputs(paths: list[str | Path]) -> list[Document]:
    """Read files or folders into Documents; non-Markdown files are converted first."""
    from .convert import clean_markdown, raw_to_markdown

    files: list[Path] = []
    for p in map(Path, paths):
        if p.is_dir():
            files += sorted(f for f in p.rglob("*") if f.suffix.lower() in SUFFIXES and not f.name.startswith(("_", ".")))
        elif p.suffix.lower() in SUFFIXES:
            files.append(p)
        else:
            raise ValueError(f"not a supported file or folder: {p}")
    docs = []
    for f in files:
        raw = f.read_text(encoding="utf-8", errors="ignore") if f.suffix.lower() == ".md" else raw_to_markdown(f)
        meta, body = parse_markdown(raw)
        if f.suffix.lower() != ".md":
            body = clean_markdown(body)
        meta.setdefault("doc_id", f.stem)
        meta.setdefault("variable_pool", "DV")
        docs.append(Document(doc_id=str(meta["doc_id"]), text=body, meta=meta, path=f))
    return docs


def opd_obligation(strength: int, deferential: bool) -> int:
    """Clause-level OPD obligation (1-3) derived from strength (decision D18)."""
    if strength <= 1:
        return 1
    if strength == 2 or deferential:
        return 2
    return 3


def annotate(docs: list[Document], segmenter: str = "v0.3", inherit: bool | str = True) -> pd.DataFrame:
    """Segment and score with segmenter v0.3 and dictionary v0.2; list items take the level of
    the lead-in recorded by the segmenter. ``inherit="chapeau"`` reproduces the pipeline evaluated
    under the pre-registered rule on test set C (see docs/validation.md)."""
    c = HedgeAnalyzer().annotate(segment_documents(docs, segmenter=segmenter), inherit=inherit)
    deferential = c[[col for col in DEFERENCE if col in c]].sum(axis=1) > 0
    c["opd_obligation_auto"] = [opd_obligation(int(s), bool(d)) for s, d in zip(c["modal_primary"], deferential)]
    return c


def document_index(clauses: pd.DataFrame) -> pd.DataFrame:
    op = clauses[clauses["clause_type"] == "operative"]
    rows = []
    for doc_id, g in op.groupby("doc_id", sort=False):
        s = g["modal_primary"].astype(int)
        rows.append({
            "doc_id": doc_id,
            "n_clauses": int((clauses["doc_id"] == doc_id).sum()),
            "n_operative": len(g),
            "share_binding": (s == 3).mean(), "share_commitment": (s == 2).mean(),
            "share_exhortation": (s == 1).mean(), "share_none": (s == 0).mean(),
            "mean_strength": s.mean(),
            "share_hedged": (g["hedge_count"] > 0).mean(),
            "hedges_per_100_tokens": 100 * g["hedge_count"].sum() / max(int(g["n_tokens"].sum()), 1),
            "opd_obligation_auto": g["opd_obligation_auto"].mean(),
            "share_from_chapeau": (g["modal_source"] == "chapeau").mean() if "modal_source" in g else float("nan"),
        })
    return pd.DataFrame(rows)


def with_reference(index: pd.DataFrame, reference: pd.DataFrame | None) -> pd.DataFrame:
    """Percentile of each document's mean strength and OPD obligation within the reference corpus."""
    out = index.copy()
    if reference is None or reference.empty:
        return out
    for col in ("mean_strength", "opd_obligation_auto", "share_binding"):
        ref = reference[col].dropna().sort_values().to_numpy()
        out[f"{col}_pctile"] = [round(100 * (ref <= v).mean()) for v in out[col]]
    return out


def latest_validation(root: Path) -> str:
    """One line on the measure's accuracy, from the newest adjudicated validation file."""
    files = sorted((root / "report" / "tables" / "coded").glob("validation_v*_adjudicated.csv"))
    if not files:
        return "no validation sample yet"
    from .validation import rematch, score_blind
    from .io import load_corpus as _lc
    lab = pd.read_csv(files[-1], encoding="utf-8-sig", dtype=str, keep_default_na=False)
    c = annotate(_lc(root / "corpus"))
    m = rematch(lab, c)
    v = score_blind(m[m["match"] != "none"], c)
    if v is None:
        return "validation sample not coded"
    return (f"{files[-1].name}: exact agreement {v.accuracy:.0%}, within one level {v.within_one:.0%}, "
            f"weighted kappa {v.kappa_w:.2f} (n = {v.n_coded}; the sample was also used to revise the "
            "rules, so this is an optimistic in-sample estimate until an independent test set is coded)")


def run_score(inputs: list[str | Path], out_dir: str | Path, reference_dir: str | Path | None = "corpus",
              root: str | Path = ".", segmenter: str = "v0.3", inherit: bool | str = True) -> dict:
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    docs = load_inputs(inputs)
    if not docs:
        raise ValueError("no documents found in the inputs")
    clauses = annotate(docs, segmenter=segmenter, inherit=inherit)
    ref_index = None
    if reference_dir and Path(reference_dir).exists():
        ref_docs = [d for d in load_corpus(reference_dir) if d.get("variable_pool", "DV") == "DV"
                    and d.get("doc_type") != "draft"]
        ref_index = document_index(annotate(ref_docs, segmenter=segmenter, inherit=inherit))
    index = with_reference(document_index(clauses), ref_index)
    index.to_csv(out / "scores_documents.csv", index=False, encoding="utf-8-sig")
    cols = ["clause_id", "doc_id", "para", "item", "cap_id", "clause_type", "modal_primary", "modal_terms", "modal_source",
            "opd_obligation_auto", "hedge_count", "hedge_terms", "text"]
    clauses[[c for c in cols if c in clauses]].to_csv(out / "scores_clauses.csv", index=False, encoding="utf-8-sig")
    from .review import flag_for_review
    flags = flag_for_review(clauses, strength_col="modal_primary")
    flags[["clause_id", "doc_id", "review_reason"]].to_csv(out / "review_flags.csv", index=False, encoding="utf-8-sig")

    lines = ["# AIGov TextLab: scores for new documents", "",
             f"Measure validity: {latest_validation(Path(root))}.", "",
             "Strength scale: 0 no action required, 1 exhortation or permission, 2 commitment, 3 binding. "
             "`opd_obligation_auto` is the OPD obligation dimension (1 to 3) derived from strength (decision D18). "
             "Percentiles compare with the adopted (non-draft) output texts of the reference corpus"
             + (f" ({len(ref_index)} documents)." if ref_index is not None else "."), "",
             "| document | operative clauses | binding | commitment | exhortation | none | mean strength | OPD obligation | percentile (strength) |",
             "|---|---|---|---|---|---|---|---|---|"]
    for r in index.itertuples():
        pct = getattr(r, "mean_strength_pctile", "")
        lines.append(f"| {r.doc_id} | {r.n_operative} | {r.share_binding:.0%} | {r.share_commitment:.0%} | "
                     f"{r.share_exhortation:.0%} | {r.share_none:.0%} | {r.mean_strength:.2f} | "
                     f"{r.opd_obligation_auto:.2f} | {pct} |")
    lines += ["", "Every clause, with the words that produced its score, is in `scores_clauses.csv`.", "",
              f"{len(flags)} binding clauses rest on 'must' alone or on 'Decides', which the dictionary over-scores; "
              "they are listed in `review_flags.csv` for review by hand (`aigov review flag`, then `aigov review apply`).", ""]
    (out / "score_report.md").write_text("\n".join(lines), encoding="utf-8")
    return {"documents": index, "clauses": clauses, "out": out}
