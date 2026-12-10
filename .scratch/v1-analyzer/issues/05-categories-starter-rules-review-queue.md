# 05: Categories, starter rules and the review queue

**What to build:** Every imported transaction gets one category. Merchant names are cleaned up before matching (for example `STARBUCKS #1234 SEATTLE` becomes `STARBUCKS`). There is a two-level category list (for example `Food › Groceries`). On first run, starter rules for common US merchants are copied from a YAML file in the repo into SQLite, once only. Transactions that match no rule go to Uncategorized. A review queue view lists Uncategorized transactions with a prominent count and has download buttons. The transactions table shows the merchant and category.

**Blocked by:** 01

**Status:** ready-for-agent

- [ ] Merchant names are cleaned up at import, and the cleaned name is stored alongside the raw description
- [ ] Categories have two levels, and each transaction has exactly one category
- [ ] A starter rules YAML (Amazon → Shopping, Shell → Transport › Fuel, Netflix → Subscriptions, Whole Foods → Food › Groceries, and others) and a starter category list ship with the repo
- [ ] Starter rules and categories are copied into SQLite on first run only; later runs don't overwrite edits or deletions
- [ ] Transactions that match no rule are Uncategorized
- [ ] The review queue view lists Uncategorized transactions, shows the count prominently, and has CSV and Excel downloads
- [ ] The transactions table shows the cleaned-up merchant and category
- [ ] Tests through `Ledger` cover rule matching through cleaned-up names, Uncategorized, one-time seeding and the review queue count
