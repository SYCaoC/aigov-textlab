# Changelog

## 1.0.0 (December 2026)

Version used in the research report *Why most global AI governance texts do not bind* (Cao 2026).

- Obligation dictionary v0.2, kept after the comparison with v0.3 and v0.4 on held-out test set C.
- Clause segmenter v0.3; list items take the obligation level of their lead-in ("Parties shall: (a) ...").
- `aigov score`: scores new documents (PDF, HTML, DOCX, TXT, Markdown or folders).
- `aigov review flag` and `aigov review apply`: blind hand review of the clauses the dictionary over-scores (binding scores resting on "must" alone, procedural "Decides").
- Coding manual v0.3 and text-free hand-coded labels (pilot, test set A, training set B, test set C) under CC BY 4.0.
- Validation record: weighted kappa 0.654 (test set A, held out), 0.538 (test set C, held out), 0.627 (test set C with release 1.0.0, post hoc); test set D sampled for the held-out estimate of release 1.0.0.

## 0.2.0 (November 2026)

- Obligation dictionary v0.2, scoring tool `aigov score`, leakage-safe sampling of test set A and training set B.
