# 12: Recurring subscriptions view

**What to build:** A recurring subscriptions view finds repeating charges: same cleaned-up merchant name, amounts within ±10% of each other, a regular weekly, monthly or annual cadence, and at least 3 charges (2 for annual). Each subscription shows its cadence, latest amount, next expected date and annualized cost. The owner can dismiss false positives, and dismissals are remembered. The view has CSV and Excel downloads.

**Blocked by:** 08

**Status:** ready-for-agent

- [ ] Detection groups expenses by cleaned-up merchant name and requires amounts within ±10%
- [ ] Weekly, monthly and annual cadences are recognized, with some tolerance on the days between charges
- [ ] At least 3 charges are required (2 for annual)
- [ ] Columns: merchant, cadence, latest amount, next expected date (latest date plus cadence), annualized cost (latest amount times charges per year)
- [ ] A dismissed subscription stays dismissed across re-scans
- [ ] Downloads match the view
- [ ] Tests through `Ledger` cover each cadence, the ±10% boundary, the minimum charge counts, the computed columns, and dismissal
