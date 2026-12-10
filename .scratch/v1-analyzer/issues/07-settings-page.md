# 07: Settings page

**What to build:** A Settings page where the owner can view, edit and delete categories (both levels) and rules (starter and learned), all stored in SQLite.

**Blocked by:** 06

**Status:** done

- [x] Categories can be listed, added, renamed and deleted
- [x] Rules can be listed (showing whether each is starter or learned), edited and deleted
- [x] Deleting a category that transactions or rules still use moves those transactions to Uncategorized and deletes the rules that point to it (owner decision, 2026-12-09)
- [x] Changes take effect for future imports; past transactions aren't re-categorized
- [x] Tests through `Ledger` cover create, edit and delete for categories and rules, and the in-use deletion behavior

## Comments

**2026-12-09 (owner decision, recorded by agent):** When a category still in use is deleted, its transactions move to Uncategorized (and so appear in the review queue) and every rule pointing to it, starter or learned, is deleted. No blocking. Deleting a group is assumed to delete its subcategories the same way (not yet confirmed by the owner).

**2026-12-09 (agent):** Implemented on branch `07-settings-page`.
- **Categories** (`Ledger`), named by path everywhere, as in `categories()` and `set_category`:
  - `add_category(name, group=None)` adds a top-level group, or a subcategory under an existing group, and returns the new path.
  - `rename_category(path, new_name)` renames in place (no moving between groups) and returns the new path. Transactions and rules keep pointing at the same row, so they show the new path.
  - `category_usage(path)` and `delete_category(path)` return a `CategoryUsage(subcategories, transactions, rules)`. Delete follows the owner decision and is never blocked: in one SQLite transaction, the transactions of the category (and, for a group, of its subcategories) go to Uncategorized and every rule pointing at any of them, starter or learned, is deleted. A group takes its subcategories with it (the recorded, still-unconfirmed assumption). The UI says so before the delete.
  - Names are trimmed and must be non-empty, can't contain `›`, and must be unique among their siblings *ignoring case* (`food` next to `Food` would be confusing). A group can't be called Uncategorized, which `set_category` already uses for "no category". A subcategory name may repeat across groups (Insurance › Auto, Transport › Auto). An unknown path, or a subcategory given as the parent, raises `ValueError`.
- **Rules** (`Ledger`), identified by rule id because a pattern alone isn't unique (a learned and a starter rule may share one):
  - `rules()` is a DataFrame of pattern, category path and source, indexed by `id` like `transactions()`. Learned rules come first, then by pattern.
  - `update_rule(rule_id, pattern=None, category=None)` and `delete_rule(rule_id)`. Patterns are upper-cased with whitespace collapsed, matching the cleaned-up merchant names. A rule can't be moved to Uncategorized; delete it instead.
  - **Editing keeps the rule's source.** A starter rule stays a whole-word starter rule, and a learned rule keeps matching the exact merchant. Turning an edited starter rule into a learned one would silently change *how* it matches, which an edit shouldn't do.
  - One rule per pattern *per source*: the learned case is the existing unique index, and editing into a clash gives a clear `ValueError` for either source (two identical starter patterns would only tie). A learned and a starter rule may share a pattern; the learned one wins as before.
- **Future imports only:** nothing re-runs rules over stored transactions. Tests check that past rows keep their category after a rule is edited or deleted while new imports follow the change, and that deleting a learned rule lets the starter rule apply again on the next import.
- **UI:** a Settings tab in its own module, `analyzer/settings_page.py` (`render(ledger)`), so `app.py` only gains the tab and one call. Categories: a list, and Add / Rename / Delete panels. Delete shows a warning with the counts ("Deleting Food also deletes its 3 subcategories; 200 transactions move to Uncategorized and 40 rules are deleted.") and stays disabled until a confirm box is ticked. Rules: an editable table (pattern and category editable, source read-only, a delete checkbox). Every change goes through `Ledger`, shows its outcome or the `ValueError` message, bumps the same `category_edits` counter the transaction editors use, and reruns. That refreshes the category options everywhere and resets every editor, so no stale edit is replayed.
- **Real data** (scratch DB, 16 files, 1,194 transactions, 160 starter rules): in a headless `AppTest` run, adding, renaming and a duplicate (`food`) behaved as expected. Deleting Food moved its 200 transactions to Uncategorized and deleted 40 rules; the review-queue tab label rose accordingly. In the rules table, an edit, a category change and a delete were saved together and were not replayed on rerun, and an edit into an existing starter pattern showed the error and changed nothing.
- **Limits:**
  - Spend still excludes Transfer and "Not income" by name (ticket 08), so renaming either group in Settings puts it back into spend until 09/10 mark them in SQLite.
  - No way to add a rule by hand or move a subcategory to another group; neither is in the ticket.
  - Several edits in the rules table are saved one by one. If one is rejected, the ones before it are already saved, and the message shows the error.
