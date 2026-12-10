# 09: Income vs expense view

**What to build:** Any deposit into any checking account (personal or business) counts as income. A "Not income" category group (Reimbursement, Tax Refund, Refund) lets a deposit be moved out of income with one correction. The income vs expense view shows income and expense for each month plus totals for the selected range, with CSV and Excel downloads.

**Blocked by:** 08

**Status:** ready-for-agent

- [ ] A positive amount into any checking account counts as income
- [ ] A positive amount on a card is never income (it stays a negative expense)
- [ ] The "Not income" group with Reimbursement, Tax Refund and Refund exists and is marked as such in SQLite
- [ ] Moving a deposit into a "Not income" category removes it from income
- [ ] The view shows income and expense per month, plus range totals
- [ ] Downloads match the view
- [ ] Tests through `Ledger` cover checking-deposit income, card credits not counting as income, the "Not income" group, and per-month and range totals
