# Spec: Bank Statement Analyzer v1

Status: ready-for-agent

Source: `SPEC.md` (owner draft, 2026-12-07)

## Problem Statement

I have several Bank of America and Citi accounts, both checking and credit card, personal and business. Their transactions are scattered across separate CSV and Excel exports. I can't easily see where my money goes, how much I really earn versus spend, or which subscriptions I'm paying for. Transfers between my own accounts and credit card payoffs make simple totals wrong, because they count the same money twice. I don't want to upload my financial data to any cloud service or LLM to fix this.

## Solution

A personal, fully local app that I start with one command and open in my browser on `localhost`. I drop bank exports into one subfolder per account, click re-scan, and the app imports every posted transaction. It skips files and duplicate transactions it has already seen, cleans up merchant names, and categorizes each transaction with starter rules plus rules learned from my corrections. It detects transfers and card payoffs and leaves them out of income and expense. It treats card refunds as negative expenses in the original category. The app shows spend by category, top merchants, income vs expense, recurring subscriptions, a transactions table I can edit, a review queue of uncategorized transactions, and a list of detected transfers I can undo. Every view supports a date range and can be downloaded as CSV or Excel. Nothing leaves the machine.

## User Stories

### Setup and configuration

1. As the owner, I want to set my statements folder in `config.yaml`, so that the app knows where my exports live.
2. As the owner, I want to map each subfolder to an account (name, bank, type `checking` or `credit_card`) in `config.yaml`, so that every transaction is tied to the right account.
3. As the owner, I want to start the app with one command, so that I don't have to remember a setup ritual.
4. As the owner, I want the server to listen on `localhost` only, so that my financial data isn't reachable from the network.
5. As the owner, I want the database stored at `data/ledger.db` and excluded from git, so that my data is never committed by accident.
6. As the owner, I want starter categorization rules seeded from a YAML file on first run, so that common US merchants are categorized from day one.
7. As the owner, I want the starter rules seeded only once, so that my later edits and deletions aren't overwritten on the next start.
8. As the owner, I want a clear error if `config.yaml` is missing or invalid, so that I can fix it instead of seeing a broken app.

### Importing

9. As the owner, I want to trigger a re-scan on demand, so that new exports are imported when I choose.
10. As the owner, I want both `.csv` and `.xlsx` files imported, so that I can use whichever export format the bank offers.
11. As the owner, I want Bank of America and Citi export formats recognized automatically from their columns, so that I don't have to configure them.
12. As the owner, I want a file with an unrecognized format skipped with a warning shown in the UI, so that one bad file doesn't block the rest of the import.
13. As the owner, I want to add a custom column mapping for a subfolder in `config.yaml` (date column, description column, and either one amount column or separate debit and credit columns), so that I can import formats the app doesn't recognize.
14. As the owner, I want files I've already imported skipped by file hash, so that re-scanning is safe and fast.
15. As the owner, I want a renamed copy of an already-imported file to be skipped too, so that renaming files doesn't create duplicates.
16. As the owner, I want duplicate transactions from overlapping statements dropped, keyed on date, amount, description and account, so that each transaction counts once.
17. As the owner, I want the same date, amount and description on two different accounts kept as separate transactions, so that real transactions aren't lost.
18. As the owner, I want pending transactions skipped, so that only posted transactions are in my ledger.
19. As the owner, I want a summary after each re-scan (files imported, files skipped, transactions added, duplicates dropped, warnings), so that I know what happened.
20. As the owner, I want amounts normalized to one sign convention for both checking and card accounts, so that spend and income are computed the same way for every bank.

### Merchant normalization and categorization

21. As the owner, I want merchant names normalized before matching (for example `STARBUCKS #1234 SEATTLE` becomes `STARBUCKS`), so that one rule covers every store of a merchant.
22. As the owner, I want a two-level category list (for example `Food › Groceries`, `Food › Dining`), so that I can see both broad and detailed spending.
23. As the owner, I want each transaction to have exactly one category, so that totals add up without double counting.
24. As the owner, I want transactions that match no rule to go to Uncategorized, so that nothing is silently mis-categorized.
25. As the owner, I want rules I learned from my corrections to take priority over starter rules, so that my choices win.
26. As the owner, I want to change a transaction's category inline in the transactions table, so that fixing a mistake is quick.
27. As the owner, I want a correction to create a learned rule for that normalized merchant, so that future imports from that merchant are categorized the same way.
28. As the owner, I want learned rules applied to future imports only, so that my past transactions are never rewritten without my knowledge.
29. As the owner, I want a second correction for the same merchant to replace the earlier learned rule, so that the latest choice applies.
30. As the owner, I want to view, edit and delete categories on a Settings page, so that the category list fits my life.
31. As the owner, I want to view, edit and delete learned and starter rules on the Settings page, so that I can fix a bad rule.
32. As the owner, I want to be stopped from deleting a category that transactions or rules still use, or else be told what will happen to them, so that I don't orphan data.

### Ledger rules: transfers

33. As the owner, I want credit card payoffs from checking detected automatically as transfers, so that paying my card isn't counted as spending twice.
34. As the owner, I want moves between my own accounts paired automatically when they have the same amount, opposite directions, both accounts are mine, and they're within 5 days of each other, so that moving money isn't counted as income or expense.
35. As the owner, I want each transaction to belong to at most one transfer pair, so that ambiguous matches don't double-pair.
36. As the owner, I want transfers excluded from both income and expense, so that my totals reflect real money in and out.
37. As the owner, I want a Detected transfers list showing each pair, so that I can check what the app decided.
38. As the owner, I want to undo any detected pairing, so that a false match goes back to being normal income or expense.
39. As the owner, I want an undone pairing to stay undone after future re-scans, so that I don't have to undo it again.
40. As the owner, I want a manual Transfer category for anything the auto-pairing misses, so that I can exclude it myself.
41. As the owner, I want the Transfer category learned from corrections like any other category, so that repeat transfers are handled automatically next time.

### Ledger rules: income

42. As the owner, I want any deposit into any checking account (personal or business) counted as income, so that I see all my earnings.
43. As the owner, I want a "Not income" category group (Reimbursement, Tax Refund, Refund), so that one correction moves a deposit out of income.

### Ledger rules: refunds and card credits

44. As the owner, I want card credits (returns, merchant refunds, cashback statement credits) recorded as negative expenses, so that they never inflate my income.
45. As the owner, I want a refund categorized like its merchant's purchase, so that returning $100 shoes takes Shopping from +$100 to $0.

### Date range

46. As the owner, I want a date range picker on every view, so that I can focus on the period I care about.
47. As the owner, I want presets for This month, Last month, YTD, Last 12 months, All time and Custom, so that common ranges take one click.
48. As the owner, I want YTD selected by default, so that I start with the most useful view.

### Views

49. As the owner, I want monthly spend by category, so that I can see where my money goes each month.
50. As the owner, I want to see top merchants by total spend, so that I know who gets most of my money.
51. As the owner, I want income vs expense per month plus totals for the selected range, so that I know whether I'm saving or overspending.
52. As the owner, I want recurring subscriptions detected (same normalized merchant, amount within ±10%, weekly, monthly or annual cadence, at least 3 occurrences or 2 for annual), so that I find charges I forgot about.
53. As the owner, I want each subscription to show its cadence, latest amount, next expected date and annualized cost, so that I know what it costs me per year.
54. As the owner, I want to dismiss a false-positive subscription and have it stay dismissed, so that the list stays accurate.
55. As the owner, I want a transactions table with date, account, merchant, description, amount and category, so that I can browse everything.
56. As the owner, I want a review queue listing Uncategorized transactions with a prominent count, so that I know how much is left to clean up.
57. As the owner, I want categorizing a transaction in the review queue to remove it from the queue, so that the count goes down as I work.
58. As the owner, I want every view to have a Download as CSV and Download as Excel button, so that I can take the data elsewhere.
59. As the owner, I want downloads to match exactly what the view shows for the selected range, so that the exports are trustworthy.

### Privacy

60. As the owner, I want the app to make no network calls and use no LLM, local or cloud, so that my financial data never leaves the machine.

## Implementation Decisions

- **Stack:** Python, Streamlit, SQLite, pandas, openpyxl. Config and starter rules are YAML.
- **One core interface, `Ledger`, with Streamlit as a thin shell.** All business logic lives behind a plain-Python `Ledger` that never imports Streamlit. The Streamlit pages only call `Ledger` and display what it returns. `Ledger` is built from a parsed config and a database path.
- **`Ledger` interface:**
  - `rescan()` runs the whole import pipeline and returns an import report: files imported, files skipped (already imported or unrecognized format, with reasons), transactions added, duplicates dropped, pending transactions skipped, warnings.
  - Queries, each taking a date range and returning a pandas DataFrame: monthly spend by category, top merchants, income vs expense (per month plus range totals), recurring subscriptions, transactions, review queue (Uncategorized), detected transfers.
  - Commands: recategorize a transaction (also upserts a learned rule for its normalized merchant), undo a transfer pairing, dismiss a subscription, and create, edit and delete for categories and rules.
  - Export: turn any view's DataFrame into CSV bytes or XLSX bytes.
  - Date range presets are resolved relative to a supplied "today", so they can be tested deterministically.
- **Internal modules behind `Ledger`** (not part of its public interface): config loading and validation; file discovery and hashing; format detection with BoA and Citi parsers plus a custom column-mapping parser; amount sign normalization; merchant normalization; rule matching; transfer detection; subscription detection; SQLite storage.
- **Sign convention:** every transaction is stored with one signed amount from the account holder's view: money out is negative, money in is positive, for both checking and card accounts. Each parser converts its bank's convention to this one.
- **Classification of each transaction** (derived, not chosen by the user): transfer (paired, or in the Transfer category), income (positive amount into a checking account, not a transfer, and not in the "Not income" group), expense (outflow, not a transfer), or card credit (positive amount on a card, not a transfer, counted as a negative expense in its category).
- **Refund categorization:** a card credit is categorized by the normal rule match on its normalized merchant. That puts it in the same category as the merchant's purchases without having to link it to the original purchase.
- **Rule precedence:** learned rules first, then starter rules, otherwise Uncategorized. A rule matches on the normalized merchant.
- **Learned rules apply only to future imports.** A correction changes the corrected transaction and saves or replaces the rule. It never re-runs categorization on existing transactions.
- **Starter rules are seeded once.** The first run copies the YAML starter rules into SQLite and records that seeding happened. After that, SQLite is the only source of truth for rules and categories.
- **Deduplication:** files are skipped by content hash (SHA-256), so renaming a file doesn't import it twice. Transactions are deduplicated on (date, amount, normalized description, account). Pending rows are detected per bank format and skipped.
- **Transfer detection** runs after each import over transactions that aren't paired yet. Card payoffs: a checking outflow matched to a card inflow of the same amount within the window, or recognized by payoff descriptions. Own-account moves: same absolute amount, opposite sign, different accounts both in the config, dates within 5 days. Each transaction is in at most one pair, and when several candidates match, the closest date wins. Undone pairs are remembered so they are never re-paired.
- **Subscription detection** runs on demand when that view is queried. It groups expenses by normalized merchant, requires amounts within ±10% of each other, and checks the cadence (weekly, monthly or annual, with tolerance on the gap between charges). The minimum is 3 occurrences, or 2 for annual. Next expected date is the latest date plus the cadence. Annualized cost is the latest amount times the number of charges per year. Dismissals are stored by normalized merchant.
- **Schema (logical):** accounts, imported files (hash, path, imported at), transactions (account, date, amount, raw description, normalized merchant, category, source file), categories (two levels, with a "Not income" group flag), rules (merchant pattern, category, source starter or learned), transfer pairs (two transaction ids, kind payoff or own-account, undone flag), dismissed subscriptions, metadata (seeding done).
- **Server:** started by one command and bound to `localhost`.
- **Privacy:** no network calls and no LLM dependencies.

## Testing Decisions

- **One seam: the `Ledger` interface.** Tests go through `Ledger` only. They never call parsers, the normalizer or the detectors directly, and they never inspect SQLite tables.
- **A good test checks external behavior.** Each test writes small sample BoA and Citi exports (CSV and XLSX) into a temporary statements folder, builds a config, creates a `Ledger` with a temporary database, calls `rescan()` and commands, then checks the returned import report and view DataFrames. Tests stay valid if internal pieces are rewritten.
- **Scenarios to cover:** recognizing BoA and Citi formats in CSV and XLSX; unrecognized format skipped with a warning; custom column mapping (single amount, and separate debit and credit columns); file-hash skip, including a renamed copy; overlapping statements deduplicated; same transaction on two accounts kept; pending rows skipped; merchant normalization visible through rule matching; starter rules seeded once; learned rule beats starter rule; a correction affects future imports but not past ones; card payoff and own-account transfers excluded from income and expense; 5-day window edges; undo a transfer and it stays undone after a re-scan; manual Transfer category; checking deposits counted as income; "Not income" group; the shoe refund nets Shopping to $0 with income unchanged; each date range preset against a fixed "today"; subscription detection thresholds (±10%, 3 occurrences, 2 for annual) and dismissal; review queue count; CSV and XLSX export round-trip what the view shows.
- **Not tested:** the Streamlit pages, which are kept thin.
- **Prior art:** none, since the repo is new. Use pytest with temporary-directory fixtures and a small builder helper for sample statement files.

## Out of Scope

- PDF statements and OCR
- A month-over-month trend view
- Split transactions
- Personal/business tagging (all accounts are one pool)
- Any LLM, local or cloud
- Cloud sync, multiple users, mobile
- A background folder watcher (re-scan is on demand only)
- Rewriting past transactions when rules change

## Further Notes

- `SPEC.md` is marked "draft, pending owner corrections". If it changes, update this spec to match.
- Example BoA and Citi export column layouts (checking and card, CSV and XLSX) are needed to build the format detectors and test samples. Use real column headers with made-up rows.
- Open questions the implementer should flag, not guess at: the exact payoff description patterns for each bank, and how to handle deleting a category that transactions or rules still use (reassign them to Uncategorized vs. block the delete).
