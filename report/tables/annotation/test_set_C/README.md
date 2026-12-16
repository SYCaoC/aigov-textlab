# Test set C

## Test set C (drawn 7 December 2026)

Test set C is the final, one-time test of the dictionary: about
120 clauses never coded before, coded blind by the author with codebook v0.3, then used once to
compare dictionary v0.2 with v0.3 under the rule fixed in advance.

- `make_test_set_c.py` draws the sample: segmentation of the 16 final texts, operative clauses of
  at least 5 words (AI provisions only for the G7 summit communiqués of 2023 and 2024), exclusion
  of near duplicates of every clause already coded (pilot, test set A, training set B), 5 clauses
  per mechanism plus the rest in proportion to size, seed 20261208.
- `test_set_C_allocation.csv`: eligible, excluded and drawn clauses per mechanism.
- `test_set_C_sample.csv`: the 120 drawn clauses (identifiers only).
- `test_set_C_blind_2026-12-07.xlsx`: the coding sheet with the clause texts and no dictionary
  scores. It quotes the official texts, so it is not distributed; the codes will be kept
  as a CSV without texts once coding is done.

The UNESCO and BRICS texts were downloaded by hand (`raw/manual_downloads.csv`), saved in
`raw/unesco/` and `raw/brics/` (also in the course project's `data/raw/`), and converted to
`corpus/unesco/` and `corpus/brics/` with pymupdf4llm 1.28.2. Text that the converter read off
photographs and graphics is dropped by the segmentation (`src/aigov/segmentation.py`).
Rerunning the script from this folder reproduces the sample exactly (checked 7 Dec 2026).
