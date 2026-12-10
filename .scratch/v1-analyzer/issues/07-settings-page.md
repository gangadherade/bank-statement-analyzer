# 07: Settings page

**What to build:** A Settings page where the owner can view, edit and delete categories (both levels) and rules (starter and learned), all stored in SQLite.

**Blocked by:** 06

**Status:** ready-for-agent

- [ ] Categories can be listed, added, renamed and deleted
- [ ] Rules can be listed (showing whether each is starter or learned), edited and deleted
- [ ] **Owner decision needed:** what happens when deleting a category that transactions or rules still use (block the delete, or move them to Uncategorized). Ask before implementing; don't guess
- [ ] Changes take effect for future imports; past transactions aren't re-categorized
- [ ] Tests through `Ledger` cover create, edit and delete for categories and rules, and the in-use deletion behavior
