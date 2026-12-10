# 04: Drop duplicates from overlapping statements

**What to build:** When two statement files overlap, each transaction is imported only once. Duplicates are matched on date, amount, description and account. The same date, amount and description on two different accounts are kept as separate transactions. The import summary shows how many duplicates were dropped.

**Blocked by:** 01

**Status:** done

- [x] Overlapping statements for one account produce each transaction once
- [x] Identical date, amount and description on two different accounts are both kept
- [x] The duplicate count appears in the import report and UI
- [x] Tests through `Ledger` cover overlapping files, the cross-account case and the report count

## Comments

**2026-12-09 (agent):** Implemented on branch `04-drop-duplicate-transactions`.
- A new file's rows are checked against the ledger for the same account, matched on date, amount (cents) and description, before they are stored. Files are stored one at a time, so two overlapping files in the same re-scan are handled too.
- Matching counts copies instead of treating any repeat as a duplicate. A row is dropped only while the ledger still holds an unmatched copy. Two identical coffees on one day in one statement are both kept. A later statement with that day overlapping adds nothing, and one with an extra genuine copy adds just that one. A literal "same key means duplicate" rule would silently delete real repeat purchases.
- Descriptions must match exactly after trimming whitespace. If a bank rewords a description between exports, the row will not be caught.
- `ImportReport.duplicates_dropped` is shown as a fourth metric in the import summary.
- Real-data re-check: 16 files, 1,194 transactions, 0 duplicates (the owner's statements don't overlap).
