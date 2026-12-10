# 10: Automatic transfer detection and the Detected transfers view

**What to build:** After each re-scan, the app pairs transfers automatically and leaves them out of both income and expense. Two kinds are detected: credit card payoffs from checking, and moves between the owner's own accounts (same amount, opposite direction, both accounts in the config, within 5 days). Each transaction is in at most one pair, and when several transactions could pair, the closest date wins. A Detected transfers view lists every pair with its kind and has CSV and Excel downloads.

**Blocked by:** 02, 09

**Status:** ready-for-agent

- [ ] A checking outflow and a matching card payment are paired as a card payoff
- [ ] Payoffs are paired on amount, direction, account types and the 5-day window, and need the payment wording (below) on at least one side (owner decision, 2026-12-09)
- [ ] Moves between own accounts are paired when the amount is the same, the direction is opposite, both accounts are configured and the dates are within 5 days
- [ ] Day 5 pairs and day 6 does not
- [ ] Each transaction is in at most one pair; when several could pair, the closest date wins
- [ ] Paired transactions are excluded from income, expense, spend by category and top merchants
- [ ] The Detected transfers view lists pairs (both sides, kind, amount, dates) for the selected range, with downloads
- [ ] Tests through `Ledger` cover payoff pairing, own-account pairing, the 5-day boundary, ambiguous candidates, and exclusion from income and expense

## Comments

**2026-12-09 (owner decisions, recorded by agent):**
- **Card payoff rule:** a checking outflow and a credit on a configured card, same amount, within 5 days. At least one side must carry payment wording.
  - Checking side, as seen in BoA exports: `Online Banking payment to CRD ####`, `Online Scheduled payment to CRD ####`, `Mobile Banking payment to CRD ####`, `BANK OF AMERICA CREDIT CARD Bill Payment`.
  - Card side: `PAYMENT FROM CHK ####`, `ONLINE PAYMENT FROM CHK`, `ONLINE SCHEDULED PAYMENT FROM CHK`, and plain `PAYMENT` (also BoA's `PAYMENT - THANK YOU`).
  - Amount-only matching was rejected: it would let a merchant refund pair with an unrelated checking payment of the same amount.
- **`Online Scheduled Payment to ACCT# ####` is a loan or mortgage payment,** not a card payoff. It must stay as expense and never pair as a payoff. It can still pair as an own-account move only if a configured account shows the matching opposite amount; none does today.
- **Payments to a card that isn't configured** (for example `CITI AUTOPAY` while no Citi card is in config.yaml) stay as spend. That card's purchases aren't imported, so the payment is the only record of that spending. Once the card is configured (ticket 13), it pairs like any payoff.
