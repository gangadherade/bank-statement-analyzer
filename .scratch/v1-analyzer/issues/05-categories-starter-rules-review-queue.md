# 05: Categories, starter rules and the review queue

**What to build:** Every imported transaction gets one category. Merchant names are cleaned up before matching (for example `STARBUCKS #1234 SEATTLE` becomes `STARBUCKS`). There is a two-level category list (for example `Food › Groceries`). On first run, starter rules for common US merchants are copied from a YAML file in the repo into SQLite, once only. Transactions that match no rule go to Uncategorized. A review queue view lists Uncategorized transactions with a prominent count and has download buttons. The transactions table shows the merchant and category.

**Blocked by:** 01

**Status:** done

- [x] Merchant names are cleaned up at import, and the cleaned name is stored alongside the raw description
- [x] Categories have two levels, and each transaction has exactly one category
- [x] A starter rules YAML (Amazon → Shopping, Shell → Transport › Fuel, Netflix → Subscriptions, Whole Foods → Food › Groceries, and others) and a starter category list ship with the repo
- [x] Starter rules and categories are copied into SQLite on first run only; later runs don't overwrite edits or deletions
- [x] Transactions that match no rule are Uncategorized
- [x] The review queue view lists Uncategorized transactions, shows the count prominently, and has CSV and Excel downloads
- [x] The transactions table shows the cleaned-up merchant and category
- [x] Tests through `Ledger` cover rule matching through cleaned-up names, Uncategorized, one-time seeding and the review queue count

## Comments

**2026-12-09 (agent):** Implemented on branch `05-categories-starter-rules-review-queue`.
- **Merchant clean-up** (`categorize.clean_merchant`), tuned on the owner's real descriptions:
  - Upper-cases the description and strips card-processor prefixes (`TST*`, `SQ *`, `WWP*`, …).
  - Cuts at ACH ` DES:`, `*`, `#`, Zelle memos and `Conf#`, and ` - `.
  - Drops a leading store number, everything from the first later word containing a digit, and a trailing US state code.
  - Stored in `transactions.merchant` next to the raw description.
- **Categories:** `categories` table, two levels via `parent_id`.
  - A transaction can sit in a group itself (Subscriptions) or a subcategory (Food › Groceries).
  - `category_id` NULL means Uncategorized.
  - Foreign keys carry no ON DELETE action, so deleting an in-use category is blocked for now. Ticket 07 must ask the owner what should happen.
- **Starter list:** `src/analyzer/starter_rules.yaml`, with 18 groups and about 150 merchant names for common US chains.
  - It already includes the "Not income" group (Reimbursement, Tax Refund, Refund) and Transfer, so tickets 09 and 11 don't need to add categories to an already-seeded database. The "Not income" marker itself is left to 09.
  - Every rule must name a listed category, or startup fails with the bad name.
- **Seeding:** copied on first run only, recorded in a `meta` table (`starter_seeded`). Later runs, even with a different YAML file, change nothing.
- **Matching:** a rule matches whole words in the cleaned merchant (`BP` doesn't match `BPMC`), and the longest matching name wins (AMAZON PRIME beats AMAZON). `rules.source` is `starter` or `learned`, so ticket 06 has its hook. Learned-beats-starter precedence is 06's to implement.
- **Upgrade:** a database from tickets 01–04 gets the new columns, and its existing transactions are cleaned and categorized once, at seeding. They had no category before, so nothing is rewritten.
- **UI:** "Transactions" and "Review queue (N)" tabs. The queue shows the count as a large number and has CSV and Excel downloads. Both tables show merchant and category.
- **Real data** (scratch database): 1,194 transactions, 616 uncategorized. About 114 of those are Zelle or own-account payments and transfers (tickets 10/11). The rest are mostly local merchants, which corrections in 06 will cover. Upgrading a copy of the existing `data/ledger.db` worked.
