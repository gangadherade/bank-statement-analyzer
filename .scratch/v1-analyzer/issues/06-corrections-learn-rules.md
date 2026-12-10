# 06: Corrections that learn rules

**What to build:** The owner changes a transaction's category inline in the transactions table or review queue. That transaction is updated, and a learned rule is saved for its cleaned-up merchant name, replacing any earlier learned rule for that merchant. Learned rules win over starter rules and apply only to future imports. Past transactions are never rewritten. A transaction categorized from the review queue leaves the queue.

**Blocked by:** 05

**Status:** ready-for-agent

- [ ] Editing a category inline in the transactions table updates that transaction
- [ ] Editing a category in the review queue updates it and removes it from the queue, and the count goes down
- [ ] A correction saves a learned rule for the transaction's cleaned-up merchant name
- [ ] A second correction for the same merchant replaces the earlier learned rule
- [ ] Learned rules take precedence over starter rules
- [ ] Learned rules apply to future imports only; existing transactions from that merchant are unchanged
- [ ] Tests through `Ledger` cover the correction, rule creation and replacement, precedence, and the future-only rule
