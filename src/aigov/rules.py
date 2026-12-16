"""Which version of the measurement rules the toolkit uses.

``RULES_VERSION`` is the version selected under decision D26 (2026-11-21): on the
independent test set A, neither the v0.3 rules nor the hybrid classifier beat v0.2 by
the pre-registered margin, so the more transparent v0.2 remains the default. v0.3 is
kept, documented and selectable (``rules="0.3"``) for comparison and future work.

v0.3 adds (all developed on training set B, D25): epistemic "may", markers inside the
content of an acknowledgement or a relative clause, deference-hedged "shall" scored 2,
"request"/"recommends", noise blocks (titles, dates, disclaimers), paragraph numbers
without a dot ("2 The Parties ..."), and bullets as chapeau items.
"""

RULES_VERSION = "0.2"
V03_TERMS = {"request", "recommends", "recommend"}
# v0.4 (2026-12-08): implements codebook v0.3 final (decisions D34, D38); developed on the
# 500-clause development set only (D29); evaluated once on test set C under D26.
V04_TERMS = {
    "intend to", "intends to",
    r"re:\btasks?\s+(?:our|the|its|their)\b",
    r"re:\bare\s+working\s+together\b",
}
