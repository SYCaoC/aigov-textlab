# Test set D

Test set D is the held-out test of release 1.0.0: 150 clauses
never coded before (test set C included), coded blind by the author with codebook v0.3 (final),
then used once, with the analysis fixed before coding:

- **Primary estimate.** Quadratic weighted kappa between the release pipeline (segmenter v0.3,
  dictionary v0.2, list items taking the lead-in recorded by the segmenter) and the author's codes,
  on the clauses she codes as operative, with a 95% bootstrap interval (2,000 resamples, seed
  20261209). Also: exact agreement, agreement within one level, share scored too high, and the
  same figures for list items alone.
- **Comparison.** The same figures for the pre-registered pipeline (`inherit="chapeau"`) and the
  paired bootstrap difference. If the release pipeline is lower by at least 0.05 with an interval
  excluding zero, the default reverts to `inherit="chapeau"`; otherwise it stays.
- Whatever the result, it is reported as it comes in `docs/validation.md`.

Files:

- `make_test_set_d.py` draws the sample: segmentation of the 16 final texts, operative clauses of
  at least 5 words (AI provisions only for the G7 summit communiqués of 2023 and 2024), exclusion of
  near duplicates of every clause already coded (pilot, A, B, C), 3 clauses per mechanism plus the
  rest in proportion to size, seed 20261209.
- `test_set_D_allocation.csv`: eligible, excluded and drawn clauses per mechanism.
- `test_set_D_sample.csv`: the 150 drawn clauses (identifiers only).
- `test_set_D_blind_2026-12-09.xlsx`: the coding sheet with the clause texts and no dictionary
  scores. It quotes the official texts, so it is not distributed; the codes are kept as a CSV
  without texts once coding is done.
