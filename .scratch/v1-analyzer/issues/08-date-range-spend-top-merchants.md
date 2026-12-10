# 08: Date range picker, spend by category and top merchants

**What to build:** Every view gets a date range picker with these presets: This month, Last month, YTD (the default), Last 12 months, All time and Custom. Two new views: monthly spend by category, and top merchants by total spend. Card credits (returns, merchant refunds, cashback) count as negative expenses in the category their merchant name matches, so a $100 shoe purchase and its $100 return leave Shopping at $0. Both views have CSV and Excel downloads.

**Blocked by:** 05

**Status:** ready-for-agent

- [ ] The date range picker is on every existing view, with all six presets and YTD as the default
- [ ] Presets are worked out from a supplied "today" so they can be tested
- [ ] The monthly spend by category view shows each category's spend per month in the range
- [ ] The top merchants view ranks cleaned-up merchant names by total spend in the range
- [ ] Card credits are negative expenses in their matched category and never count as income
- [ ] Downloads match the view for the selected range
- [ ] Tests through `Ledger` cover each preset against a fixed today, the shoe refund netting Shopping to $0, top merchant ordering, and downloads
