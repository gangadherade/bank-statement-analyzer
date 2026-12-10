# 10: Automatic transfer detection and the Detected transfers view

**What to build:** After each re-scan, the app pairs transfers automatically and leaves them out of both income and expense. Two kinds are detected: credit card payoffs from checking, and moves between the owner's own accounts (same amount, opposite direction, both accounts in the config, within 5 days). Each transaction is in at most one pair, and when several transactions could pair, the closest date wins. A Detected transfers view lists every pair with its kind and has CSV and Excel downloads.

**Blocked by:** 02, 09

**Status:** ready-for-agent

- [ ] A checking outflow and a matching card payment are paired as a card payoff
- [ ] **Owner input needed:** the payoff description patterns each bank uses. Ask before relying on them
- [ ] Moves between own accounts are paired when the amount is the same, the direction is opposite, both accounts are configured and the dates are within 5 days
- [ ] Day 5 pairs and day 6 does not
- [ ] Each transaction is in at most one pair; when several could pair, the closest date wins
- [ ] Paired transactions are excluded from income, expense, spend by category and top merchants
- [ ] The Detected transfers view lists pairs (both sides, kind, amount, dates) for the selected range, with downloads
- [ ] Tests through `Ledger` cover payoff pairing, own-account pairing, the 5-day boundary, ambiguous candidates, and exclusion from income and expense
