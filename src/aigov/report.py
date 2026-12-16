"""One-command descriptive report: ``aigov report corpus/ -o report/``.

Produces::

    report/
    ├── report.md                    summary with embedded figures
    ├── tables/  corpus_overview, clauses, obligation_profile, modal_terms,
    │            key_terms, drafts_<mech>_summary/pairs, validation_sample_blind
    └── figures/ fig1_corpus_timeline, fig2_obligation_profile, fig3_hedging,
                 fig4_key_terms, fig5_<mech>_trajectory, fig6_<mech>_changes
"""

from __future__ import annotations

from datetime import date
from pathlib import Path

import pandas as pd

from . import __version__, viz
from .describe import (KeyTerms, corpus_overview, mechanisms_with_versions, modal_terms,
                       obligation_profile, outcome_pool)
from .drafts import analyze_drafts
from .hedging import HedgeAnalyzer
from .io import load_corpus
from .pipeline import segment_documents
from .validation import blind_sample_coded, draw_blind_sample


def _md_table(df: pd.DataFrame, cols: list[str], max_rows: int = 30) -> str:
    sub = df[[c for c in cols if c in df]].head(max_rows).copy()
    for c in sub.columns:
        if pd.api.types.is_float_dtype(sub[c]):
            sub[c] = sub[c].map(lambda v: "" if pd.isna(v) else f"{v:.2f}")
    header = "| " + " | ".join(sub.columns) + " |"
    sep = "|" + "---|" * len(sub.columns)
    rows = ["| " + " | ".join("" if pd.isna(v) else str(v) for v in r) + " |" for r in sub.itertuples(index=False)]
    return "\n".join([header, sep, *rows])


def version_table(clauses: pd.DataFrame, mechanism: str) -> pd.DataFrame:
    df = clauses[(clauses["mechanism_id"] == mechanism) & (clauses["clause_type"] == "operative")]
    rows = []
    for doc_id, g in df.groupby("doc_id"):
        rows.append({"doc_id": doc_id, "stage": g["stage"].iloc[0] if "stage" in g else None,
                     "version_order": pd.to_numeric(g["version_order"], errors="coerce").iloc[0]
                     if "version_order" in g else None,
                     "date": g["date"].iloc[0] if "date" in g else None,
                     "n_operative": len(g), "share_binding": (g["modal_primary"] == 3).mean(),
                     "mean_modal": g["modal_primary"].mean(), "hedges_total": int(g["hedge_count"].sum())})
    out = pd.DataFrame(rows)
    sort = "version_order" if out["version_order"].notna().all() else "date"
    return out.sort_values(sort).reset_index(drop=True)


def run_report(corpus_dir: str | Path, out_dir: str | Path, *, unit: str = "paragraph", segmenter: str = "v0.3",
               key_terms: str | None = None, hedges: str | None = None,
               sample_size: int = 50, seed: int = 42) -> dict:
    out = Path(out_dir)
    tables, figs = out / "tables", out / "figures"
    tables.mkdir(parents=True, exist_ok=True)
    figs.mkdir(parents=True, exist_ok=True)

    docs = load_corpus(corpus_dir)
    clauses_all = HedgeAnalyzer(config_path=hedges).annotate(segment_documents(docs, segmenter=segmenter, unit=unit))
    clauses = outcome_pool(clauses_all)
    dv_ids = set(clauses["doc_id"])
    dv_docs = [d for d in docs if d.doc_id in dv_ids]

    overview_all = corpus_overview(clauses_all)
    profile = obligation_profile(clauses)
    terms = modal_terms(clauses)
    kt = KeyTerms(key_terms)
    freq = kt.frequencies(dv_docs)
    sample = draw_blind_sample(clauses, n=sample_size, seed=seed)

    written = {}
    outputs = {"clauses": clauses_all, "corpus_overview": overview_all,
               "obligation_profile": profile, "modal_terms": terms, "key_terms": freq}
    if not blind_sample_coded(tables / "validation_sample_blind.csv"):
        outputs["validation_sample_blind"] = sample  # never overwrite a sample a person has started coding
    for name, df in outputs.items():
        p = tables / f"{name}.csv"
        df.to_csv(p, index=False, encoding="utf-8-sig")
        written[name] = p

    fig_paths = {
        "timeline": viz.corpus_timeline(overview_all, figs / "fig1_corpus_timeline.png"),
        "obligation": viz.obligation_profile_chart(profile, figs / "fig2_obligation_profile.png"),
        "hedging": viz.hedging_chart(profile, figs / "fig3_hedging.png"),
        "key_terms": viz.key_terms_heatmap(freq, kt.groups, figs / "fig4_key_terms.png"),
    }

    draft_sections = []
    for k, mech in enumerate(mechanisms_with_versions(clauses), start=5):
        try:
            res = analyze_drafts(clauses, mech)
        except ValueError:
            continue
        res.summary.to_csv(tables / f"drafts_{mech}_summary.csv", index=False, encoding="utf-8-sig")
        res.pairs.to_csv(tables / f"drafts_{mech}_pairs.csv", index=False, encoding="utf-8-sig")
        res.lineage.to_csv(tables / f"drafts_{mech}_lineage.csv", index=False, encoding="utf-8-sig")
        vt = version_table(clauses, mech)
        f1 = viz.draft_trajectory_chart(res.summary, vt, mech, figs / f"fig{k}a_{mech}_trajectory.png")
        f2 = viz.clause_changes_chart(res.summary, mech, figs / f"fig{k}b_{mech}_changes.png")
        draft_sections.append((mech, res, vt, f1, f2))

    # ------------------------------------------------------------ report.md
    n_op = int((clauses["clause_type"] == "operative").sum())
    lines = [
        "# AIGov TextLab: descriptive report",
        "",
        f"Generated {date.today().isoformat()} with aigov-textlab {__version__}. "
        "All indicators are automatic proxies; validate them with the blind sample `tables/validation_sample_blind.csv` before citing them.",
        "",
        "## 1. Corpus",
        "",
        f"- Documents: {len(docs)} in total, {len(dv_docs)} output texts (variable_pool = DV) analysed below",
        f"- Mechanisms: {clauses_all['mechanism_id'].nunique()}",
        f"- Clauses: {len(clauses)} in output texts, of which {n_op} operative",
        f"- Segmenter: {segmenter}" + (f" (unit: {unit})" if segmenter == "legacy" else ""),
        "",
        _md_table(overview_all, ["doc_id", "mechanism_id", "doc_type", "stage", "date",
                                 "n_clauses", "n_operative", "n_tokens"], 60),
        "",
    ]
    if fig_paths["timeline"]:
        lines += ["![Corpus timeline](figures/fig1_corpus_timeline.png)", ""]
    lines += [
        "## 2. Deontic strength and hedging",
        "",
        "Each operative clause is scored by its first deontic marker: 3 binding (shall, must, decides), "
        "2 commitment (should, will, commit to), 1 exhortation or permission (encourages, may, invites), "
        "0 none. Hedges are qualifiers such as *as appropriate* or *in accordance with national law*.",
        "",
        _md_table(profile, ["doc_id", "stage", "n_operative", "share_binding", "share_commitment",
                            "share_exhortation", "share_none", "share_hedged", "hedges_per_100_tokens"], 60),
        "",
    ]
    if fig_paths["obligation"]:
        lines += ["![Deontic strength](figures/fig2_obligation_profile.png)", ""]
    if fig_paths["hedging"]:
        lines += ["![Hedging density](figures/fig3_hedging.png)", ""]
    lines += ["Most frequent deontic markers (first marker of each operative clause):", "",
              _md_table(terms, ["term", "level", "n"]), ""]
    lines += ["## 3. Thematic vocabulary", "",
              "Frequency per 1,000 tokens of six descriptive term groups (`resources/key_terms.yaml`). "
              "These groups map the corpus; they are not the SMCI sovereignty dictionary.", ""]
    if fig_paths["key_terms"]:
        lines += ["![Key terms](figures/fig4_key_terms.png)", ""]
    if draft_sections:
        lines += ["## 4. Drafting trajectories", ""]
        for mech, res, vt, f1, f2 in draft_sections:
            lines += [f"### {mech}", "",
                      _md_table(vt, ["doc_id", "stage", "date", "n_operative", "share_binding",
                                     "mean_modal", "hedges_total"]), "",
                      _md_table(res.summary, ["from_doc", "to_doc", "modified", "deleted", "added",
                                              "softened", "hardened", "softening_index",
                                              "binding_deleted", "binding_added"]), ""]
            if f1:
                lines += [f"![{mech} trajectory]({f1.relative_to(out).as_posix()})", ""]
            if f2:
                lines += [f"![{mech} changes]({f2.relative_to(out).as_posix()})", ""]
            soft = res.pairs[res.pairs["direction"] == "softened"].head(5)
            if not soft.empty:
                lines += ["Examples of softened clauses (words removed / added):", ""]
                for _, r in soft.iterrows():
                    lines.append(f"- {r['from_clause']} → {r['to_clause']}: removed *{r.get('words_removed', '')}*; "
                                 f"added *{r.get('words_added', '')}*")
                lines.append("")
    lines += ["## Notes and limitations", "",
              "- Automatic proxies miss softening that does not change markers (e.g. a deleted deadline) and "
              "score scope exclusions (\"shall not apply to ...\") as binding. Manual OPD coding remains the measure.",
              "- Code `tables/validation_sample_blind.csv` (columns `code_clause_type`, `code_strength`, `uncertain`, `comment`; see `docs/codebook_strength.md`) to estimate accuracy.",
              ""]
    report_md = out / "report.md"
    report_md.write_text("\n".join(lines), encoding="utf-8")
    return {"report": report_md, "tables": written, "figures": {k: v for k, v in fig_paths.items() if v},
            "drafts": [d[0] for d in draft_sections], "n_docs": len(docs), "n_dv_docs": len(dv_docs)}
