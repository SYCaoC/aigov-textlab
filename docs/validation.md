# Validation of the obligation-strength measure

This page summarises how the clause scores produced by AIGov TextLab were checked against
blind human coding, how the released version was chosen, and what the remaining errors are.
The coding rules are in [`codebook_strength.md`](codebook_strength.md); the text-free labels
are in [`report/tables/coded_public/`](../report/tables/coded_public/).

## At a glance

A score comes from three parts, each versioned separately:

| Part | What it decides | Version in release 1.0.0 | Other versions |
|---|---|---|---|
| Coding manual ([`codebook_strength.md`](codebook_strength.md)) | How a human codes a clause; the reference the tool is checked against | v0.3 (final) | v0.1, v0.2 |
| Segmenter | What counts as a clause: where it starts and ends, which lead-in a list item belongs to, which text is preamble, annex or noise | v0.3 | earlier segmenter (`segmenter="legacy"`) |
| Dictionary | Which score (0 to 3) each clause gets, from its words | v0.2, with list items taking the lead-in recorded by the segmenter | rules v0.3 and dictionary v0.4, kept as options, never selected |

Weighted kappa compares the dictionary's scores with the human codes on the same clauses, so it
checks the dictionary *given* a segmentation. The segmentation itself was checked by hand
(243 clauses, `report/tables/segmentation_check/`). Its main effect is on which clauses enter
a document's or mechanism's totals (preamble, annexes and noise are left out), not on kappa.
Kappas obtained with different segmenters are computed on different units and are not directly
comparable.

Every stage, in order:

| Stage | Date | Clauses | Segmenter | Manual | Dictionary | Weighted kappa | Kind of estimate |
|---|---|---|---|---|---|---|---|
| Pilot | Nov 2026 | 50 | earlier | v0.1 → v0.2 | v0.1 → v0.2 | 0.20 → 0.77 | development |
| Training set B | Nov 2026 | 300 | earlier | v0.2 | v0.2 → rules v0.3 | 0.614 → 0.684 | development |
| Test set A | Nov 2026 | 131 operative | earlier | v0.2 | v0.2 / rules v0.3 / classifier | **0.654** / 0.642 / 0.632 | held out; v0.2 kept |
| Development set | Dec 2026 | 256 (those matching segmenter v0.3) | v0.3 | v0.3 | v0.2 → v0.4 | 0.572 → 0.697 | development |
| Test set C | Dec 2026 | 116 operative | v0.3 | v0.3 | v0.2 / v0.4 | **0.538** / 0.536 | held out; v0.2 kept |
| Test set C, after correction | Dec 2026 | 116 operative | v0.3 | v0.3 | release 1.0.0 (v0.2 + list-item correction) | 0.627 | post hoc: correction decided after C was scored |
| Test set D | Dec 2026 | 150 | v0.3 | v0.3 | release 1.0.0, compared with v0.2 without the correction | pending | held out; analysis registered before coding |

Only the held-out rows estimate accuracy on new texts. Development rows are computed on the
clauses the rules were written from, so they are optimistic: the gains on B and on the
development set did not carry over to A and C.

## What is measured

Each operative clause of an official text receives one score for the strongest action
requirement it places on an actor: **0** none (recognises, notes, welcomes), **1** exhortation
(encourages, invites, may), **2** commitment (will, should, commits to, shall endeavour to), or
**3** binding (shall, must, undertakes to). A `shall` qualified by domestic law or discretion
("as appropriate", "in accordance with its domestic law") counts as 2. A list item without a
marker of its own takes the level of its lead-in. Preambles, annexes, explanatory reports and
segmentation noise are not scored.

## Data and splits

All labels were coded by one coder (the author), blind to the dictionary's output.

| Set | Clauses | Coded | Role |
|---|---|---|---|
| Pilot | 50 | Nov 2026 | Codebook v0.1 → v0.2 |
| Test set A | 150 | Nov 2026 | Held-out test, round 1 |
| Training set B | 300 | Nov 2026 | Development, round 1 |
| Development set (pilot + A + B, relabelled under codebook v0.3) | 500 | Dec 2026 | Development, round 2 |
| Test set C | 120 (116 operative) | Dec 2026 | Held-out test, round 2; drawn with seed 20261208 from document families not used before |
| Test set D | 150 | Dec 2026 | Held-out test of release 1.0.0; seed 20261209; excludes every clause coded before |

## Selection rule, fixed before any test

Candidates are ranked by transparency (simpler rules first). A more complex candidate replaces
a simpler one only if, on the held-out test set's operative clauses, its quadratic weighted
kappa is at least **0.05 higher** and the 95% interval of the difference from a paired
bootstrap (2,000 resamples of the same clauses) **excludes 0**. Each test set is used for one
comparison only.

## Round 1 (November 2026)

| Candidate (segmenter of November 2026) | Weighted kappa on test set A (n = 131) |
|---|---|
| Dictionary v0.2 | **0.654** |
| Rules v0.3 | 0.642 |
| Hybrid classifier | 0.632 |

Neither upgrade met the rule, so v0.2 was kept. Rules v0.3 had raised kappa on training set B
from 0.614 to 0.684, but the gain did not carry over to A: the revisions had fitted the
development sentences rather than the language of new texts.

## Round 2 (December 2026)

**What changed before the test, and why.** A score depends on two components: the
*segmenter*, which cuts a text into clauses and records which lead-in each list item belongs
to, and the *dictionary*, which scores each clause. Both were revised in round 2.

- *Segmenter v0.3.* A hand check of 243 clauses showed that the earlier segmenter split list
  items from their lead-ins, kept page furniture and participant lists as clauses, and mixed
  annexes and recitals into the operative text. Segmenter v0.3 keeps each list item as its own
  clause with the `clause_id` of its lead-in (`cap_id`), labels recitals as preamble and
  annexes as annex, and marks noise. It changes the units being scored, so results obtained
  with the two segmenters are not directly comparable: test set A was coded and scored on the
  earlier segmentation, test set C on segmenter v0.3. Release 1.0.0 uses segmenter v0.3 in
  every command (`aigov score`, `aigov report`, `aigov segment`); the earlier segmenter remains
  available as `segmenter="legacy"` only to reproduce the November results.
- *Codebook v0.3 and dictionary v0.4.* The codebook was revised (77 development clauses
  re-reviewed). Dictionary v0.4 implemented it and was tuned on the development set only
  (kappa 0.572 → 0.697 on the 256 development clauses that match the new segmentation
  exactly). Its code was frozen, with SHA-256 checksums recorded, before test set C was scored
  once.

Both candidates below were run on the same segmentation, so the comparison isolates the
dictionary.

| Candidate (segmenter v0.3, used by release 1.0.0) | Weighted kappa on test set C (n = 116) |
|---|---|
| Dictionary v0.2 | **0.538** |
| Dictionary v0.4 | 0.536 |

Difference −0.002, 95% interval [−0.157, 0.146]. The rule was not met; **dictionary v0.2
remains the default** (`aigov.rules.RULES_VERSION`). v0.4 stays available as `rules="0.4"`.

## Correction after the test: list items (December 2026)

Inspecting the test errors after this comparison showed a fault in how the two components fit
together. Codebook rule 6 says that a list item without a marker of its own takes the level of
its lead-in. Dictionary v0.2 implements this by guessing the lead-in from paragraph numbers and
punctuation, a method written for the earlier segmenter. Segmenter v0.3 gives a list item the
paragraph number of its lead-in, so v0.2's guess often concludes that the list has ended, and
the items score 0, although the segmenter has recorded the link (`cap_id`). A synthetic test
("We commit to:" followed by two lettered items) shows the fault without any coded data.

Release 1.0.0 corrects it: whenever the segmenter has recorded a lead-in, list items take its
level. The dictionary's word lists and rules are unchanged. With this correction, weighted
kappa on test set C is **0.627** (0.538 before). Because the decision to correct was taken after
test set C had been scored, 0.627 is a post-hoc estimate, not a held-out one; the corrected
pipeline is tested on a new test set D (next section). The
pipeline evaluated under the pre-registered rule remains available as `inherit="chapeau"`
(command line: `aigov score --inherit-chapeau`) for robustness checks.

A test in the repository (`tests/test_release_matches_validation.py`) runs `aigov score` on the
corpus and fails if any clause of test set C receives a score different from the one recorded
in the evaluation, for both the release default (kappa 0.627) and `inherit="chapeau"` (0.538):
the released commands reproduce the evaluated pipelines exactly.

## Test set D: held-out test of release 1.0.0 (registered 9 December 2026)

Test set D gives release 1.0.0 an accuracy estimate that no design choice has seen. It holds 150
clauses from the 16 final texts that were never coded before (pilot, A, B and C excluded, with
their near duplicates), at least 3 per mechanism and the rest in proportion to size (seed
20261209); 50 are list items with a recorded lead-in. The author codes them blind with codebook
v0.3 (final), on the clauses as cut by segmenter v0.3. The analysis was fixed before coding:

- **Primary estimate.** Weighted kappa of release 1.0.0 on the clauses coded as operative, with a
  95% bootstrap interval (2,000 resamples, seed 20261209); also exact agreement, agreement within
  one level, share scored too high, and the same figures for list items alone.
- **Comparison.** The same figures for `inherit="chapeau"` and the paired difference. If the
  release is lower by at least 0.05 with an interval excluding zero, the default reverts to
  `inherit="chapeau"`; otherwise it stays.

**Result:** pending; it will be reported here as it comes.

## What the errors show (post-hoc, not used for selection)

- **Structure matters more than wording.** Letting list items take the lead-ins recorded by
  the segmenter raises kappa on C from 0.538 to 0.627 (see the correction above), more than
  any change of wording rules did.
- **Most under-scoring comes from coverage.** Of the 28 clauses that the coder scored 1 to 3
  and v0.4 scored 0, most were list items without a recorded lead-in or used verbs that are
  not in the lexicon (*Establishes*, *Supports*, *We call for*).
- **Hand-written heuristics transfer poorly.** Rules written for development sentences (for
  example, discounting "must" after an abstract subject) removed correct markers in new texts.
  Of the 20 test clauses where v0.2 and v0.4 disagree, each was right on 8 and 7 respectively.
- **Some list items are still missed.** Lettered sub-paragraphs that the segmenter does not
  recognise as list items (frequent in UN resolutions) cannot inherit a lead-in at all; fixing
  this belongs to the segmenter and to the next version.

## Using the scores

Agreement between the dictionary and the coder is moderate (weighted kappa 0.65 on test set A
with the earlier segmenter, and 0.63 on test set C with segmenter v0.3, the latter post hoc;
the held-out estimate for release 1.0.0 comes from test set D). Scores are most reliable when aggregated to
documents or mechanisms. Texts dominated by unnumbered lists (strategies, guides, resolutions
with long sub-paragraph lists) deserve a manual check, and results can be re-run with
`inherit="chapeau"` to see whether conclusions depend on how list items are scored.

## Limitations and next steps

- One coder. Intra-coder agreement (50 clauses re-coded after two weeks) and a second coder
  (template in `report/tables/annotation/second_coder_template.csv`) are planned.
- Test sets of about 120 clauses give wide intervals (about ±0.15).
- Next version (thesis stage): repair lead-in linking in the segmenter, add a lexicon of
  clause-initial verbs coded once for the whole corpus, drop fragile heuristics, and test the
  result once on a new test set (E). Test set D is reserved for release 1.0.0.

## Files

| File | Content |
|---|---|
| `report/tables/coded_public/*.csv` | Text-free human labels (pilot, A, B, development set, C) |
| `report/tables/annotation/test_set_C/` | Sampling script and allocation, model comparison, scored test set, frozen checksums |
| `report/tables/segmentation_check/` | Segmentation spot check (judgements and resolution) |
| `report/tables/annotation/test_set_D/` | Sampling script, allocation, sample identifiers and the registered analysis of test set D |
