# 12: Recurring subscriptions view

**What to build:** A recurring subscriptions view finds repeating charges: same cleaned-up merchant name, amounts within ±10% of each other, a regular weekly, monthly or annual cadence, and at least 3 charges (2 for annual). Each subscription shows its cadence, latest amount, next expected date and annualized cost. The owner can dismiss false positives, and dismissals are remembered. The view has CSV and Excel downloads.

**Blocked by:** 08

**Status:** done

- [x] Detection groups expenses by cleaned-up merchant name and requires amounts within ±10%
- [x] Weekly, monthly and annual cadences are recognized, with some tolerance on the days between charges
- [x] At least 3 charges are required (2 for annual)
- [x] Columns: merchant, cadence, latest amount, next expected date (latest date plus cadence), annualized cost (latest amount times charges per year)
- [x] A dismissed subscription stays dismissed across re-scans
- [x] Downloads match the view
- [x] Tests through `Ledger` cover each cadence, the ±10% boundary, the minimum charge counts, the computed columns, and dismissal

## Comments

**2026-12-09 (agent):** Implemented on branch `12-recurring-subscriptions`.
- **Detection** (`analyzer/subscriptions.py`, pure functions; `Ledger.subscriptions(date_range)` feeds it):
  - **Charges** are 08's spend rows (`_spend_rows`, so `_SPEND_SQL`) with money going out. Transfer, the "Not income" group and card credits are never charges, and ticket 10's paired-transfer exclusion will apply automatically once it extends `_SPEND_SQL`. Charges are grouped by cleaned-up merchant across all accounts.
  - **Amounts:** every charge in a series is within ±10% of the series' **latest** charge, boundary included: `|amount − latest| ≤ 10% of latest`, compared exactly in cents. The latest is what the view shows and annualizes, so it is the natural anchor. Two earlier charges can therefore be up to 20% apart from each other.
  - **Cadence windows** (days between consecutive charges in the series, both ends inclusive): weekly 5–9 (7 ± 2), monthly 25–35 (28–31 give or take 3–4 for weekends and posting delays), annual 355–375 (365 ± 10). The windows don't overlap.
  - **Minimum charges:** 3 for weekly and monthly, 2 for annual.
  - **Other purchases at the same merchant:** a series may skip charges in between that don't fit, so a recurring charge is found among unrelated one-off purchases (the Amazon case). For each charge as the possible latest, a small dynamic program finds the longest series ending there using only charges within tolerance of it.
  - **One subscription per merchant:** of all valid series, the one whose latest charge is most recent wins, then the one with more charges, then the shorter cadence. Most-recent-first means a price change of more than 10% takes over once the new price has its own valid series (until then the old price is shown). More-charges-next stops a monthly subscription from also reading as annual (every 12th charge) or a weekly one as monthly.
- **Columns:** merchant, cadence (`weekly`/`monthly`/`annual`), **charges** (the number in the series, extra), **last charge** (its date, extra), latest amount (positive dollars), next expected (latest date + 7 days, + 1 calendar month or + 1 year; a missing day becomes the month's last day, so Jan 31 → Feb 28/29 and Feb 29 → Feb 28), annualized cost (latest × 52, 12 or 1). Largest annualized cost first, then merchant.
- **Date range decision:** detection always runs over **all history**; the picker chooses which subscriptions are shown: those with at least one charge of their series in the range. Detecting within the range would make This month and Last month useless (never 3 monthly charges) and YTD in January nearly so. The columns (charges, latest amount, next date) always describe the whole series, not just its part in the range. A subscription that stopped inside the range is still shown, with a next expected date in the past.
- **Dismissal:** a new `dismissed_subscriptions(merchant PRIMARY KEY, dismissed_at)` table in `SCHEMA` (CREATE IF NOT EXISTS, so existing databases get it on open). Keyed by **merchant**, since a merchant has at most one subscription; it also keeps a dismissed merchant hidden if its cadence or price later changes. Re-scans never touch the table. `Ledger.dismiss_subscription(merchant)` (idempotent), `restore_subscription(merchant)` (`ValueError` if not dismissed) and `dismissed_subscriptions()`.
- **UI:** a "Subscriptions" tab after Income vs expense, in its own module `analyzer/subscriptions_page.py` (`render(ledger, date_range, show_table)`), so `app.py` only gains the tab and one call. It shows the total annualized cost, the table with CSV and Excel downloads (dismissed merchants are already left out, so downloads match), a "Not a subscription?" selector with a Dismiss button, and a "Dismissed (N)" expander to restore one. Smoke-tested headlessly with `AppTest` against a scratch DB: dismiss, rerun (not replayed), restore, and the This month, Last month, YTD and All time presets, with no exceptions.
- **Tests:** `tests/test_subscriptions.py`, all through `Ledger`: each cadence, the inclusive window edges and gaps just outside, the ±10% boundary (exactly 10% in, 1 cent beyond out, both directions), the minimum counts (2 monthly or weekly is not enough, 2 annual is, 1 annual isn't), one-off purchases mixed in, a price change, Transfer/deposits/card credits excluded, the computed columns including month-end and leap-day next dates, ordering, the date range, dismissal and restore across a re-scan, and downloads.
- **Real data** (scratch DB, 16 files, 1,194 transactions): 20 subscriptions, all monthly, with 3–11 charges each; 5 have a charge in This month, 9 in Last month, all 20 in YTD. They are mostly bills (loan, insurance, utilities, phone) and streaming and software services, which is what "recurring charge" means here, plus about 3 coincidental ones (similar purchases at a store about a month apart) for Dismiss. Detection takes a few hundredths of a second.
- **Limits:**
  - One service under two cleaned-up names is two merchants. On the real data a streaming service appears under two names, so its series breaks and its next expected date is stale. That's merchant clean-up (05), not detection.
  - A missed month (gap over 35 days) ends a series; the charges after it need 3 of their own.
  - Two subscriptions at one merchant (for example two app subscriptions at different prices) show as one, the most recent. Dismissal is by merchant, so it hides both.
  - Bills paid on a schedule (loan, insurance, utilities) are detected like subscriptions; the owner can dismiss them.

**2026-12-09 (agent), follow-up:** The owner's Netflix charges appeared under two cleaned-up names, so their monthly series broke. The merchant clean-up now gives a merchant written several ways one name: web addresses become plain names (`NETFLIX.COM`, `WWW.MYUHC.COM`, `WWW COSTCO COM`), and a word repeated straight after itself is dropped (`NETFLIX NETFLIX`).
- Rule patterns go through the same step when matching, so starter and learned rules saved under the old spellings (`ZOOM.COM`, a learned `AMAZON.COM`) still match.
- Stored merchant names are re-cleaned once when the clean-up version changes (`categorize.CLEANUP_VERSION`, recorded in `meta`). Categories are untouched, and dismissed subscriptions follow their merchant to the new name.
- On real data, Netflix is now one monthly series, and uncategorized went from 616 to 614.
