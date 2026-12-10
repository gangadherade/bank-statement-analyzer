# 10: Automatic transfer detection and the Detected transfers view

**What to build:** After each re-scan, the app pairs transfers automatically and leaves them out of both income and expense. Two kinds are detected: credit card payoffs from checking, and moves between the owner's own accounts (same amount, opposite direction, both accounts in the config, within 5 days). Each transaction is in at most one pair, and when several transactions could pair, the closest date wins. A Detected transfers view lists every pair with its kind and has CSV and Excel downloads.

**Blocked by:** 02, 09

**Status:** done

- [x] A checking outflow and a matching card payment are paired as a card payoff
- [x] Payoffs are paired on amount, direction, account types and the 5-day window, and need the payment wording (below) on at least one side (owner decision, 2026-12-09)
- [x] Moves between own accounts are paired when the amount is the same, the direction is opposite, both accounts are configured and the dates are within 5 days
- [x] Day 5 pairs and day 6 does not
- [x] Each transaction is in at most one pair; when several could pair, the closest date wins
- [x] Paired transactions are excluded from income, expense, spend by category and top merchants
- [x] The Detected transfers view lists pairs (both sides, kind, amount, dates) for the selected range, with downloads
- [x] Tests through `Ledger` cover payoff pairing, own-account pairing, the 5-day boundary, ambiguous candidates, and exclusion from income and expense

## Comments

**2026-12-09 (owner decisions, recorded by agent):**
- **Card payoff rule:** a checking outflow and a credit on a configured card, same amount, within 5 days. At least one side must carry payment wording.
  - Checking side, as seen in BoA exports: `Online Banking payment to CRD ####`, `Online Scheduled payment to CRD ####`, `Mobile Banking payment to CRD ####`, `BANK OF AMERICA CREDIT CARD Bill Payment`.
  - Card side: `PAYMENT FROM CHK ####`, `ONLINE PAYMENT FROM CHK`, `ONLINE SCHEDULED PAYMENT FROM CHK`, and plain `PAYMENT` (also BoA's `PAYMENT - THANK YOU`).
  - Amount-only matching was rejected: it would let a merchant refund pair with an unrelated checking payment of the same amount.
- **`Online Scheduled Payment to ACCT# ####` is a loan or mortgage payment,** not a card payoff. It must stay as expense and never pair as a payoff. It can still pair as an own-account move only if a configured account shows the matching opposite amount; none does today.
- **Payments to a card that isn't configured** (for example `CITI AUTOPAY` while no Citi card is in config.yaml) stay as spend. That card's purchases aren't imported, so the payment is the only record of that spending. Once the card is configured (ticket 13), it pairs like any payoff.

**2026-12-09 (agent):** Implemented on branch `10-automatic-transfer-detection`.
- **Where:** the pairing rules live in a new module, `analyzer/transfers.py`, with no database code. `Ledger` feeds it the unpaired transactions and stores the pairs it returns.
- **Payment wording** is in one place, `transfers.PAYOFF_WORDING`. It holds regexes, matched case-insensitively against the description with its whitespace collapsed:
  - `checking`: `payment to CRD` (covers Online Banking, Online Scheduled and Mobile Banking), and a description starting `BANK OF AMERICA CREDIT CARD Bill Payment`.
  - `card`: the whole description is `PAYMENT`, `PAYMENT - THANK YOU`, `[ONLINE [SCHEDULED]] PAYMENT FROM CHK …`, or `ONLINE [SCHEDULED] PAYMENT`. BoA's business card export sometimes cuts the scheduled one off after `PAYMENT`. `LATE PAYMENT FEE` doesn't match.
  - `never_checking`: `payment to ACCT#`. A checking outflow with it is never a payoff, even when the card side has payment wording (owner decision).
  - To add Citi (ticket 13), add patterns to these tuples.
- **Pairing algorithm** (`transfers.find_pairs`):
  1. Candidates are the transactions not yet in a pair, from any scan, in accounts that are in config.yaml, with each account's type taken from config.yaml.
  2. A possible pair is a money-out and a money-in transaction of exactly equal size (cents), in different accounts, at most 5 days apart (inclusive), and of one of two kinds:
     - **payoff:** out of a checking account into a credit card account, with payment wording on at least one side, and the checking side not `ACCT#`.
     - **own_account:** out of a checking account into another checking account. No wording needed.
     - Nothing else pairs. A card outflow is never a side, card to card never pairs, and checking to card pairs only as a payoff. So a merchant refund can't pair with an unrelated payment, and a same-account reversal isn't a move.
  3. Possible pairs are sorted by (days apart, out id, in id) and taken greedily. A pair is kept unless one of its transactions is already in a kept pair. So the closest dates win, ties go to the lowest ids, the result doesn't depend on input order, and payoff and own-account candidates compete in the same pass.
- **Storage:** a new `transfer_pairs` table (`id`, `kind` `payoff`/`own_account`, `out_id`, `in_id`, `found_at`), created by `SCHEMA` with CREATE IF NOT EXISTS. `out_id` and `in_id` are each UNIQUE, so the database itself keeps a transaction in at most one pair (a transaction is only ever on one side, by its sign).
- **When:** at the end of every `rescan()`, in its own SQLite transaction after the files are stored. Existing pairs are kept and never recomputed: a closer candidate arriving later doesn't steal a paired transaction. `ImportReport.transfers_paired` counts the new pairs, and the import summary shows it as a fifth metric, "Transfers detected".
- **Upgrade:** a database from before this ticket is paired once, on `Ledger` init, when the `transfer_pairs` table doesn't exist yet. That way its totals are right as soon as the app opens, without waiting for a rescan. Later inits don't pair, so a page rerun never writes.
- **Exclusion:** `_PAIRED_SQL` in `ledger.py` is added to `_COUNTED_SQL`, which `_SPEND_SQL` and `_INCOME_SQL` share. So spend by category, top merchants, income, expense, and ticket 12's subscriptions (if they build on these) all leave both sides of a pair out, whatever their category.
- **View:** `Ledger.detected_transfers(date_range)` has the columns `kind` (`Card payoff`/`Own-account move`), `amount` (positive), `out date`, `out account`, `out description`, `in date`, `in account`, `in description` and `days apart`.
  - Rows are newest out-date first. A pair is listed when **either** side is in the range, so a payoff straddling a month end shows in both months.
  - The index, named `id`, is the pair's id, which ticket 11's undo can use. Exports leave it out.
  - There's a "Detected transfers" tab after Income vs expense, with CSV and Excel downloads. It was smoke-tested headlessly with `AppTest` on a scratch DB: All time and This month, a re-scan, both download buttons, and no exceptions.
- **Hook for ticket 11 (undo):** add a table such as `undone_transfer_pairs (out_id, in_id)`. Undo moves the row there from `transfer_pairs`, which puts both transactions back into income and expense at once. `Ledger._pair_transfers` then drops that exact combination from the possible pairs (for example a set passed to `find_pairs`), so it's never paired again, while each transaction could still pair with a different partner. The docstring of `_pair_transfers` says the same. The manual Transfer category (`TRANSFER_GROUP`) is unchanged.
- **Real data** (scratch DB, 16 files, 1,194 transactions): 19 pairs, 15 card payoffs and 4 own-account moves, all 0 or 1 day apart.
  - 8 card-side payment credits stayed unpaired. Each matches, to the cent and on the same day, an `Online Scheduled Payment to ACCT# ####` outflow from checking whose last four digits are the card's. Under the owner's decision those stay as spend. That decision may need another look (see below).
  - YTD income and expense each dropped by the same amount, the own-account moves. The payoffs' two sides already cancelled in the expense total, but they no longer show in Uncategorized or Top merchants.
  - Opening a copy of the existing `data/ledger.db` (checking accounts only) paired its 4 own-account moves on first open.
- **Limits and open questions:**
  - **`ACCT#` payments:** in the real data, half of the `ACCT#` outflows look like scheduled card payoffs (same amount, same day as a card's `PAYMENT FROM CHK` credit, same last four digits). They are left unpaired as decided, so both sides still show in Uncategorized spend and Top merchants, netting to zero. If the owner agrees, removing `never_checking` (or narrowing it to outflows with no matching card credit) would pair them.
  - Amounts must match exactly. A partial payment, or a payoff split into two payments, doesn't pair.
  - An account removed from config.yaml stops taking part in new pairs, but its existing pairs stay.
  - The 5-day window is on posted dates as imported.

**2026-12-10 (owner decision, recorded by agent):** The 2026-12-09 rule that `Online Scheduled Payment to ACCT# ####` is never a payoff is reversed. The real data showed the owner pays both BoA cards that way as well as a loan: every ACCT# payment to a card's last four matched that card's `PAYMENT FROM CHK` credit, same amount and same day, and the loan's never matched anything.
- The `never_checking` veto is removed.
- ACCT# wording is still not payoff wording on its own, so an ACCT# payment pairs only through the card's payment credit.
- Loan payments have no such credit and stay as expense, and a merchant refund can't pair with one.
- Real data: 27 pairs (23 card payoffs, 4 own-account moves). Every card payment credit is now paired, and the loan payments stay unpaired.
