# 04: Drop duplicates from overlapping statements

**What to build:** When two statement files overlap, each transaction is imported only once. Duplicates are matched on date, amount, description and account. The same date, amount and description on two different accounts are kept as separate transactions. The import summary shows how many duplicates were dropped.

**Blocked by:** 01

**Status:** ready-for-agent

- [ ] Overlapping statements for one account produce each transaction once
- [ ] Identical date, amount and description on two different accounts are both kept
- [ ] The duplicate count appears in the import report and UI
- [ ] Tests through `Ledger` cover overlapping files, the cross-account case and the report count
