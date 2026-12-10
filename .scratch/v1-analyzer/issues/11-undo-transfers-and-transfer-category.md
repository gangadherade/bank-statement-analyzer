# 11: Undo transfers and the manual Transfer category

**What to build:** The owner can undo any detected transfer pair from the Detected transfers view. Both transactions go back to being normal income or expense, and the pair stays undone after future re-scans. A manual Transfer category covers anything the automatic pairing misses: transactions in it are excluded from income and expense, and it learns from corrections like any other category.

**Blocked by:** 06, 10

**Status:** done

- [x] Undoing a pair puts both transactions back into income and expense
- [x] An undone pair is remembered and never re-paired on later re-scans
- [x] The Transfer category exists, and its transactions are excluded from income and expense
- [x] Correcting a transaction to Transfer saves a learned rule, so future imports from that merchant land in Transfer
- [x] Tests through `Ledger` cover undo, undo surviving a re-scan, Transfer exclusion, and the learned Transfer rule

## Comments

**2026-12-10 (agent):** Implemented on branch `11-undo-transfers-and-transfer-category`.
- **Undo:** `Ledger.undo_transfer(pair_id)` moves the pair from `transfer_pairs` into a new `undone_transfer_pairs (out_id, in_id, kind, undone_at)` table in one SQLite transaction. Both sides then count as income or expense again.
  - `transfers.find_pairs` takes the undone (out, in) combinations as `excluded` and drops them before the greedy pass. That exact pair is never made again, but each side can still pair with a different partner, for example the next-closest match.
  - An unknown pair id raises `ValueError`.
- **UI:** the Detected transfers tab has a "Not a transfer?" selector with an "Undo pair" button, and a confirmation message.
  - Limit: there is no way to redo an undone pair from the app. If that's needed, restoring would mean deleting the row from `undone_transfer_pairs` and re-scanning.
- **Transfer category:** it is now marked in SQLite (`categories.transfer`) instead of matched by name, the same way as 09's `not_income`. The marker sits on the group, covers its subcategories, and survives a rename in Settings.
  - New databases mark it from `transfer: [Transfer]` in `starter_rules.yaml`.
  - An existing database gets the column and marks its `Transfer` group by name, once.
  - `_COUNTED_SQL` reads the marker, so Transfer transactions are left out of income, expense, spend by category, top merchants and subscriptions.
  - Correcting a transaction to Transfer learns a rule like any other category (ticket 06), so future imports from that merchant land in Transfer.
- **Review queue (owner request):** both sides of a detected transfer are left out of the review queue and its count, since they need no category. Undoing a pair brings any uncategorized side back.
- **Real data** (scratch database): the all-time review queue went from 614 to 560. That's the 54 paired transactions (27 pairs). Undoing one pair in the app brought its 2 transactions back to the queue, and a re-scan didn't re-pair it. Upgrading a copy of `data/ledger.db` marked its Transfer group.
