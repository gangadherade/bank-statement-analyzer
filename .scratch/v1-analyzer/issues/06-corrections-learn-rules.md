# 06: Corrections that learn rules

**What to build:** The owner changes a transaction's category inline in the transactions table or review queue. That transaction is updated, and a learned rule is saved for its cleaned-up merchant name, replacing any earlier learned rule for that merchant. Learned rules win over starter rules and apply only to future imports. Past transactions are never rewritten. A transaction categorized from the review queue leaves the queue.

**Blocked by:** 05

**Status:** done

- [x] Editing a category inline in the transactions table updates that transaction
- [x] Editing a category in the review queue updates it and removes it from the queue, and the count goes down
- [x] A correction saves a learned rule for the transaction's cleaned-up merchant name
- [x] A second correction for the same merchant replaces the earlier learned rule
- [x] Learned rules take precedence over starter rules
- [x] Learned rules apply to future imports only; existing transactions from that merchant are unchanged
- [x] Tests through `Ledger` cover the correction, rule creation and replacement, precedence, and the future-only rule

## Comments

**2026-12-09 (agent):** Implemented on branch `06-corrections-learn-rules`.
- **Correction:** `Ledger.set_category(transaction_id, category)` takes a path from `categories()` (`Food › Dining`, or a group such as `Subscriptions`) or `Uncategorized`.
  - It updates that one transaction. Other transactions from the same merchant keep their category.
  - It saves a learned rule for the transaction's cleaned-up merchant name, replacing any earlier learned rule for it. A partial unique index (`rules_learned_pattern`) keeps one learned rule per merchant.
  - An unknown category path or transaction id raises `ValueError` and changes nothing. A subcategory must be given with its group (`Groceries` alone is rejected).
- **Uncategorized is an allowed target.** It puts the transaction back in the review queue and deletes the learned rule for that merchant, so future imports fall back to the starter rules. That gives the owner an undo for a wrong correction without the Settings page (ticket 07). Storing a "learned Uncategorized" rule would instead block a matching starter rule, which is rarely what anyone wants.
- **Matching:** a learned rule matches only a merchant *equal* to its pattern, not whole-word containment. It came from one merchant, so it shouldn't capture others (a rule learned for `SHELL OIL` doesn't touch `SHELL OIL EXPRESS`). An exact learned match wins outright; otherwise the longest starter match applies as before. `Rule` has a `learned` flag; `categorize.match` does the precedence.
- **Future imports only:** rules apply when a file is stored. Nothing re-runs rules over existing rows, so past transactions are never rewritten. A rescan with no new files changes nothing.
- **Transaction id:** `transactions()` and `review_queue()` now carry the transaction id as the DataFrame *index* (named `id`), not as a column. The visible columns and the CSV and Excel downloads are unchanged, since exports use `index=False`. `test_export.py` checks that.
- **UI:** both tables use `st.data_editor`. Only the category column is editable, as a selectbox of `Uncategorized` plus `categories()`. A changed cell calls `set_category`, then the page reruns. The editor's key gets a counter that goes up after each save. Without it, Streamlit would replay the old edit onto whichever row moved into that position, for example the next row in the review queue.
- **Real data** (scratch database): unchanged at 16 files, 1,194 transactions, 616 uncategorized. In a headless `AppTest` run, an edit in the review queue took the count to 615 and updated the tab label, and a further rerun didn't apply the edit again.
- **Limits:** learned rules can't be listed or deleted in the UI yet (ticket 07's Settings page). A merchant name the clean-up gets wrong yields a learned rule just as narrow as that name.
