# 11: Undo transfers and the manual Transfer category

**What to build:** The owner can undo any detected transfer pair from the Detected transfers view. Both transactions go back to being normal income or expense, and the pair stays undone after future re-scans. A manual Transfer category covers anything the automatic pairing misses: transactions in it are excluded from income and expense, and it learns from corrections like any other category.

**Blocked by:** 06, 10

**Status:** ready-for-agent

- [ ] Undoing a pair puts both transactions back into income and expense
- [ ] An undone pair is remembered and never re-paired on later re-scans
- [ ] The Transfer category exists, and its transactions are excluded from income and expense
- [ ] Correcting a transaction to Transfer saves a learned rule, so future imports from that merchant land in Transfer
- [ ] Tests through `Ledger` cover undo, undo surviving a re-scan, Transfer exclusion, and the learned Transfer rule
