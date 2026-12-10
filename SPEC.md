# Bank Statement Analyzer — v1 Spec

_Status: draft, pending owner corrections. Last updated 2026-12-07._

## 1. Purpose

A personal, fully local tool that categorizes every transaction across my Bank of America and Citi accounts and shows where the money goes. Nothing leaves the machine: no cloud services and no LLM.

- **User:** me only.
- **Region:** USA.

## 2. Accounts and input

- **Banks:** Bank of America and Citi.
- **Accounts:** multiple per bank, both checking and credit card. Personal and business accounts are treated as one pool, with no personal/business split.
- **Folder layout:** one subfolder per account under `statements_dir`, which is set in `config.yaml`. Example:
  ```
  ~/Documents/Statements/
    boa-checking-personal/
    boa-checking-business/
    boa-card/
    citi-card/
  ```
- **`config.yaml`:** maps each subfolder to an account (name, bank, type: `checking` | `credit_card`).
- **File types:** CSV and Excel (`.csv`, `.xlsx`). No PDFs.
- **Format detection:** Bank of America and Citi export formats are recognized automatically from their columns.
- **Unrecognized format:** the file is skipped and a warning is shown in the UI. The user can add a column mapping for that subfolder in `config.yaml` (date column, description column, either one amount column or separate debit/credit columns).
- **Import behavior:**
  - Re-scans run on demand. There is no background watcher.
  - Files already imported are skipped, tracked by file hash.
  - Duplicate transactions from overlapping statements are dropped, keyed on date + amount + description + account.
  - Pending transactions are skipped. Only posted transactions are imported.

## 3. Ledger rules

### Transfers
Transfers are excluded from both income and expense.
- **Credit card payoffs** from checking are detected automatically.
- **Moves between my own accounts**, such as business → personal, are paired automatically: same amount, opposite direction, both accounts mine, within 5 days.
- Auto-detected transfers appear in a **"Detected transfers"** list where any pairing can be undone.
- A manual **Transfer** category covers anything the auto-pairing misses. The app learns it the same way as any other correction (see §4).

### Income
- **Income** is any deposit into any checking account, personal or business.
- A **"Not income"** category group (Reimbursement, Tax Refund, Refund) lets a deposit be moved out of income with one correction.

### Refunds and card credits
- Credits on a card (returns, merchant refunds, cashback statement credits) are recorded as **negative expenses in the original category**. They never count as income.
  - Example: a $100 shoe purchase goes to Shopping (+$100). When the shoes are returned, the $100 credit goes to Shopping as −$100, so Shopping nets to $0 and income is unchanged.

## 4. Categorization

- **Category list:** two levels, such as `Food › Groceries` and `Food › Dining`.
- **One category per transaction.** No splits.
- **Merchant normalization** runs before matching, for example `STARBUCKS #1234 SEATTLE` → `STARBUCKS`.
- **Starter rules** for common US merchants (Amazon → Shopping, Shell → Transport › Fuel, Netflix → Subscriptions, Whole Foods → Food › Groceries, …) are seeded from a YAML file on first run.
- **Uncategorized:** anything unmatched goes here. A review queue shows the count prominently.
- **Corrections:** changing a transaction's category updates that transaction and creates a learned rule for that merchant. The rule applies to **future imports only**. Past transactions are never rewritten.
- **Settings page:** view, edit and delete categories and learned rules. Both are stored in SQLite.

## 5. Views

Every view has a **date range picker** with these presets: This month, Last month, YTD (default), Last 12 months, All time, Custom.

1. **Monthly spend by category**
2. **Top merchants**
3. **Income vs expense**: per month, plus totals for the selected range.
4. **Recurring subscriptions**
   - **Detection:** same normalized merchant, amount within ±10%, a regular weekly, monthly or annual cadence, at least 3 occurrences (2 for annual).
   - **Columns:** cadence, latest amount, next expected date, annualized cost.
   - False positives can be dismissed.
5. **Transactions table**: inline category editing, which feeds the correction rules in §4.
6. **Review queue**: Uncategorized transactions.
7. **Detected transfers**: undoable.
8. **Settings**: categories and rules.

Every view has a **Download as CSV / Excel** button.

## 6. Out of scope for v1

- PDF statements and OCR
- Month-over-month trend view
- Split transactions
- Personal/business tagging
- Any LLM, local or cloud
- Cloud sync, multiple users, mobile

## 7. Tech and layout

- **Stack:** Python, Streamlit, SQLite, pandas and openpyxl.
- **Server:** listens on `localhost` only and starts with one command.
- **Project:** `~/Documents/bank-statement-analyzer/`
- **Database:** `data/ledger.db`, listed in `.gitignore`.
- **Config:** `config.yaml` (statements path, account mapping, custom column mappings).
- **Starter rules:** a YAML file in the repo, seeded into SQLite on first run.
