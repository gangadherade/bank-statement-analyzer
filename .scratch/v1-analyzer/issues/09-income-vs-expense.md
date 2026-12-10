# 09: Income vs expense view

**What to build:** Any deposit into any checking account (personal or business) counts as income. A "Not income" category group (Reimbursement, Tax Refund, Refund) lets a deposit be moved out of income with one correction. The income vs expense view shows income and expense for each month plus totals for the selected range, with CSV and Excel downloads.

**Blocked by:** 08

**Status:** done

- [x] A positive amount into any checking account counts as income
- [x] A positive amount on a card is never income (it stays a negative expense)
- [x] The "Not income" group with Reimbursement, Tax Refund and Refund exists and is marked as such in SQLite
- [x] Moving a deposit into a "Not income" category removes it from income
- [x] The view shows income and expense per month, plus range totals
- [x] Downloads match the view
- [x] Tests through `Ledger` cover checking-deposit income, card credits not counting as income, the "Not income" group, and per-month and range totals

## Comments

**2026-12-09 (agent):** Implemented on branch `09-income-vs-expense`.
- **"Not income" marker:** a `not_income` column on `categories` (0 or 1, default 0).
  - It sits on the **group** and covers all its subcategories. Queries read the parent's flag for a subcategory and the group's own flag for a group, so a subcategory's own flag is ignored.
  - New databases: `starter_rules.yaml` has a new top-level `not_income: [Not income]` list, and seeding marks those groups. `load_starter` returns it as `Starter.not_income_groups`, which defaults to empty, so older YAML files still load. An entry that isn't a listed group is rejected at startup.
  - Existing databases: `_create_or_upgrade` adds the column when it's missing and, in the same step, marks the top-level group named `Not income`. This runs only when the column is added, so a later unmark (ticket 07) is never undone. A database whose group was renamed before this upgrade would not be marked. That can't happen yet, because renaming arrives with 07.
  - Spend (ticket 08) now reads the marker instead of the name, so renaming the group in Settings keeps it out of both spend and income.
- **Transfer stays matched by name** (`TRANSFER_GROUP`). Ticket 11 owns Transfer semantics and can give it a marker the same way if it has to survive a rename. Spend and income share one condition, `_COUNTED_SQL` in `ledger.py`: not in a marked group, and not Transfer.
- **Income definition** (`_INCOME_SQL`): a positive amount in a checking account (personal or business), unless it's in a "Not income" group or Transfer.
  - Card credits are never income. They stay negative expense in their category, as in 08.
  - Uncategorized deposits count as income. So does a positive checking amount in any other category, for example a tax refund that matched the Taxes rule, until it's moved to Not income › Tax Refund.
- **Expense** is 08's spend, from the same `_spend_rows`, so expense equals the Spend by category total for any range. Tests check this for every preset and every month.
- **`Ledger.income_vs_expense(date_range)`:** columns `month`, `income`, `expense` and `net`, in dollars.
  - One row per month the range spans, oldest first. For open ends, that means the months with any income or spend.
  - A final `Total` row covers the whole range. An empty ledger gives just a zero `Total` row.
  - The total row is part of the DataFrame, so the CSV and Excel downloads match what's shown.
- **UI:** an "Income vs expense" tab after Top merchants, driven by the shared date range picker. It shows Income, Expense and Net metrics (from the `Total` row), the monthly table, and CSV and Excel downloads. Smoke-tested headlessly with `AppTest` against a scratch DB for YTD, This month and All time: no exceptions and 10 download buttons.
- **Real data** (scratch DB, 16 files, 1,194 transactions): expense equals the Spend by category total for every preset, and the month rows sum to the `Total` row. Upgrading a copy of the existing `data/ledger.db` marked the `Not income` group.
- **Limits:**
  - Until ticket 10 pairs transfers, a move between the owner's own checking accounts counts as income on the receiving side and as Uncategorized spend on the sending side. A card payoff's checking side is Uncategorized spend and its card side is negative Uncategorized spend, as in 08.
  - Deposits are income whatever their category, in the Income group or not. Only the marker and Transfer take them out.
  - Marking or unmarking a group in the UI is left to ticket 07's Settings page. The column is ready for it.
