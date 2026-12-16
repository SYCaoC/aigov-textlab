# AIGov TextLab

[![DOI](https://zenodo.org/badge/DOI/10.5281/zenodo.25309190.svg)](https://doi.org/10.5281/zenodo.25309190)

**A Python toolkit for analysing legal obligation and policy language in global AI governance documents.**

> **Release 1.0.0.** This repository is the public release of the version used in the research report *Why most global AI governance texts do not bind* (Cao 2026). It is published as research code: the scoring rules, the validation record and the text-free hand codes are fixed at this version. See `CHANGELOG.md`.

`aigov-textlab` collects governance documents from official sources, converts them to
structured Markdown, and turns them (treaties, resolutions, declarations, national
position papers) into descriptive indicators and the variables of a comparative study of
AI governance mechanisms:

| Stage | What it does | Module |
|---|---|---|
| **Collect** | Polite scraping from a source registry (robots.txt, rate limits, retries, checksums, manifest) | `aigov.scrape` |
| **Convert** | PDF / HTML / DOCX to Markdown with YAML metadata | `aigov.convert` |
| **Describe** | Clause segmentation, deontic strength, hedging, thematic vocabulary, figures and a report | `aigov.describe`, `aigov.viz`, `aigov.report` |

Measures: (treaties, resolutions, declarations, national
position papers) into the variables of a comparative study of AI governance mechanisms:

| Measure | What it captures | Module |
|---|---|---|
| **SMCI**: Sovereignty Model Congruence Index | How similar participants' pre-negotiation positions are across the individual / corporate / state sovereignty models (Bradford 2023) | `aigov.smci` |
| **Rule legalization index** | Obligation, precision and delegation of each operative clause (Abbott & Snidal 2000), with Krippendorff's alpha | `aigov.opd` |
| **Deontic modality and hedging** | Automatic proxies for obligation strength and strategic ambiguity (Koremenos, Lipson & Snidal 2001) | `aigov.hedging` |
| **Draft softening** | Clause-by-clause alignment of successive drafts: what was weakened, deleted or added | `aigov.drafts` |

It was built for a master's thesis on *Norm Competition and Institutionalization Divergence
in Global AI Governance* (Sciences Po / Beijing Foreign Studies University), which asks why
broadly participatory AI governance mechanisms stay declaratory while narrower or legally
anchored ones produce binding obligations.

---

## Install

```bash
git clone <your-repo-url> aigov-textlab
cd aigov-textlab
pip install -e ".[dev]"            # core + tests
pip install -e ".[convert,excel]"  # PDF/HTML conversion, .xlsx coding sheets
```

Python 3.9+. Core dependencies: pandas, numpy, scipy, PyYAML, requests, matplotlib.

**Google Colab / Jupyter:** upload the folder (or clone the repo), then
`!pip install -e /content/aigov-textlab` and use the Python API shown below.

## Quick start: from official sources to a descriptive report

On macOS, double-click `run_pipeline.command` to run every step below in order
(it creates `.venv` on first use and skips files already downloaded).

```bash
aigov scrape list                                         # what can be collected
aigov scrape plan                                         # dry run: what would be downloaded
aigov scrape run -o raw/ --contact you@university.edu     # collect (resumable)
aigov convert raw/ corpus/ --metadata raw/manifest.csv    # to Markdown + metadata
aigov report corpus/ -o report/                           # tables, figures, report.md
```

`raw/manual_downloads.csv` lists documents that must be saved by hand (the UN Digital
Library disallows automated access); save each under the given name and rerun
`aigov scrape run` to register it. Full protocol: [`docs/data_collection.md`](docs/data_collection.md).

Synthetic demo of the analysis pipeline (no network needed):

```bash
aigov demo -o demo_output
aigov report src/aigov/resources/demo/dv -o demo_report
```

Runs the whole pipeline on bundled **synthetic** documents (a fictional convention in two
drafts, a UN-style resolution, five fictional states' position papers) and prints
reliability, legalization, softening and SMCI tables.

## Pipeline

```
raw files ──convert──► Markdown + front matter ──segment──► clauses.csv
                                                          │
            ┌─────────────────────────────────────────────┼──────────────────────┐
            ▼                                             ▼                      ▼
     opd-sheet → manual coding → opd-score         drafts (softening)     (position texts)
     legalization index + alpha                    pairs / lineage        smci → SMCI
```

### 1. Convert raw files to Markdown

```bash
aigov convert raw/ corpus/dv/ --metadata raw/metadata.csv
```

PDF (`pymupdf4llm`), HTML (`trafilatura`), DOCX (`pandoc`), TXT/MD. Page numbers are removed,
hyphenation repaired, article headings normalised (`## Article 5`, `## 第五条`). Each file
gets YAML front matter from `metadata.csv`. `conversion_report.csv` flags short outputs
(likely scans: use OCR), article-numbering gaps and files without metadata.

Every Markdown file looks like this:

```markdown
---
doc_id: COE-CAI-2023-ZD
mechanism_id: COE_AI_CONVENTION
doc_type: draft          # draft | final | position | submission | statement
variable_pool: DV        # DV | SMCI | DICTIONARY
stage: zero_draft
version_order: 1
date: 2023-01-06
language: en             # en | zh (lexicons provided), others fall back to en
actor: COE               # for position texts: ISO3 code of the state
source_url: https://...
---

## Article 1 – Object and purpose
1. ...
```

### 2. Segment into clauses (with modality and hedging)

```bash
aigov segment corpus/dv/ -o clauses.csv                 # treaties, resolutions
aigov segment corpus/declarations/ --unit sentence -o decl_clauses.csv
```

Clauses are tagged `preamble` / `operative` (UN preambular participles, preamble headings,
numbered operative paragraphs) and annotated with `modal_primary`, `modal_max`,
`hedge_count`, `hedge_density` and hedge categories.

### 3. Manual OPD coding and the legalization index

```bash
aigov opd-sheet clauses.csv -o opd_coding_sheet.xlsx    # or .csv
# each coder fills obligation / precision / delegation (1-3) in a copy
aigov opd-score coded_A.xlsx coded_B.xlsx -o opd_out
aigov opd-score coded_A.xlsx coded_B.xlsx -o opd_out --adjudicated adjudication.csv
```

Outputs: `reliability.csv` (Krippendorff's alpha per dimension), `disagreements.csv`,
`opd_consensus.csv`, `legalization_by_doc.csv`, `legalization_by_mechanism.csv`,
`auto_proxy_validity.csv`. Coding rules: [`docs/codebook_opd.md`](docs/codebook_opd.md).

### 4. Draft softening

```bash
aigov drafts clauses.csv --mechanism COE_AI_CONVENTION --opd opd_out/opd_consensus.csv -o drafts_out
```

Outputs per mechanism: `*_pairs.csv` (each clause: unchanged / modified / deleted / added,
Δmodal, Δhedges, direction, words removed/added), `*_summary.csv` (softening index,
binding clauses deleted/added), `*_lineage.csv` and `*_lineage_modal.csv` (clause
trajectories across all versions).

### 5. SMCI

```bash
aigov smci corpus/smci/ --participants participants.csv --mechanisms mechanisms.csv -o smci_out
```

`participants.csv`: `mechanism_id, actor[, role]`. `mechanisms.csv`:
`mechanism_id, negotiation_start_date`. Options: `--min-hits`, `--window-months`,
`--roles member,signatory`, `--coverage`, `--dictionary custom.yaml`.

Outputs: document counts, an eligibility log with a reason for every document,
actor profiles, and mechanism scores (SMCI, dominance HHI, coverage, imputation scenarios).

## Data store, analysis and the Jupyter Book

The course submission is a Jupyter Book (`book/`) plus a written report (`paper/`).

```bash
pip install -e ".[dev,convert,excel,analysis,book]"
aigov warehouse corpus -o data --manifest raw/manifest.csv   # DuckDB + Parquet, 35 data checks
jupyter-book build book/                                     # runs all 9 chapters
aigov paper paper/report_template.md -o paper/report_draft.md
```

On macOS, double-click `build_book.command` to run all of the above and open the book.

| Part | Chapters | Content |
|---|---|---|
| I Data engineering | 1 collection, 2 processing, 3 warehouse | scraping, conversion, schema, data contracts, provenance |
| II Measurement | 4 measurement, 5 description | deontic lexicon, validation sample, profiles by organisation |
| III Analysis | 6 softening (A), 7 vocabulary (C) | clustered logit with step fixed effects; weighted log-odds (Monroe et al. 2008) |
| IV Extension | 8 reuse (B), 9 conclusion | 6-gram shingling network; results register |

Each chapter records its headline numbers with `aigov.book.record`; `aigov paper` fills the
`{{key}}` placeholders of the report template with them. Methods and sources:
`docs/METHODOLOGY.md`; corpus expansion plan: `docs/corpus_expansion.md`.

## Python API

```python
from aigov import load_corpus
from aigov.segment import segment_corpus
from aigov.hedging import HedgeAnalyzer, hedge_summary
from aigov.drafts import analyze_drafts
from aigov.smci import run_smci
import pandas as pd

clauses = HedgeAnalyzer().annotate(segment_corpus(load_corpus("corpus/dv")))
print(hedge_summary(clauses))

res = analyze_drafts(clauses, "COE_AI_CONVENTION")
print(res.summary)

smci = run_smci(load_corpus("corpus/smci"),
                pd.read_csv("participants.csv"), pd.read_csv("mechanisms.csv"))
print(smci["mechanism_scores"])
```

## Review by hand of clauses the dictionary over-scores

The dictionary scores every "must" and every resolution "Decides" as binding (3). Many such
clauses oblige no one: headings and sentences with an abstract subject ("AI must be inclusive")
describe a desirable state, and "Decides to convene the Dialogue" arranges an organ's own
meetings. In a blind review of every such clause in 18 AI governance texts, a human coder
confirmed 18 of the 57 the dictionary had scored 3. Treat these scores as
provisional and review them by hand:

```bash
aigov score raw/_inbox -o scores                     # also writes scores/review_flags.csv
aigov review flag scores/scores_clauses.csv -o review_blind.xlsx      # shuffled, scores hidden
# code the sheet blind with the codebook: code_clause_type, code_strength, procedural (1 = procedural Decides)
aigov review apply scores/scores_clauses.csv review_coded.xlsx -o scores/scores_clauses_reviewed.csv
```

`apply` adds `strength_reviewed` and `binding_reviewed` (3 and not procedural); clauses coded as
not operative leave the table. `--documents DOC_ID ...` on `flag` adds every operative clause of a
document whose score looks doubtful as a whole. The sheet carries clause texts: keep it out of
public repositories when the texts are not yours to redistribute.

## Methodological safeguards

- **No common-source bias by construction.** SMCI uses only participants' position texts
  dated before the negotiation start; the legalization index uses the mechanism's own
  output texts.
- **Congruence ≠ dominance.** SMCI is 1 − mean pairwise total-variation distance between
  participants. The Herfindahl index of pooled shares is reported separately as a
  dominance measure, because it cannot distinguish two opposed participants from two
  identical mixed ones (see [`docs/methods.md`](docs/methods.md)).
- **Non-random missingness is reported, not hidden.** Coverage plus optimistic / uniform /
  pessimistic imputation scenarios for every mechanism.
- **Every automatic step is auditable.** Matched terms, modal terms and hedge terms are
  written next to each clause; eligibility decisions carry reasons.
- **Manual coding remains the measure.** Modality and hedging are proxies; their agreement
  with manual OPD scores is reported.

## Limitations

- The sovereignty dictionary is a **seed list** derived from theory. It must be calibrated
  (weighted log-odds on a separate calibration corpus) and validated on held-out texts
  before substantive use. Calibration texts must not overlap with SMCI texts.
- Lexicons cover English and Chinese. Use the English version of UN documents; for other
  languages, add a lexicon block in the YAML files or translate and flag `language`.
- Automatic proxies miss softening that does not change wording markers (removed
  deadlines) and misread scope exclusions ("shall not apply to ...") as strong clauses.
- Declaratory "must" and procedural "Decides" are scored as binding; `aigov review` flags them
  for review by hand (see above).
- Clause alignment assumes broadly stable drafting; heavily restructured drafts need a
  lower `--threshold` and manual review of `added`/`deleted` pairs.

## Project structure

```
aigov-textlab/
├── src/aigov/
│   ├── scrape/         polite client, link extraction, source registry runner
│   ├── describe.py     descriptive tables (overview, obligation profile, key terms, KWIC)
│   ├── viz.py          static figures (PNG)
│   ├── report.py       `aigov report`: tables + figures + report.md
│   ├── convert.py      PDF/HTML/DOCX → Markdown
│   ├── segment.py      Markdown → clause table
│   ├── hedging.py      modality and hedging
│   ├── opd.py          coding sheets, Krippendorff's alpha, legalization index
│   ├── drafts.py       draft alignment and softening
│   ├── smci.py         Sovereignty Model Congruence Index
│   ├── lexicon.py      phrase matcher (longest-match, EN/ZH)
│   ├── cli.py          `aigov` command
│   └── resources/      sources.yaml, lexicons (YAML), synthetic demo corpus
├── docs/               data collection protocol, codebook, methods
└── tests/              pytest suite (incl. Krippendorff reference values)
```

## Validation

The obligation dictionary was validated against blind hand coding of clauses it had never seen (quadratic weighted kappa):

| Test set | Operative clauses | Release | Weighted kappa | Kind of estimate |
|---|---|---|---|---|
| A (November 2026) | 131 | dictionary v0.2, earlier segmenter | 0.654 | held out |
| C (December 2026) | 116 | dictionary v0.2, segmenter v0.3 | 0.538 | held out |
| C (December 2026) | 116 | release 1.0.0 (list items take their lead-in) | 0.627 | post hoc |
| D (December 2026) | 150 sampled | release 1.0.0 | in progress | held out, analysis fixed before coding |

Agreement is moderate: shares per document are more reliable than single clauses. Details are in `docs/validation.md`.

## Use of AI tools

This toolkit was developed with the help of Claude (Anthropic), used as a coding and writing assistant: refactoring code, writing tests and proofreading documentation. The author designed the coding manual and the scale, drafted coding, did all hand coding of the development and test sets, decided every rule and threshold, and checked the results. All commits were made by the author.

## Citation

If you use this toolkit, please cite:

> CAO, Shuyu (2026). *AIGov TextLab: A Python Toolkit for Analysing Legal Obligation and Policy
> Language in Global AI Governance Documents* (Version 1.0.0) [Computer software]. Zenodo.
> https://doi.org/10.5281/zenodo.25309190

Citation metadata is in `CITATION.cff` (GitHub shows it under "Cite this repository").

## License

- Code: MIT (`LICENSE`).
- Hand coding in `report/tables/coded_public/` and documentation: CC BY 4.0.
- The official texts are not included; they are downloaded from the sources in
  `src/aigov/resources/sources.yaml` and remain under their own terms.
