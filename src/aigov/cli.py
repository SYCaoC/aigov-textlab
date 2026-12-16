"""Command-line interface: ``aigov <command> ...``  (run ``aigov -h``)."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

import numpy as np
import pandas as pd

from . import __version__
from .drafts import analyze_drafts, lineage_matrix
from .hedging import HedgeAnalyzer, hedge_summary
from .io import load_corpus, resource_path
from .opd import (auto_validity, consensus, disagreements, latest_version, legalization_index,
                  load_coded_sheets, make_coding_sheet, read_sheet, reliability, save_sheet)
from .segment import segment_corpus
from .smci import SovereigntyDictionary, run_smci


def _read_clauses(path: str | Path) -> pd.DataFrame:
    return pd.read_csv(path, encoding="utf-8-sig", dtype={"article": str, "para": str})


def _out(path: str | Path) -> Path:
    p = Path(path)
    p.mkdir(parents=True, exist_ok=True)
    return p


def _write(df: pd.DataFrame, path: Path, label: str) -> None:
    df.to_csv(path, index=False, encoding="utf-8-sig")
    print(f"  wrote {label:<28} {path}  ({len(df)} rows)")


# --------------------------------------------------------------------------
# Commands
# --------------------------------------------------------------------------
def cmd_convert(a):
    from .convert import convert_corpus
    report = convert_corpus(a.input, a.output, a.metadata)
    _write(report, Path(a.output) / "conversion_report.csv", "conversion report")
    n_err = (report["status"] == "error").sum() if not report.empty else 0
    n_flag = (report["flag"] != "").sum() if not report.empty else 0
    print(f"converted {len(report) - n_err}/{len(report)} files; {n_flag} flagged for review")


def cmd_segment(a):
    from .pipeline import segment_documents
    clauses = segment_documents(load_corpus(a.input), segmenter=a.segmenter, unit=a.unit, min_tokens=a.min_tokens)
    if not a.no_hedges:
        clauses = HedgeAnalyzer(config_path=a.hedges).annotate(clauses)
    _write(clauses, Path(a.output), "clauses")


def cmd_hedge(a):
    clauses = HedgeAnalyzer(config_path=a.hedges).annotate(_read_clauses(a.clauses))
    out = _out(a.output)
    _write(clauses, out / "clauses_annotated.csv", "annotated clauses")
    _write(hedge_summary(clauses), out / "hedge_summary.csv", "hedge summary")


def cmd_opd_sheet(a):
    clauses = _read_clauses(a.clauses)
    path = save_sheet(make_coding_sheet(clauses, a.include_preamble), a.output)
    print(f"coding sheet: {path}\nMake one copy per coder and fill obligation / precision / delegation (1-3).")


def cmd_opd_score(a):
    long = load_coded_sheets(a.sheets)
    out = _out(a.output)
    _write(reliability(long, a.level), out / "reliability.csv", "reliability (alpha)")
    _write(disagreements(long), out / "disagreements.csv", "disagreements")
    adj = read_sheet(a.adjudicated) if a.adjudicated else None
    final = consensus(long, adj)
    _write(final, out / "opd_consensus.csv", "consensus scores")
    by_doc = legalization_index(final)
    _write(by_doc, out / "legalization_by_doc.csv", "legalization by doc")
    _write(latest_version(by_doc), out / "legalization_by_mechanism.csv", "legalization by mechanism")
    _write(auto_validity(final), out / "auto_proxy_validity.csv", "auto-proxy validity")


def cmd_drafts(a):
    clauses = _read_clauses(a.clauses)
    opd = pd.read_csv(a.opd, encoding="utf-8-sig") if a.opd else None
    mechs = [a.mechanism] if a.mechanism else [
        m for m, g in clauses.groupby("mechanism_id") if g["doc_id"].nunique() > 1]
    out = _out(a.output)
    for m in mechs:
        res = analyze_drafts(clauses, m, match_threshold=a.threshold, opd=opd,
                             operative_only=not a.include_preamble)
        _write(res.pairs, out / f"{m}_pairs.csv", f"{m} clause pairs")
        _write(res.summary, out / f"{m}_summary.csv", f"{m} transitions")
        _write(res.lineage, out / f"{m}_lineage.csv", f"{m} lineage")
        _write(lineage_matrix(res.lineage), out / f"{m}_lineage_modal.csv", f"{m} modal trajectory")


def cmd_smci(a):
    res = run_smci(
        load_corpus(a.corpus),
        pd.read_csv(a.participants), pd.read_csv(a.mechanisms),
        dictionary=SovereigntyDictionary(config_path=a.dictionary),
        ai_filter=not a.no_ai_filter, window=a.window,
        window_months=None if a.window_months <= 0 else a.window_months, anchor=a.anchor,
        min_hits=a.min_hits, coverage_threshold=a.coverage,
        roles=a.roles.split(",") if a.roles else None,
    )
    out = _out(a.output)
    for name, df in res.items():
        _write(df, out / f"smci_{name}.csv", name)


def cmd_scrape(a):
    from .scrape import PoliteSession, extract_links, load_sources, run_sources
    import os
    sources = load_sources(a.sources)
    if a.action == "list":
        rows = [{"source": sid, "kind": src["kind"], "docs": len(src.get("documents", [])) or "page",
                 "title": src.get("title", "")} for sid, src in sources.items()]
        print(pd.DataFrame(rows).to_string(index=False))
        return
    session = PoliteSession(delay=a.delay, contact=a.contact or os.environ.get("AIGOV_CONTACT"),
                            respect_robots=True)
    if a.action == "links":
        if not a.url:
            raise SystemExit("aigov scrape links needs --url")
        html, final = session.get_text(a.url)
        links = extract_links(html, final, a.pattern, a.text)
        df = pd.DataFrame([vars(l) for l in links])
        print(df.to_string(index=False) if not df.empty else "no matching links")
        if a.download:
            out = _out(a.output)
            for l in links:
                rec = session.download(l.url, out / "links")
                print(f"  {rec.status:<18} {l.url}")
        return
    res = run_sources(a.output, a.source or None, sources=sources, session=session,
                      dry_run=a.action == "plan", overwrite=a.overwrite)
    log = res["log"]
    if a.action == "plan":
        print(log.to_string(index=False) if not log.empty else "nothing to plan")
    else:
        counts = log["status"].value_counts().to_dict() if not log.empty else {}
        print(f"documents in manifest: {len(res['manifest'])}   this run: {counts}")
        failed = log[log["status"].isin(["error", "robots_disallowed"])] if not log.empty else log
        if not failed.empty:
            print("\nproblems (see scrape_log.csv):")
            print(failed[["source_id", "url", "status", "error"]].to_string(index=False, max_colwidth=70))
        print(f"\nmanual downloads still needed: {len(res['manual'])}  (manual_downloads.csv)")
        print(f"next: aigov convert {a.output} corpus/ --metadata {Path(a.output) / 'manifest.csv'}")


def cmd_report(a):
    from .report import run_report
    res = run_report(a.corpus, a.output, unit=a.unit, segmenter=a.segmenter, key_terms=a.key_terms, hedges=a.hedges)
    print(f"documents: {res['n_docs']} ({res['n_dv_docs']} output texts)")
    print(f"figures:   {len(res['figures']) + 2 * len(res['drafts'])}  drafts analysed: {', '.join(res['drafts']) or 'none'}")
    print(f"report:    {res['report']}")


def cmd_score(a):
    from .score import run_score
    res = run_score(a.inputs, a.output, reference_dir=None if a.no_reference else a.reference, segmenter=a.segmenter,
                    inherit="chapeau" if a.inherit_chapeau else True)
    print(res["documents"][["doc_id", "n_operative", "mean_strength", "opd_obligation_auto"]].round(2).to_string(index=False))
    print(f"written: {res['out']}/scores_documents.csv, scores_clauses.csv, score_report.md")


def cmd_review_flag(a):
    from .review import REASONS, flag_for_review, review_sheet
    flagged = flag_for_review(_read_clauses(a.clauses), documents=a.documents)
    path = review_sheet(flagged, a.output, seed=a.seed)
    for reason, n in flagged["review_reason"].value_counts().items():
        print(f"  {n:>4}  {reason}: {REASONS[reason]}")
    print(f"  wrote blind review sheet {path}  ({len(flagged)} clauses, shuffled, no scores)")


def cmd_review_apply(a):
    from .review import apply_review
    codes = pd.read_excel(a.codes) if str(a.codes).endswith(".xlsx") else pd.read_csv(a.codes)
    out = apply_review(_read_clauses(a.clauses), codes)
    print(f"  {int(out['reviewed'].sum())} clauses take the hand code")
    _write(out, Path(a.output), "reviewed clause table")


def cmd_warehouse(a):
    from .warehouse import build_store
    db, checks, tables = build_store(a.corpus, a.output, a.manifest, unit=a.unit)
    for name, df in tables.items():
        if not name.startswith("_"):
            print(f"  {name:<12} {len(df):>6} rows")
    _print_checks(checks)
    print(f"database: {db}")


def _print_checks(checks) -> int:
    failed = [c for c in checks if not c.passed]
    print(f"checks: {len(checks) - len(failed)}/{len(checks)} passed")
    for c in failed:
        print(f"  FAIL [{c.stage}] {c.name}: {c.detail}")
    return len(failed)


def cmd_check(a):
    """Validate one stage's output without building anything."""
    from . import checks as ck
    if a.stage == "manifest":
        res = ck.check_manifest(pd.read_csv(a.path, dtype=str, keep_default_na=False), Path(a.path).parent)
    elif a.stage == "corpus":
        res = ck.check_corpus(load_corpus(a.path))
    else:
        res = ck.check_clauses(_read_clauses(a.path))
    if _print_checks(res) and a.strict:
        sys.exit(1)


def cmd_paper(a):
    from .book import fill_template
    missing = fill_template(a.template, a.out)
    print(f"wrote {a.out}")
    if missing:
        print(f"{len(missing)} placeholder(s) without a recorded result: {', '.join(sorted(set(missing)))}")
        print("build the book first (jupyter-book build book/) so every chapter records its numbers")


def cmd_demo(a):
    demo = resource_path("demo")
    out = _out(a.output)
    print(f"aigov-textlab {__version__} demo  (synthetic data, illustration only)\n")

    print("[1] Segment output documents into clauses + modality/hedging")
    clauses = HedgeAnalyzer().annotate(segment_corpus(load_corpus(demo / "dv")))
    _write(clauses, out / "clauses.csv", "clauses")
    _write(hedge_summary(clauses), out / "hedge_summary.csv", "hedge summary")

    print("\n[2] OPD coding sheet + two SIMULATED coders")
    sheet = make_coding_sheet(clauses)
    save_sheet(sheet, out / "opd_coding_sheet.csv")
    rng = np.random.default_rng(42)
    coder_a = sheet.copy()
    coder_a["obligation"] = (coder_a["auto_modal_primary"].clip(lower=1)
                             - (coder_a["auto_hedge_count"] > 0)).clip(1, 3)
    coder_a["precision"] = np.where(coder_a["text"].str.contains(r"\d"), 3,
                                    np.where(coder_a["text"].str.len() > 140, 2, 1))
    coder_a["delegation"] = np.where(coder_a["text"].str.contains(
        r"authorit|Conference of the Parties|report|Secretary-General|oversee", case=False), 3, 1)
    coder_a["coder"] = "coder_A"
    coder_b = coder_a.copy()
    coder_b["coder"] = "coder_B"
    for d in ("obligation", "precision", "delegation"):
        flip = rng.random(len(coder_b)) < 0.15
        coder_b.loc[flip, d] = (coder_b.loc[flip, d] + rng.choice([-1, 1], flip.sum())).clip(1, 3)
    pa, pb = out / "coded_A.csv", out / "coded_B.csv"
    save_sheet(coder_a, pa)
    save_sheet(coder_b, pb)
    long = load_coded_sheets([pa, pb])
    rel = reliability(long)
    _write(rel, out / "reliability.csv", "reliability (alpha)")
    final = consensus(long)
    final.loc[final["needs_adjudication"], ["obligation", "precision", "delegation"]] = (
        long[long["coder"] == "coder_A"].set_index("clause_id")
        .loc[final.loc[final["needs_adjudication"], "clause_id"], ["obligation", "precision", "delegation"]].to_numpy())
    final["needs_adjudication"] = False  # demo: coder A acts as adjudicator
    by_doc = legalization_index(final)
    _write(by_doc, out / "legalization_by_doc.csv", "legalization by doc")

    print("\n[3] Draft softening: DEMO_CONVENTION zero draft -> final")
    res = analyze_drafts(clauses, "DEMO_CONVENTION", opd=final)
    _write(res.pairs, out / "drafts_pairs.csv", "clause pairs")
    _write(res.summary, out / "drafts_summary.csv", "transition summary")
    _write(res.lineage, out / "drafts_lineage.csv", "lineage")

    print("\n[4] SMCI from pre-negotiation position texts")
    smci = run_smci(load_corpus(demo / "smci"), pd.read_csv(demo / "participants.csv"),
                    pd.read_csv(demo / "mechanisms.csv"))
    for name, df in smci.items():
        _write(df, out / f"smci_{name}.csv", name)

    pd.set_option("display.width", 160)
    pd.set_option("display.max_columns", 20)
    print("\n=== Reliability ===")
    print(rel.to_string(index=False))
    print("\n=== Legalization index by document ===")
    print(by_doc[["doc_id", "obligation", "precision", "delegation", "legalization_index"]].to_string(index=False))
    print("\n=== Draft transitions ===")
    print(res.summary[["from_doc", "to_doc", "modified", "deleted", "added", "softened",
                       "hardened", "softening_index", "share_binding_from", "share_binding_to"]].to_string(index=False))
    print("\n=== Clause changes ===")
    print(res.pairs[["status", "from_article", "to_article", "modal_from", "modal_to",
                     "delta_hedges", "direction"]].to_string(index=False))
    print("\n=== SMCI ===")
    print(smci["mechanism_scores"][["mechanism_id", "n_participants", "n_valid", "coverage", "smci",
                                    "dominance_hhi", "smci_optimistic", "smci_pessimistic"]].to_string(index=False))
    print("\n=== Document eligibility ===")
    print(smci["assignments"][["doc_id", "mechanism_id", "date", "reason"]].to_string(index=False))
    print(f"\nAll outputs in: {out.resolve()}")


# --------------------------------------------------------------------------
def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="aigov", description="Text-as-data toolkit for AI governance research")
    p.add_argument("--version", action="version", version=f"aigov-textlab {__version__}")
    sub = p.add_subparsers(dest="command", required=True)

    s = sub.add_parser("convert", help="PDF/HTML/DOCX -> cleaned Markdown with front matter")
    s.add_argument("input"); s.add_argument("output")
    s.add_argument("--metadata", help="metadata.csv with a 'file' column")
    s.set_defaults(func=cmd_convert)

    s = sub.add_parser("segment", help="Markdown corpus -> clause table (with modality/hedges)")
    s.add_argument("input"); s.add_argument("-o", "--output", default="clauses.csv")
    s.add_argument("--min-tokens", type=int, default=3)
    s.add_argument("--unit", choices=["paragraph", "sentence"], default="paragraph",
                   help="clause unit: paragraph (treaties, resolutions) or sentence (declarations)")
    s.add_argument("--hedges", help="custom hedges.yaml")
    s.add_argument("--no-hedges", action="store_true", help="skip modality/hedge annotation")
    s.add_argument("--segmenter", choices=["v0.3", "legacy"], default="v0.3",
                   help="v0.3: the validated segmenter (default); legacy: the November 2026 segmenter")
    s.set_defaults(func=cmd_segment)

    s = sub.add_parser("hedge", help="annotate an existing clause table + document summary")
    s.add_argument("clauses"); s.add_argument("-o", "--output", default="hedging_out")
    s.add_argument("--hedges", help="custom hedges.yaml")
    s.set_defaults(func=cmd_hedge)

    s = sub.add_parser("opd-sheet", help="export an OPD coding sheet (.csv or .xlsx)")
    s.add_argument("clauses"); s.add_argument("-o", "--output", default="opd_coding_sheet.csv")
    s.add_argument("--include-preamble", action="store_true")
    s.set_defaults(func=cmd_opd_sheet)

    s = sub.add_parser("opd-score", help="reliability, consensus and legalization index from coded sheets")
    s.add_argument("sheets", nargs="+"); s.add_argument("-o", "--output", default="opd_out")
    s.add_argument("--level", choices=["nominal", "ordinal", "interval"], default="ordinal")
    s.add_argument("--adjudicated", help="sheet with adjudicated values for disagreements")
    s.set_defaults(func=cmd_opd_score)

    s = sub.add_parser("drafts", help="softening analysis across draft versions")
    s.add_argument("clauses"); s.add_argument("-o", "--output", default="drafts_out")
    s.add_argument("--mechanism", help="mechanism_id (default: all with >= 2 versions)")
    s.add_argument("--opd", help="opd_consensus.csv to add manual-score deltas")
    s.add_argument("--threshold", type=float, default=0.45, help="minimum similarity to match clauses")
    s.add_argument("--include-preamble", action="store_true")
    s.set_defaults(func=cmd_drafts)

    s = sub.add_parser("smci", help="Sovereignty Model Congruence Index")
    s.add_argument("corpus", help="directory of position-text Markdown files")
    s.add_argument("--participants", required=True, help="CSV: mechanism_id, actor[, role]")
    s.add_argument("--mechanisms", required=True, help="CSV: mechanism_id, t0_date[, negotiation_start_date]")
    s.add_argument("-o", "--output", default="smci_out")
    s.add_argument("--dictionary", help="custom sovereignty_dictionary.yaml")
    s.add_argument("--min-hits", type=int, default=10)
    s.add_argument("--window", type=int, default=1, help="sentences around AI mentions")
    s.add_argument("--window-months", type=int, default=36, help="look-back window; 0 = unlimited")
    s.add_argument("--anchor", choices=["t0", "negotiation_start"], default="t0",
                   help="window ends at the founding date (main) or negotiation start (robustness)")
    s.add_argument("--coverage", type=float, default=0.5, help="coverage threshold flag")
    s.add_argument("--roles", help="comma-separated roles to include, e.g. member,signatory")
    s.add_argument("--no-ai-filter", action="store_true", help="count the full text")
    s.set_defaults(func=cmd_smci)

    s = sub.add_parser("scrape", help="collect documents from the source registry")
    s.add_argument("action", choices=["list", "plan", "run", "links"],
                   help="list sources | plan (dry run) | run | links (inspect one page)")
    s.add_argument("source", nargs="*", help="source ids (default: all)")
    s.add_argument("-o", "--output", default="raw")
    s.add_argument("--sources", help="custom sources.yaml")
    s.add_argument("--delay", type=float, default=2.0, help="seconds between requests to one host")
    s.add_argument("--contact", help="e-mail placed in the User-Agent (or set AIGOV_CONTACT)")
    s.add_argument("--overwrite", action="store_true", help="re-download existing files")
    s.add_argument("--url", help="[links] page to inspect")
    s.add_argument("--pattern", help="[links] regex on link URL, e.g. '\\.pdf$'")
    s.add_argument("--text", help="[links] regex on link text")
    s.add_argument("--download", action="store_true", help="[links] also download matches")
    s.set_defaults(func=cmd_scrape)

    s = sub.add_parser("report", help="descriptive tables, figures and report.md for a corpus")
    s.add_argument("corpus", help="directory of Markdown documents")
    s.add_argument("-o", "--output", default="report")
    s.add_argument("--unit", choices=["paragraph", "sentence"], default="paragraph")
    s.add_argument("--key-terms", help="custom key_terms.yaml")
    s.add_argument("--hedges", help="custom hedges.yaml")
    s.add_argument("--segmenter", choices=["v0.3", "legacy"], default="v0.3",
                   help="v0.3: the validated segmenter (default); legacy: the November 2026 segmenter")
    s.set_defaults(func=cmd_report)

    s = sub.add_parser("score", help="score new documents (PDF, HTML, DOCX, TXT, Markdown or folders)")
    s.add_argument("inputs", nargs="+", help="files or folders, e.g. raw/_inbox")
    s.add_argument("-o", "--output", default="scores")
    s.add_argument("--reference", default="corpus", help="corpus to compare with (percentiles)")
    s.add_argument("--no-reference", action="store_true")
    s.add_argument("--segmenter", choices=["v0.3", "legacy"], default="v0.3",
                   help="v0.3: the validated segmenter (default); legacy: the November 2026 segmenter")
    s.add_argument("--inherit-chapeau", action="store_true",
                   help="dictionary v0.2's original lead-in rule (paragraph numbers and punctuation): "
                        "reproduces the pre-registered evaluation on test set C")
    s.set_defaults(func=cmd_score)

    s = sub.add_parser("review", help="review by hand the clause types the dictionary over-scores")
    rsub = s.add_subparsers(dest="review_command", required=True)
    r = rsub.add_parser("flag", help="blind sheet of binding clauses resting on 'must' alone or on 'Decides'")
    r.add_argument("clauses", help="a clause table, e.g. scores/scores_clauses.csv")
    r.add_argument("-o", "--output", default="review_blind.xlsx", help=".xlsx (needs openpyxl) or .csv")
    r.add_argument("--documents", nargs="*", default=[], help="doc_ids whose every operative clause is reviewed")
    r.add_argument("--seed", type=int, default=20261210)
    r.set_defaults(func=cmd_review_flag)
    r = rsub.add_parser("apply", help="replace scores with the hand codes of a review sheet")
    r.add_argument("clauses"); r.add_argument("codes", help="coded sheet (.xlsx or .csv) with clause_id, code_strength")
    r.add_argument("-o", "--output", default="scores_clauses_reviewed.csv")
    r.set_defaults(func=cmd_review_apply)

    s = sub.add_parser("warehouse", help="build the DuckDB/Parquet store with data-quality checks")
    s.add_argument("corpus", help="directory of Markdown documents")
    s.add_argument("-o", "--output", default="data")
    s.add_argument("--manifest", default="raw/manifest.csv", help="manifest with source URLs and checksums")
    s.add_argument("--unit", choices=["paragraph", "sentence"], default="paragraph")
    s.set_defaults(func=cmd_warehouse)

    s = sub.add_parser("check", help="validate one stage: manifest, corpus or clauses")
    s.add_argument("stage", choices=["manifest", "corpus", "clauses"])
    s.add_argument("path", help="manifest.csv, corpus directory, or clauses.csv")
    s.add_argument("--strict", action="store_true", help="exit with code 1 if any check fails")
    s.set_defaults(func=cmd_check)

    s = sub.add_parser("paper", help="fill {{placeholders}} in the report template with book results")
    s.add_argument("template", nargs="?", default="paper/report_template.md")
    s.add_argument("-o", "--out", default="paper/report_draft.md")
    s.set_defaults(func=cmd_paper)

    s = sub.add_parser("demo", help="run the full pipeline on bundled synthetic data")
    s.add_argument("-o", "--output", default="demo_output")
    s.set_defaults(func=cmd_demo)
    return p


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    args.func(args)
    return 0


if __name__ == "__main__":
    sys.exit(main())
