# Transfer pairs: exact amount, at most 5 days, payment wording for card payoffs

After each import, unpaired transactions are matched into transfer pairs. A pair is money out of a checking account and money in on another of the owner's accounts, for exactly the same amount, at most 5 days apart (inclusive). Matching is greedy: closest dates first, then lowest ids, and each transaction is in at most one pair. Checking to checking is an own-account move and needs no wording. Checking to credit card is a card payoff only if at least one side has payment wording. Card to card, and any card outflow, never pair, so a merchant refund can't pair with an unrelated payment of the same amount.

An undone pair is remembered and never detected again. Pairs aren't re-checked when the config changes.

## Considered options

- Amount only, no wording: rejected, because a card refund and a checking payment of the same amount would pair.
- Wording only: rejected, because it can't tell which card was paid.
- Fuzzy amounts or split payments: not supported. A partial payoff, or one split in two, stays unpaired.

## History

At first, BoA's `Online Scheduled Payment to ACCT# ####` was treated as a loan payment that must never pair. Real data showed the owner pays both cards that way as well as a loan. On 2026-12-10 the owner reversed the veto. ACCT# wording is still not payment wording on its own, so a payment to a card pairs through the card's own `PAYMENT FROM CHK` credit, and a loan payment, which has no such credit, stays spend.
