# OPD Codebook: Rule Legalization Index

Version 0.1. Adapted from Abbott, Keohane, Moravcsik, Slaughter & Snidal (2000)
and Abbott & Snidal (2000). This codebook operationalizes the dependent variable
(rule legalization index) as the measurement dimension of institutionalization depth.

## 1. Unit of analysis

- **Coding unit:** one operative clause, as produced by `aigov segment`
  (a numbered paragraph of a treaty article or of a resolution's operative part).
- **Excluded:** preambular paragraphs, titles, signature blocks, annex headings.
  Definitions are coded (they usually score high on precision, low on obligation).
- **Declarations without numbering:** use `--unit sentence` so each commitment is a unit.
- Code each clause **as written**, independently of what you know about later
  implementation or the actors' intentions.

## 2. Dimensions and scales

Each dimension is scored 1, 2 or 3. Leave a cell empty only if the clause is
unintelligible; note the reason in `notes`.

### 2.1 Obligation: is the addressee legally bound?

| Score | Rule | Typical markers |
|---|---|---|
| 3 | Unconditional legal obligation or prohibition on identified parties | "shall", "must", "shall not", "are required to"; UN "Decides" |
| 2 | Commitment or expectation, or an obligation softened by a hedge | "should", "will", "commit to", "undertake to"; "shall seek to", "shall endeavour to"; "shall ... as appropriate" |
| 1 | Exhortation, permission, recognition, or no addressee | "may", "encourages", "invites", "calls upon", "recognizes", "welcomes"; descriptive statements |

Decision rules:
- A clause with "shall" plus a **domestic-deference** or **discretionary** hedge
  ("in accordance with its domestic law", "to the extent possible") is coded 2.
- If a clause binds only an organ of the institution (e.g. "The Secretariat
  shall prepare..."), code obligation 3 and capture the institutional element
  under delegation.
- Scope exclusions ("This Convention shall not apply to ...") are coded 1 for
  obligation: they remove rather than create obligations, even though they use
  "shall". The automatic modal proxy cannot see this; flag them in `notes`.

### 2.2 Precision: is the required conduct unambiguous?

| Score | Rule | Indicators |
|---|---|---|
| 3 | Conduct, addressee and conditions are specified so compliance can be assessed | deadlines, thresholds, numbers, defined terms, enumerated measures |
| 2 | Conduct is identifiable but leaves substantial interpretive discretion | "appropriate measures", "effective remedies" without criteria |
| 1 | Aspirational or general principle; compliance cannot be determined | "promote trustworthy AI", "foster cooperation" |

Decision rule: removing a deadline or threshold between drafts lowers precision
even when modality and hedging are unchanged.

### 2.3 Delegation: is a third party empowered to implement, monitor or adjudicate?

| Score | Rule | Indicators |
|---|---|---|
| 3 | A body (independent authority, treaty body, court, secretariat) is given monitoring, review, or dispute-settlement powers, or mandatory reporting to such a body is created | "independent authority", "Conference of the Parties shall review", "shall report to", "dispute settlement" |
| 2 | A body is mentioned with a facilitative or voluntary role | "may request assistance", "voluntary reporting", "platform for exchange" |
| 1 | No third-party role | |

## 3. Procedure

1. Read this codebook and code the 10 calibration clauses together (training round,
   not counted for reliability).
2. Each coder receives a copy of `opd_coding_sheet.csv` and fills `obligation`,
   `precision`, `delegation`, `coder` and `notes`. Coders do not see each other's sheets.
   The `auto_*` columns are hints only; disagreeing with them is expected.
3. Double-code at least 20% of clauses (randomly sampled, stratified by mechanism).
4. Run `aigov opd-score coded_A.csv coded_B.csv -o opd_out`.
   Target Krippendorff's alpha (ordinal) of 0.80 per dimension; 0.667 is the
   minimum for tentative conclusions (Krippendorff 2004).
5. Discuss every clause in `disagreements.csv`; record the adjudicated value and the
   rationale in an adjudication sheet (`clause_id, obligation, precision, delegation, rationale`),
   then rerun with `--adjudicated`.
6. If alpha is below target, revise the decision rules here, record the change in the
   version log, and recode the affected clauses.

## 4. Aggregation

- Clause level: three scores (1 to 3).
- Document level: mean of each dimension across operative clauses; legalization index
  = mean of the three dimension means; `legalization_index_01` rescales to 0 to 1.
- Mechanism level: the latest version (final text) by default (`legalization_by_mechanism.csv`).
- Report the three dimensions separately as well as the composite: mechanisms can reach
  similar composites through different profiles (high obligation and low delegation, or
  the reverse).

## 5. Version log

| Version | Date | Change |
|---|---|---|
| 0.1 | | Initial codebook |
