# 08: Date range picker, spend by category and top merchants

**What to build:** Every view gets a date range picker with these presets: This month, Last month, YTD (the default), Last 12 months, All time and Custom. Two new views: monthly spend by category, and top merchants by total spend. Card credits (returns, merchant refunds, cashback) count as negative expenses in the category their merchant name matches, so a $100 shoe purchase and its $100 return leave Shopping at $0. Both views have CSV and Excel downloads.

**Blocked by:** 05

**Status:** done

- [x] The date range picker is on every existing view, with all six presets and YTD as the default
- [x] Presets are worked out from a supplied "today" so they can be tested
- [x] The monthly spend by category view shows each category's spend per month in the range
- [x] The top merchants view ranks cleaned-up merchant names by total spend in the range
- [x] Card credits are negative expenses in their matched category and never count as income
- [x] Downloads match the view for the selected range
- [x] Tests through `Ledger` cover each preset against a fixed today, the shoe refund netting Shopping to $0, top merchant ordering, and downloads

## Comments

**2026-12-09 (agent):** Implemented on branch `08-date-range-spend-top-merchants`.
- **Date ranges** (`analyzer/dates.py`, no Streamlit): `DateRange(start, end)` includes both ends, and `None` leaves an end open. `preset_range(preset, today, custom_start, custom_end)` works out each preset from a supplied today.
  - This month: the 1st to today. Last month: the whole previous calendar month. YTD: Jan 1 to today (the default).
  - **Last 12 months:** the current month plus the 11 before it, so the 1st of the month 11 months back through today (on Jan 15 2026: Feb 1 2025 to Jan 15 2026). Using whole calendar months keeps the monthly view at exactly 12 columns, with only the current month partial. In December it equals YTD.
  - All time: open at both ends, so it covers every transaction. Custom: the two dates; a start after the end is rejected.
- **Ledger:** `transactions`, `review_queue` and `uncategorized_count` take an optional `date_range`. With no argument they cover everything, so existing callers are unchanged. New: `spend_by_category(date_range)` and `top_merchants(date_range)`.
- **Spend definition** (in one place: `_SPEND_SQL` and `NOT_SPEND_GROUPS` in `ledger.py`). Spend is money out as a positive number:
  - Card accounts: every transaction. Credits (returns, merchant refunds, cashback) are negative spend in the category their merchant matched at import, so the $100 shoes and their return leave Shopping › Clothing at $0. They never touch income.
  - Checking accounts: outflows only. Deposits are income (09), never negative spend.
  - The Transfer category and the whole "Not income" group are left out, in both directions. Transfers are neither income nor expense. A "Not income" deposit (reimbursement, tax refund, refund) comes out of income, but there is no spending category to net it against, so counting it as negative spend would only add a meaningless negative "Not income" row. With the group left out, one correction to "Not income" takes a deposit out of every total.
  - Ticket 10 adds its paired-transfer exclusion to the same condition. Ticket 09 can reuse the same joins for income.
- **Monthly spend by category:** one row per category, as a full path with Uncategorized included. There is a `YYYY-MM` column for every month the range spans (for All time, the months that have spend), plus a `total`. The largest total comes first. A category that nets to zero, such as a purchase and its return, stays visible.
- **Top merchants:** rank, cleaned-up merchant, number of transactions and spend, sorted by spend with ties broken by name. Every merchant is listed, so one with only refunds sits at the bottom with negative spend.
- **UI:** a single date range picker above the tabs drives every view (Spend by category, Top merchants, Transactions, Review queue). It defaults to YTD. Custom shows From/To date inputs and an error if From is after To. The review queue's count and tab label follow the range. Every view downloads exactly the table shown, as CSV and Excel. Smoke-tested headlessly with `AppTest` against a scratch DB: every preset, Custom, the bad-Custom error and all 8 download buttons.
- **Real data** (scratch DB, 16 files, 1,194 transactions): the spend-by-category and top-merchant totals agree for every preset. About two-thirds of all-time spend is Uncategorized, mostly card payoffs, Zelle and moves between own accounts, which tickets 06, 10 and 11 handle.
- **Limits:**
  - Card payoffs from checking are not detected as transfers until ticket 10. The checking side shows as Uncategorized spend, and the card side's payment credit shows as negative Uncategorized spend. With both accounts imported they roughly cancel in the Uncategorized total, but both appear in Top merchants: one at the top, one at the bottom.
  - Transfer and "Not income" are matched by name, so renaming them in Settings (07) would put them back into spend. Ticket 09 should mark the "Not income" group in SQLite, and the exclusion should then read that marker.
  - Dates are the posted dates as imported, and "today" comes from the machine's clock.
