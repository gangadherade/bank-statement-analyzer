# 07: Settings page

**What to build:** A Settings page where the owner can view, edit and delete categories (both levels) and rules (starter and learned), all stored in SQLite.

**Blocked by:** 06

**Status:** ready-for-agent

- [ ] Categories can be listed, added, renamed and deleted
- [ ] Rules can be listed (showing whether each is starter or learned), edited and deleted
- [ ] Deleting a category that transactions or rules still use moves those transactions to Uncategorized and deletes the rules that point to it (owner decision, 2026-12-09)
- [ ] Changes take effect for future imports; past transactions aren't re-categorized
- [ ] Tests through `Ledger` cover create, edit and delete for categories and rules, and the in-use deletion behavior

## Comments

**2026-12-09 (owner decision, recorded by agent):** When a category still in use is deleted, its transactions move to Uncategorized (and so appear in the review queue) and every rule pointing to it, starter or learned, is deleted. No blocking. Deleting a group is assumed to delete its subcategories the same way (not yet confirmed by the owner).
