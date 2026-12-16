# Segmentation check

## Segmentation check, 7 December 2026

- Files: `segmentation_check_2026-12-07_judgements_public.csv` (the author's judgement on each
  sampled clause: `seg_status`, `comment`). In 19 comments the author had pasted passages of the
  official text to show where a clause should end; those passages are replaced by
  `[quoted text removed]` and the row is marked `comment_edited = yes`. The full version is kept
  locally and not distributed. Also `make_segmentation_check.py` (draws the sample,
  seed 20261207, and rebuilds the sheet with the clause texts). The sheet with the texts
  (`segmentation_check_2026-12-07.xlsx`) is kept locally and not distributed, because it
  quotes the official texts. To see the judgements next to the texts,
  rerun the script and join on `check_id`.
- Input: `clauses.parquet` from aigov-textlab, segmentation used with scoring tool v0.2.
- Sample: 243 clauses. All of the Bletchley Declaration (21) and the Council of Europe
  Convention (131); from the EU AI Act, 20 recitals, all of Article 5 (26), 30 other article
  clauses and 15 annex clauses.
- Result: 144 ok, 60 list items cut off from their lead-in sentence, 17 noise, 14 annex text
  attributed to Article 113, 5 wrong article or heading, 2 not judged. Several comments also
  report missing paragraph numbers.

Decisions taken after the check:

1. List items stay separate clauses. Each item records its lead-in sentence and inherits its
   strength (codebook v0.3, Q5).
2. Recitals of the EU AI Act are preamble and are excluded from measurement, like the
   preambles of all other texts.
3. Annexes and appendices are kept in the data, labelled as annex, and excluded from
   measurement in every text.
4. Noise is removed: participant lists, dates and update notes, treaty series lines, chapter
   and article titles, signature formulas, page headers and footnotes.

Re-check after the fix (same 243 clauses, rerun after the segmentation was extended to all 16 texts, new segmentation in
`src/aigov/segmentation.py`; clause-by-clause matches in
`segmentation_check_2026-12-07_resolution.csv`):

| Problem found | Clauses | Now |
|---|---|---|
| list item cut off from its lead-in | 60 | 51 linked to their lead-in (`cap_id`), 9 unnumbered subparagraphs kept with the number of their paragraph |
| noise | 17 | all labelled noise or dropped |
| annex text | 15 | all labelled annex |
| wrong article or heading | 5 | heading now "Article n – title", paragraph number restored |
| EU recitals | 20 | preamble (decision 2) |

Tests for these rules: `tests/test_segmentation_v03.py`.
