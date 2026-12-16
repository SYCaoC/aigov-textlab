# Data collection protocol

This protocol documents how the corpus is collected, so that it can be
reproduced and reported in a methods chapter.

## 1. Corpus design

| Pool | Content | Role in the study | First sources (v0.2) |
|---|---|---|---|
| DV | Mechanism output texts: drafts and final texts | Rule legalization index; hedging; draft softening | GDC (5 versions), CoE Framework Convention (drafts + final), G7 Hiroshima AI Process, AI summit declarations, UNGA AI resolutions, OECD AI Recommendation |
| PROCESS | Negotiation records: meeting reports, lists of participants | Process tracing; participant lists | CoE CAI plenary meeting reports and lists of participants |
| CONTEXT | Explanatory material | Interpretation only, never coded | CoE Explanatory Report |
| SMCI | Participants' pre-negotiation position texts | Sovereignty Model Congruence Index | Next phase (GDC member state inputs, CCW statements) |

The DV and SMCI pools come from different documents, and SMCI texts must
pre-date each mechanism's negotiation start. This separation addresses
common-source bias.

## 2. Source registry

All sources are declared in `src/aigov/resources/sources.yaml`
(`aigov scrape list`). Each document carries its metadata at the point of
collection: `doc_id`, `mechanism_id`, `doc_type`, `variable_pool`, `stage`,
`version_order`, `date`, `language`. Entries flagged `verify: true` have a URL
or date that must be checked against the document's cover page before analysis.

Three source kinds:

- **documents**: fixed URLs with full metadata (most reliable; used for draft series).
- **page_links**: a seed page whose links are filtered by regular expressions on
  URL, link text and nearest heading; the meeting date is parsed from the heading.
- **manual**: sites that disallow automated access in `robots.txt`
  (UN Digital Library) or that the OECD scraper handles. These are written to
  `manual_downloads.csv` with the exact file name to save; the next run
  registers them with their checksum.

## 3. Collection ethics and reliability

- `robots.txt` is checked for every host; disallowed URLs are never requested.
- At least 2 seconds between requests to the same host (`--delay`).
- A descriptive User-Agent with a contact address (`--contact` or `AIGOV_CONTACT`).
- Retries with exponential backoff on timeouts, HTTP 429 and 5xx.
- Existing files are never re-downloaded (resumable runs).
- SHA-256 checksum for every file; identical content under a second URL is
  logged as a duplicate instead of entering the corpus twice.
- `scrape_log.csv` records every attempt with its status and error.

## 4. From raw files to analysis

```bash
aigov scrape run -o raw/ --contact you@university.edu      # 1. collect
aigov convert raw/ corpus/ --metadata raw/manifest.csv      # 2. PDF/HTML -> Markdown + front matter
aigov report corpus/ -o report/                              # 3. clauses, indicators, figures
```

`raw/manifest.csv` doubles as the metadata table for `convert`, so every
Markdown file inherits its metadata and checksum.

## 5. Quality control before analysis

1. **Metadata:** resolve every `verify: true` entry (date and version on the cover page).
2. **Conversion:** review files flagged in `corpus/conversion_report.csv`
   (very short output suggests a scan; article-number gaps suggest lost headings).
3. **Segmentation and modality:** fill `check_clause_type` and `check_modal` for the
   50 random clauses in `report/tables/segmentation_sample.csv`; report accuracy.
   Target: at least 90% correct operative/preamble classification.
4. **Lexicon gaps:** add deontic markers or hedges found in the sample to `hedges.yaml`
   and rerun the report.

## 6. What the preliminary analysis shows (descriptive only)

`aigov report` produces, per output document: clause counts, the distribution of
deontic strength across operative clauses, hedging density, thematic vocabulary,
and for mechanisms with several versions the clause-level drafting trajectory.
These are descriptive maps of the corpus and automatic proxies; they motivate
and illustrate the research design but do not test hypotheses. Manual OPD
coding remains the measure of the dependent variable.
