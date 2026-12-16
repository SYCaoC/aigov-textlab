# Methods

This note documents every quantity the toolkit computes, so that results can be
reported transparently in a methods chapter or appendix.

## 1. Research design link

| Variable | Source corpus | Module | Output |
|---|---|---|---|
| SMCI (IV1, productive power) | participants' **pre-negotiation** position texts | `aigov.smci` | `smci_mechanism_scores.csv` |
| Rule legalization index (DV) | mechanism output texts (final and drafts) | `aigov.opd` | `legalization_by_*.csv` |
| Hedging / deontic modality (DV proxy, strategic ambiguity) | same as DV | `aigov.hedging` | `clauses.csv`, `hedge_summary.csv` |
| Draft softening (process tracing) | successive drafts of one mechanism | `aigov.drafts` | `*_pairs.csv`, `*_summary.csv` |

The independent variable and the dependent variable are computed from **different
corpora**, and SMCI documents must pre-date the founding date t0 (main specification) and, in a robustness check, the negotiation start. This separation is
the design's answer to common-source bias. Institutional anchoring (IV2) is coded by
hand from pre-existing institutional facts and is not part of this toolkit.

## 2. SMCI

**Step 1. AI passages.** For general texts (speeches, strategies) only sentences that
mention AI, plus `window` neighbouring sentences (default 1), are analysed. Disable with
`--no-ai-filter` for texts that are entirely about AI.

**Step 2. Dictionary counts.** For participant *i* and model *k* ∈ {individual, corporate, state}:

    f_ik = Σ weight(term)   over matched terms of model k

Matching is longest-first and non-overlapping ("state sovereignty" is not also counted
as "sovereignty").

**Step 3. Shares.** Counts of all eligible documents of participant *i* for a mechanism
are summed, then

    s_ik = f_ik / Σ_k f_ik

Length normalisation cancels out within a participant, so it is not applied. Participants
with fewer than `min_hits` raw hits (default 10) are treated as missing.

**Step 4. Congruence (primary).**

    TV(i, j) = ½ Σ_k |s_ik − s_jk|              (total variation distance, 0..1)
    SMCI     = 1 − mean over all pairs i<j of TV(i, j)

1 = all participants share the same profile; 0 = every pair is fully disjoint.

**Step 5. Dominance (secondary).**

    S_k = mean_i s_ik
    HHI = Σ_k S_k²            (1/3 .. 1)
    dominance = (HHI − 1/3) / (2/3)

Dominance measures whether one sovereignty model dominates the pooled discourse. It is
**not** a congruence measure: two fully opposed participants (1,0,0) and (0,1,0) receive
the same HHI as two identical participants (.5,.5,0). This is why SMCI uses pairwise
distance and HHI is kept as a separate, theoretically distinct indicator.

**Eligibility.** A document counts for mechanism *m* if: its actor participates in *m*;
its date is earlier than *m*'s founding date t0 (`t0_date`); and it falls within
`window_months` (default 36) before t0. Robustness: `anchor="negotiation_start"` moves the
end of the window to the negotiation start (`negotiation_start_date`), so that only texts
written before the negotiation could influence them remain. A document tagged with `mechanism_id` counts only for
those mechanisms; an untagged document (e.g. a national AI strategy) is a candidate for
every mechanism its actor joins. Every decision is logged with a reason in
`smci_assignments.csv`.

**Missing participants.** Coverage = valid participants / all participants. Because
smaller states are systematically under-represented in position documents, missingness
is not random. Three imputation scenarios are reported:

- `smci_optimistic`: missing participants hold the observed mean profile;
- `smci_uniform`: missing participants hold (1/3, 1/3, 1/3);
- `smci_pessimistic`: missing participants all hold the pure single-model profile that
  minimises SMCI.

These are sensitivity scenarios, not bounds on the true value. In particular, when the
observed participants are already maximally divergent, adding any profile can raise the
mean pairwise similarity, so a scenario value may exceed the observed SMCI. Report the
observed value together with coverage and the scenario range, and test whether
substantive conclusions change across scenarios.

## 3. Deontic modality and hedging

For every clause:

- `modal_primary`: strength of the first deontic marker (3 binding, 2 commitment,
  1 exhortation/permission, 0 none). Longer phrases are matched first, so
  "shall seek to" scores 2, not 3.
- `modal_max`: strongest marker anywhere in the clause.
- `hedge_count`, `hedge_density` (per 100 tokens), and counts by category:
  conditional, discretionary, domestic deference, softener.

Document summary (`hedge_summary.csv`): share of binding operative clauses, share of
hedged clauses, mean hedge density.

Validity: these are automatic proxies. `auto_proxy_validity.csv` reports Spearman
correlations between manual OPD scores and the proxies; low correlations indicate
lexicon gaps or clause types the proxy cannot read (scope exclusions, definitions).

## 4. Draft softening

Consecutive versions of one mechanism are aligned clause by clause:

1. similarity = `difflib` ratio on token sequences (CJK characters are tokens);
2. one-to-one optimal assignment (Hungarian algorithm, `scipy.optimize.linear_sum_assignment`);
3. pairs below `--threshold` (default 0.45) are split into a deletion and an addition;
4. similarity ≥ 0.97 is `unchanged`, otherwise `modified`.

For each matched pair: Δmodal = modal_to − modal_from, Δhedges = hedges_to − hedges_from.

| Δmodal | Δhedges | direction |
|---|---|---|
| < 0, or 0 with > 0 | | softened |
| > 0, or 0 with < 0 | | hardened |
| signs conflict | | mixed |
| 0 | 0 | no_change |

Transition summary:

    softening_index = (n_softened − n_hardened) / n_modified          (−1 .. 1)

plus binding clauses deleted/added, mean modal strength and share of binding clauses
before and after. When manual OPD scores are supplied (`--opd`), Δobligation,
Δprecision and Δdelegation are added per pair; these capture changes the proxy misses
(e.g. a deleted deadline lowers precision only).

`*_lineage.csv` traces each clause across all versions under a stable `lineage_id`,
which supports the longitudinal layer of the analysis.

## 5. Reliability

Krippendorff's alpha is computed from the coincidence matrix for nominal, ordinal
(default) or interval data, handles any number of coders and missing values, and is
validated against the reference example in Krippendorff (2011): nominal 0.743,
ordinal 0.815, interval 0.849 (`tests/test_opd_drafts.py`).

## References

- Abbott, K. W., Keohane, R. O., Moravcsik, A., Slaughter, A.-M., & Snidal, D. (2000). The concept of legalization. *International Organization*, 54(3), 401-419.
- Abbott, K. W., & Snidal, D. (2000). Hard and soft law in international governance. *International Organization*, 54(3), 421-456.
- Bradford, A. (2023). *Digital Empires*. Oxford University Press.
- Koremenos, B., Lipson, C., & Snidal, D. (2001). The rational design of international institutions. *International Organization*, 55(4), 761-799.
- Krippendorff, K. (2004). *Content Analysis: An Introduction to Its Methodology* (2nd ed.). Sage.
- Krippendorff, K. (2011). Computing Krippendorff's alpha-reliability. Annenberg School for Communication, University of Pennsylvania.
- Monroe, B. L., Colaresi, M. P., & Quinn, K. M. (2008). Fightin' words. *Political Analysis*, 16(4), 372-403.
