# Cleaning decisions, and what each one changes

Every rule below is a choice a person made. Each can be argued with, so each one is written down with its size.

| # | Decision | Rows affected | Why |
|---|---|---|---|
| 1 | Remove the duplicated sheet overlap. The Excel file has two sheets; both contain 1-9 Dec 2010 (identical rows). Keep that window from the first sheet only | 22,523 lines (£377,488) | Certain: same rows twice. Without this, Dec 2010 revenue is overstated by 48.6% |
| 2 | Remove identical repeated lines (same invoice, product, quantity, time, price, customer) | 11,812 lines | Likely a double load, but a customer could in theory scan the same item twice. Switch off with `dedupe_exact_duplicates: false` in `dbt_project.yml` |
| 3 | Exclude adjustment invoices (id starts with A) | 6 lines (-£147,614) | Bad-debt write-offs, not sales |
| 4 | Exclude non-product stock codes (POST, DOT, M, BANK CHARGES...) | 5,974 lines (£76,882 net) | Postage and fees are not product sales |
| 5 | Exclude price <= 0 | 5,928 lines (worth £0, so no revenue effect) | Free samples or stock corrections, not sales |
| 6 | Keep guest checkouts in revenue, leave them out of customer counts | 13.1% of sale revenue | They are real sales but cannot be tracked to a person |
| 7 | Returns are counted in the month the cancellation was **issued**, not the month of the original sale | all returns | The file does not link a cancellation to its original invoice |

Note: decisions 1 and 2 overlap in effect. The sheet overlap rows are identical copies, so rule 2 would also remove them; rule 1 exists so the fix does not depend on rule 2 being switched on. The test `assert_december_2010_not_double_counted` was confirmed to fail when both are disabled.
