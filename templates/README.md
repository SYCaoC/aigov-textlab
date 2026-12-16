# Templates

Empty tables with the column headers the CLI expects.

| File | Used by | Notes |
|---|---|---|
| `metadata.csv` | `aigov convert --metadata` | `file` = path relative to the raw folder; other columns become front matter |
| `mechanisms.csv` | `aigov smci --mechanisms` | `negotiation_start_date` (YYYY-MM-DD) defines the pre-negotiation cut-off; `anchoring_tier` (none / discursive / structural) is your manual IV2 coding, carried along for analysis |
| `participants.csv` | `aigov smci --participants` | one row per mechanism x actor; use ISO3 codes; `role` = member / observer / signatory, filter with `--roles` |
| `adjudication.csv` | `aigov opd-score --adjudicated` | final values for clauses listed in `disagreements.csv`, with the reason |
