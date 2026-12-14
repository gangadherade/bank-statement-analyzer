# Deleting a category is never blocked: its transactions become uncategorized and its rules are deleted

Deleting a category (a group takes its subcategories with it; assumed, not yet confirmed by the owner) moves every transaction in it to Uncategorized, which puts them in the review queue. It also deletes every rule pointing to it, starter or learned. The Settings page shows how many transactions and rules will be affected before the owner confirms. This was the owner's choice (2026-12-09) over blocking the delete until the category is empty, which would force re-categorizing every transaction first. Moving the transactions to another category was not chosen because there is no good automatic target.

The deleted rules cannot be recovered, except by re-seeding a new database.
